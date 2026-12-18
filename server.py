"""Pay-per-use web app: upload a bank statement PDF, pay with Razorpay, download Excel.

Flow (the paid model call only ever runs after a verified payment):
  POST /api/quote    PDF (+ optional password) -> page count + price + token
  POST /api/order    token -> Razorpay order id
  (browser runs Razorpay Checkout)
  POST /api/convert  token + Razorpay ids + signature -> signature verified, payment
                     captured, statement converted, .xlsx returned. If the conversion
                     fails, the payment is refunded automatically.
  GET  /api/download/{token} -> re-download within 30 min if the browser lost it.

Files live only in memory and a temp dir, and are deleted after 30 minutes.

Env:
  ANTHROPIC_API_KEY                       required
  RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET    required (rzp_test_... keys for testing)
  DEV_SKIP_PAYMENT=1                      local testing only: no Razorpay at all
Run:  uvicorn server:app --port 8000
"""
import hashlib
import hmac
import logging
import os
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf
import requests
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from pydantic import BaseModel

import statement2excel as s2x

log = logging.getLogger("uvicorn.error")

KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "")
KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "")
DEV = os.environ.get("DEV_SKIP_PAYMENT") == "1"
if not DEV and not (KEY_ID and KEY_SECRET):
    raise SystemExit("Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET (or DEV_SKIP_PAYMENT=1 locally).")

MAX_BYTES = 15 * 1024 * 1024
MAX_PAGES = 40
TTL = 30 * 60
MAX_JOBS = 150            # caps memory: ~150 uploads held at once
RZP = "https://api.razorpay.com/v1"


def price_paise(pages: int) -> int:
    return 9900 if pages <= 10 else 19900  # ₹99 up to 10 pages, ₹199 up to 40


@dataclass
class Job:
    pdf: bytes
    pages: int
    amount: int
    created: float = field(default_factory=time.time)
    order_id: str = ""
    payment_id: str = ""
    xlsx: bytes = b""
    summary: dict = field(default_factory=dict)
    running: bool = False


JOBS: dict[str, Job] = {}
LOCK = threading.Lock()


def _sweep():
    now = time.time()
    with LOCK:
        for k in [k for k, j in JOBS.items() if now - j.created > TTL]:
            del JOBS[k]


def _job(token: str) -> Job:
    _sweep()
    j = JOBS.get(token)
    if not j:
        raise HTTPException(404, "This upload expired. Please upload the statement again.")
    return j


def _rzp(method: str, path: str, **kw):
    r = requests.request(method, RZP + path, auth=(KEY_ID, KEY_SECRET), timeout=20, **kw)
    if r.status_code >= 400:
        log.error("razorpay %s %s -> %s %s", method, path, r.status_code, r.text[:300])
        raise HTTPException(502, "Payment provider error. You have not been charged twice; please retry.")
    return r.json()


app = FastAPI(docs_url=None, redoc_url=None)
WEB = Path(__file__).parent / "web"


CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "contact@example.com")
OWNER_NAME = os.environ.get("OWNER_NAME", "the site owner")


def _render(name: str, base: str) -> HTMLResponse:
    p = (WEB / f"{name}.html").resolve()
    if p.parent != WEB.resolve() or not p.exists():
        raise HTTPException(404)
    html = (p.read_text().replace("{{CONTACT_EMAIL}}", CONTACT_EMAIL)
            .replace("{{OWNER_NAME}}", OWNER_NAME).replace("{{BASE_URL}}", base))
    return HTMLResponse(html)


def _base(request: Request) -> str:
    return os.environ.get("BASE_URL") or str(request.base_url).rstrip("/")


@app.get("/")
def index(request: Request):
    return _render("index", _base(request))


@app.get("/robots.txt")
def robots(request: Request):
    return PlainTextResponse(f"User-agent: *\nAllow: /\nSitemap: {_base(request)}/sitemap.xml\n")


@app.get("/sitemap.xml")
def sitemap(request: Request):
    b = _base(request)
    urls = "".join(f"<url><loc>{b}/{'' if f.stem == 'index' else f.stem}</loc></url>"
                   for f in sorted(WEB.glob("*.html")))
    return Response(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
                    media_type="application/xml")


@app.post("/api/quote")
async def quote(file: UploadFile = File(...), password: str = Form("")):
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File is over 15 MB.")
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        raise HTTPException(400, "That doesn't look like a PDF.")
    if doc.needs_pass:
        if not password:
            raise HTTPException(401, "This PDF is password-protected. Enter its password (banks often use your DOB or part of your name/PAN).")
        if not doc.authenticate(password):
            raise HTTPException(401, "Wrong PDF password. Please try again.")
        data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_NONE)  # decrypted copy, kept in memory only
    pages = doc.page_count
    if pages == 0:
        raise HTTPException(400, "The PDF has no pages.")
    if pages > MAX_PAGES:
        raise HTTPException(400, f"Statements up to {MAX_PAGES} pages are supported. Split it into parts.")
    token = uuid.uuid4().hex
    _sweep()
    with LOCK:
        if len(JOBS) >= MAX_JOBS:
            raise HTTPException(503, "We're busy right now. Please try again in a few minutes.")
        JOBS[token] = Job(pdf=data, pages=pages, amount=price_paise(pages))
    return {"token": token, "pages": pages, "amount": price_paise(pages), "dev": DEV}


class TokenIn(BaseModel):
    token: str


@app.post("/api/order")
def order(body: TokenIn):
    j = _job(body.token)
    if DEV:
        return {"dev": True}
    if not j.order_id:
        o = _rzp("POST", "/orders", json={"amount": j.amount, "currency": "INR", "receipt": body.token[:40],
                                          "notes": {"pages": str(j.pages)}})
        j.order_id = o["id"]
    return {"order_id": j.order_id, "key_id": KEY_ID, "amount": j.amount}


class PaidIn(BaseModel):
    token: str
    razorpay_order_id: str = ""
    razorpay_payment_id: str = ""
    razorpay_signature: str = ""


def _verify(j: Job, p: PaidIn):
    if p.razorpay_order_id != j.order_id:
        raise HTTPException(400, "Payment does not match this upload.")
    expected = hmac.new(KEY_SECRET.encode(), f"{p.razorpay_order_id}|{p.razorpay_payment_id}".encode(),
                        hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, p.razorpay_signature):
        raise HTTPException(400, "Payment verification failed.")
    pay = _rzp("GET", f"/payments/{p.razorpay_payment_id}")
    if pay.get("order_id") != j.order_id or pay.get("amount") != j.amount:
        raise HTTPException(400, "Payment does not match this upload.")
    if pay["status"] == "authorized":
        _rzp("POST", f"/payments/{p.razorpay_payment_id}/capture", json={"amount": j.amount, "currency": "INR"})
    elif pay["status"] != "captured":
        raise HTTPException(402, f"Payment status is '{pay['status']}'.")


def _convert(j: Job) -> None:
    with tempfile.TemporaryDirectory() as d:
        pdf, out = Path(d) / "statement.pdf", Path(d) / "statement.xlsx"
        pdf.write_bytes(j.pdf)
        st, _usage = s2x.extract(pdf)
        flags, running, closing_ok = s2x.check(st)
        bad = s2x.write_xlsx(st, flags, running, closing_ok, out)
        j.xlsx = out.read_bytes()
    j.pdf = b""  # drop the statement as soon as we're done with it
    j.summary = {"transactions": len(st.transactions), "flagged": bad, "closing_ok": closing_ok,
                 "bank": st.bank_name, "period": st.period}


@app.post("/api/convert")
async def convert(p: PaidIn):
    j = _job(p.token)
    if j.xlsx:
        return j.summary
    if j.running:
        raise HTTPException(409, "Already converting. Please wait.")
    if not DEV:
        await run_in_threadpool(_verify, j, p)
        j.payment_id = p.razorpay_payment_id
    j.running = True
    try:
        await run_in_threadpool(_convert, j)
    except BaseException as e:  # s2x calls sys.exit on a model refusal; never let that kill the server
        log.error("convert failed for %s: %r", p.token, e)
        refunded = False
        if not DEV and j.payment_id:
            try:
                await run_in_threadpool(_rzp, "POST", f"/payments/{j.payment_id}/refund", json={})
                refunded = True
            except Exception:
                log.error("REFUND FAILED for payment %s, refund it by hand in the dashboard", j.payment_id)
        msg = "We couldn't read this statement. "
        msg += "Your payment has been refunded automatically (5-7 days to show)." if refunded or DEV else \
               f"Your refund is being processed manually; payment id {j.payment_id}."
        raise HTTPException(500, msg)
    finally:
        j.running = False
    return j.summary


@app.get("/api/download/{token}")
def download(token: str):
    j = _job(token)
    if not j.xlsx:
        raise HTTPException(404, "Not converted yet.")
    return Response(j.xlsx, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="bank-statement.xlsx"'})


@app.get("/healthz")
def health():
    return {"ok": True}


# catch-all for content pages; must stay last so it doesn't shadow the routes above
@app.get("/{name}")
def page(name: str, request: Request):
    return _render(name.removesuffix(".html"), _base(request))
