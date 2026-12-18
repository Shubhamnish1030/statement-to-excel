"""Payment-path tests for server.py with Razorpay and the model mocked out (no network, no API cost)."""
import hashlib
import hmac
import importlib
import io
import os
import sys
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
SECRET = "test_secret"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_x")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", SECRET)
    monkeypatch.delenv("DEV_SKIP_PAYMENT", raising=False)
    import server
    server = importlib.reload(server)
    calls = []
    payment = {"status": "captured", "order_id": "order_1", "amount": 9900}

    def fake_rzp(method, path, **kw):
        calls.append((method, path))
        if path == "/orders":
            return {"id": "order_1"}
        if path.startswith("/payments/") and method == "GET":
            return payment
        return {}
    monkeypatch.setattr(server, "_rzp", fake_rzp)

    def fake_convert(job):
        job.xlsx, job.summary = b"XLSX", {"transactions": 3, "flagged": 0, "closing_ok": True}
    monkeypatch.setattr(server, "_convert", fake_convert)
    return server, TestClient(server.app), calls, payment


def pdf_bytes(pages=2):
    d = pymupdf.open()
    for _ in range(pages):
        d.new_page()
    return d.tobytes()


def sign(order, pay):
    return hmac.new(SECRET.encode(), f"{order}|{pay}".encode(), hashlib.sha256).hexdigest()


def start(client, pages=2):
    t = client.post("/api/quote", files={"file": ("s.pdf", io.BytesIO(pdf_bytes(pages)), "application/pdf")}).json()["token"]
    o = client.post("/api/order", json={"token": t}).json()
    return t, o


def test_price_tiers(env):
    server, client, *_ = env
    assert server.price_paise(10) == 9900 and server.price_paise(11) == 19900


def test_bad_signature_never_converts(env):
    server, client, calls, _ = env
    t, o = start(client)
    r = client.post("/api/convert", json={"token": t, "razorpay_order_id": "order_1",
                                          "razorpay_payment_id": "pay_1", "razorpay_signature": "forged"})
    assert r.status_code == 400
    assert client.get(f"/api/download/{t}").status_code == 404


def test_amount_mismatch_rejected(env):
    server, client, calls, payment = env
    payment["amount"] = 100
    t, o = start(client)
    r = client.post("/api/convert", json={"token": t, "razorpay_order_id": "order_1",
                                          "razorpay_payment_id": "pay_1", "razorpay_signature": sign("order_1", "pay_1")})
    assert r.status_code == 400


def test_good_payment_converts_and_downloads(env):
    server, client, calls, _ = env
    t, o = start(client)
    assert o == {"order_id": "order_1", "key_id": "rzp_test_x", "amount": 9900}
    r = client.post("/api/convert", json={"token": t, "razorpay_order_id": "order_1",
                                          "razorpay_payment_id": "pay_1", "razorpay_signature": sign("order_1", "pay_1")})
    assert r.status_code == 200 and r.json()["transactions"] == 3
    assert client.get(f"/api/download/{t}").content == b"XLSX"


def test_authorized_payment_gets_captured(env):
    server, client, calls, payment = env
    payment["status"] = "authorized"
    t, _ = start(client)
    client.post("/api/convert", json={"token": t, "razorpay_order_id": "order_1",
                                      "razorpay_payment_id": "pay_1", "razorpay_signature": sign("order_1", "pay_1")})
    assert ("POST", "/payments/pay_1/capture") in calls


def test_failed_conversion_refunds(env, monkeypatch):
    server, client, calls, _ = env
    monkeypatch.setattr(server, "_convert", lambda j: sys.exit("model declined"))
    t, _ = start(client)
    r = client.post("/api/convert", json={"token": t, "razorpay_order_id": "order_1",
                                          "razorpay_payment_id": "pay_1", "razorpay_signature": sign("order_1", "pay_1")})
    assert r.status_code == 500 and "refunded" in r.json()["detail"]
    assert ("POST", "/payments/pay_1/refund") in calls


def test_too_many_pages_rejected(env):
    server, client, *_ = env
    r = client.post("/api/quote", files={"file": ("s.pdf", io.BytesIO(pdf_bytes(41)), "application/pdf")})
    assert r.status_code == 400
