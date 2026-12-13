"""Bank statement PDF -> clean Excel, with a balance check on every row.

Usage:
    export ANTHROPIC_API_KEY=$(cat ~/.anthropic_key)
    python statement2excel.py samples/messy_au.pdf            # writes samples/messy_au.xlsx
    python statement2excel.py in.pdf -o out.xlsx
    python statement2excel.py page1.jpg page2.jpg -o out.xlsx # phone photos, one per page, in order

Long PDFs are split into chunks of PAGES_PER_CALL pages that are read in parallel and joined.

How it works:
  1. Claude reads the PDF and returns every transaction as structured data (validated schema).
  2. Plain Python re-adds the numbers: opening balance + credits - debits must equal each
     printed running balance. Any row that doesn't add up is flagged red for a human to check.
  The model never gets the final say on the numbers: the arithmetic check does.
"""
import argparse
import base64
import io
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

import anthropic
import pymupdf
from PIL import Image, ImageOps
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from pydantic import BaseModel, Field

MODEL = "claude-opus-5-5"
PAGES_PER_CALL = 4          # ~45 rows a page, so a chunk stays well under the output limit
IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_SIDE = 2000       # phone photos are shrunk to this; plenty for reading text


class Transaction(BaseModel):
    date: str = Field(description="ISO format YYYY-MM-DD")
    description: str = Field(description="Full text, multi-line descriptions joined with a space")
    debit: float = Field(description="Money out, as a positive number; 0 if none")
    credit: float = Field(description="Money in, as a positive number; 0 if none")
    balance: Optional[float] = Field(description="Running balance printed on this row (negative if overdrawn / DR); null if the row shows none")


class Statement(BaseModel):
    bank_name: str
    account_holder: str
    period: str
    currency: str = Field(description="ISO code, e.g. USD, GBP, AUD")
    opening_balance: float = Field(description="Negative if overdrawn / DR")
    closing_balance: Optional[float] = Field(description="Negative if overdrawn / DR; null if not printed")
    transactions: list[Transaction]


PROMPT = """Extract every transaction from this bank statement, in the order printed, across all pages.

Rules:
- Dates as YYYY-MM-DD. If the year is not printed on a row, take it from the statement period.
- A single signed amount column: negative = debit, positive = credit.
- Balances marked DR, "overdrawn" or in brackets are negative; CR is positive.
- A description that wraps onto a second line belongs to the same transaction; join it.
- Skip headers, footers, "continued" lines, and brought-forward/carried-forward lines (use them only for opening/closing balance).
- Copy numbers exactly as printed. Do not fix or recompute anything."""


CHUNK_NOTE = """This is part {i} of {n} of one long statement (pages {a}-{b}).
Extract only the transactions on these pages. Use the balance brought forward at the top of these
pages (or the balance just before the first row) as opening_balance, and the last balance on these
pages as closing_balance."""


def _pdf_block(data: bytes):
    return {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                           "data": base64.standard_b64encode(data).decode()}}


def _image_block(path: Path):
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")  # respect phone rotation
    img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    buf = io.BytesIO(); img.save(buf, "JPEG", quality=90)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.standard_b64encode(buf.getvalue()).decode()}}


def _call(client, blocks, prompt) -> tuple[Statement, tuple[int, int]]:
    resp = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # if a safety classifier wrongly declines, retry on a fallback model
        output_config={"effort": "high"},
        output_format=Statement,
        messages=[{"role": "user", "content": [*blocks, {"type": "text", "text": prompt}]}],
    )
    if resp.stop_reason == "refusal":
        sys.exit("The model declined to read this document.")
    if resp.stop_reason == "max_tokens":
        sys.exit("Output cut off. Lower PAGES_PER_CALL and retry.")
    return resp.parsed_output, (resp.usage.input_tokens, resp.usage.output_tokens)


def _pdf_chunks(pdf_path: Path):
    doc = pymupdf.open(pdf_path)
    if doc.page_count <= PAGES_PER_CALL:
        yield 0, doc.page_count, pdf_path.read_bytes()
        return
    for a in range(0, doc.page_count, PAGES_PER_CALL):
        b = min(a + PAGES_PER_CALL, doc.page_count)
        part = pymupdf.open(); part.insert_pdf(doc, from_page=a, to_page=b - 1)
        yield a, b, part.tobytes()


def extract(*paths: Path) -> tuple[Statement, tuple[int, int]]:
    """Read one PDF, or one or more page images (in page order), into a Statement."""
    client = anthropic.Anthropic()
    if all(p.suffix.lower() in IMAGE_TYPES for p in paths):
        return _call(client, [_image_block(p) for p in paths], PROMPT)
    if len(paths) != 1 or paths[0].suffix.lower() != ".pdf":
        sys.exit("Give one PDF, or one or more images (jpg/png/webp).")
    chunks = list(_pdf_chunks(paths[0]))
    if len(chunks) == 1:
        return _call(client, [_pdf_block(chunks[0][2])], PROMPT)
    n = len(chunks)
    jobs = [([_pdf_block(d)], PROMPT + "\n\n" + CHUNK_NOTE.format(i=i + 1, n=n, a=a + 1, b=b))
            for i, (a, b, d) in enumerate(chunks)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        parts = list(pool.map(lambda j: _call(client, *j), jobs))
    first, last = parts[0][0], parts[-1][0]
    merged = first.model_copy(update={
        "closing_balance": last.closing_balance,
        "transactions": [t for st, _ in parts for t in st.transactions]})
    # the arithmetic check runs over the joined rows, so a row lost or doubled at a seam shows up red
    return merged, (sum(u[0] for _, u in parts), sum(u[1] for _, u in parts))


def check(st: Statement):
    """Return per-row flags: None if the row adds up, else a short reason."""
    flags, running = [], st.opening_balance
    for t in st.transactions:
        running = round(running + t.credit - t.debit, 2)
        if t.debit and t.credit:
            flags.append("both debit and credit set")
        elif t.balance is None:
            flags.append(None)
        elif abs(running - t.balance) > 0.005:
            flags.append(f"expected {running:,.2f}")
            running = t.balance  # resync so one bad row doesn't flag every row after it
        else:
            flags.append(None)
    closing_ok = st.closing_balance is None or abs(running - st.closing_balance) <= 0.005
    return flags, running, closing_ok


def write_xlsx(st: Statement, flags, running, closing_ok, out: Path):
    wb = Workbook()
    ws = wb.active; ws.title = "Transactions"
    ws.append(["Date", "Description", "Debit", "Credit", "Balance", "Check"])
    for c in ws[1]: c.font = Font(bold=True)
    red = PatternFill("solid", fgColor="FFC7CE")
    for t, f in zip(st.transactions, flags):
        ws.append([t.date, t.description, t.debit or None, t.credit or None, t.balance, f or "OK"])
        if f:
            for c in ws[ws.max_row]: c.fill = red
    for col in "CDE":
        for c in ws[col][1:]: c.number_format = "#,##0.00"
    for col, w in zip("ABCDEF", [12, 52, 12, 12, 14, 22]):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"

    s = wb.create_sheet("Summary")
    bad = sum(1 for f in flags if f)
    rows = [("Bank", st.bank_name), ("Account holder", st.account_holder), ("Period", st.period),
            ("Currency", st.currency), ("Opening balance", st.opening_balance),
            ("Total debits", round(sum(t.debit for t in st.transactions), 2)),
            ("Total credits", round(sum(t.credit for t in st.transactions), 2)),
            ("Closing balance (printed)", st.closing_balance),
            ("Closing balance (recomputed)", running),
            ("Transactions", len(st.transactions)),
            ("Rows needing review", bad),
            ("Result", "ALL ROWS RECONCILE" if bad == 0 and closing_ok else "CHECK RED ROWS")]
    for r in rows: s.append(r)
    for c in s["A"]: c.font = Font(bold=True)
    s.column_dimensions["A"].width = 30; s.column_dimensions["B"].width = 36
    wb.save(out)
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", type=Path, nargs="+", help="one PDF, or page images in order")
    ap.add_argument("-o", "--out", type=Path)
    a = ap.parse_args()
    out = a.out or a.files[0].with_suffix(".xlsx")
    st, (i, o) = extract(*a.files)
    flags, running, closing_ok = check(st)
    bad = write_xlsx(st, flags, running, closing_ok, out)
    print(f"{len(st.transactions)} transactions -> {out}")
    print(f"rows needing review: {bad}; closing balance {'matches' if closing_ok else 'DOES NOT match'}")
    print(f"tokens: {i} in / {o} out")


if __name__ == "__main__":
    main()
