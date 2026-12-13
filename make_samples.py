"""Generate fake bank-statement PDFs for testing. All names and numbers are invented.

Each sample also writes a ground-truth JSON next to it, so the extractor can be scored.
Three layouts, to mimic the variety a bookkeeper sees:
  1. clean_us.pdf    - one Debit and one Credit column, running balance, 2 pages
  2. signed_uk.pdf   - a single signed Amount column (negative = money out), DD/MM/YYYY dates
  3. messy_au.pdf    - multi-line descriptions, a page break mid-month, "CR"/"DR" suffixes
  4. long_us.pdf     - 520 rows over ~12 pages (too long for a single model call)
"""
import json
import random
from datetime import date, timedelta
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).parent / "samples"

PAYEES = [
    ("CARD PURCHASE OFFICEWORKS", -1), ("DIRECT DEBIT XERO SUBSCRIPTION", -1),
    ("TRANSFER FROM CLIENT ACME PTY", 1), ("ATM WITHDRAWAL", -1), ("SALARY RUN", -1),
    ("STRIPE PAYOUT", 1), ("BANK FEE MONTHLY", -1), ("AMAZON MARKETPLACE", -1),
    ("INVOICE 1043 PAID - BLUEGUM CAFE", 1), ("ELECTRICITY - ORIGIN ENERGY", -1),
    ("FUEL - SHELL COLES EXPRESS", -1), ("INTEREST PAID", 1), ("REFUND - QANTAS", 1),
]


def make_txns(seed, n, start, opening):
    rnd = random.Random(seed)
    d, bal, txns = start, opening, []
    for i in range(n):
        d += timedelta(days=rnd.choice([0, 1, 1, 2]))
        name, sign = rnd.choice(PAYEES)
        amt = round(rnd.uniform(5, 900 if sign < 0 else 2500), 2)
        bal = round(bal + sign * amt, 2)
        ref = f" REF {rnd.randint(100000, 999999)}" if rnd.random() < 0.5 else ""
        txns.append({"date": d.isoformat(), "description": name + ref,
                     "debit": amt if sign < 0 else 0.0, "credit": amt if sign > 0 else 0.0,
                     "balance": bal})
    return txns


def header(c, bank, holder, period, y=800):
    c.setFont("Helvetica-Bold", 14); c.drawString(40, y, bank)
    c.setFont("Helvetica", 9)
    c.drawString(40, y - 16, f"Account holder: {holder}")
    c.drawString(40, y - 28, f"Statement period: {period}")
    return y - 55


def clean_us(path, truth, n=45, seed=1, period="Oct 1 - Oct 31, 2026"):
    t = make_txns(seed, n, date(2026, 10, 1), 8450.20)
    c = canvas.Canvas(str(path), pagesize=A4)
    y = header(c, "First Prairie Community Bank", "Redwood Dental Studio LLC", period)
    c.drawString(40, y, "Opening balance: $8,450.20"); y -= 20
    cols = [(40, "Date"), (110, "Description"), (370, "Debit"), (440, "Credit"), (510, "Balance")]

    def heads(y):
        c.setFont("Helvetica-Bold", 9)
        for x, h in cols: c.drawString(x, y, h)
        c.setFont("Helvetica", 8.5); return y - 14

    y = heads(y)
    for r in t:
        if y < 60:
            c.drawString(40, 40, f"Page {c.getPageNumber()} - continued"); c.showPage(); y = heads(800)
        dt = date.fromisoformat(r["date"]).strftime("%m/%d/%Y")
        c.drawString(40, y, dt); c.drawString(110, y, r["description"][:42])
        if r["debit"]: c.drawRightString(410, y, f"{r['debit']:,.2f}")
        if r["credit"]: c.drawRightString(480, y, f"{r['credit']:,.2f}")
        c.drawRightString(560, y, f"{r['balance']:,.2f}"); y -= 13
    c.drawString(40, y - 10, f"Closing balance: ${t[-1]['balance']:,.2f}")
    c.save()
    truth.update(opening_balance=8450.20, closing_balance=t[-1]["balance"], transactions=t)


def long_us(path, truth):
    """A busy client: 520 rows over ~12 pages, more than one model call can return."""
    clean_us(path, truth, n=520, seed=4, period="Oct 1, 2026 - Jul 31, 2027")


def signed_uk(path, truth):
    t = make_txns(2, 30, date(2026, 9, 1), 2310.55)
    c = canvas.Canvas(str(path), pagesize=A4)
    y = header(c, "Northfield Building Society", "Harbour Lane Bakery Ltd", "01/09/2026 to 30/09/2026")
    c.drawString(40, y, "Balance brought forward  £2,310.55"); y -= 20
    c.setFont("Helvetica-Bold", 9)
    for x, h in [(40, "Date"), (110, "Details"), (420, "Amount (£)"), (500, "Balance (£)")]:
        c.drawString(x, y, h)
    y -= 14; c.setFont("Helvetica", 8.5)
    for r in t:
        dt = date.fromisoformat(r["date"]).strftime("%d/%m/%Y")
        amt = r["credit"] - r["debit"]
        c.drawString(40, y, dt); c.drawString(110, y, r["description"][:48].title())
        c.drawRightString(470, y, f"{amt:,.2f}"); c.drawRightString(560, y, f"{r['balance']:,.2f}")
        y -= 13
    c.drawString(40, y - 10, f"Balance carried forward  £{t[-1]['balance']:,.2f}")
    c.save()
    truth.update(opening_balance=2310.55, closing_balance=t[-1]["balance"], transactions=t)


def messy_au(path, truth):
    t = make_txns(3, 40, date(2026, 11, 1), -320.00)  # starts overdrawn
    for r in t[::4]:
        r["description"] += " / INV-PAYMENT BATCH 7731"  # will wrap onto a second line
    c = canvas.Canvas(str(path), pagesize=A4)
    y = header(c, "Southern Cross Credit Union", "Keel & Co Plumbing", "1 Nov 2026 - 30 Nov 2026")
    c.drawString(40, y, "Opening Balance 320.00 DR"); y -= 20

    def heads(y):
        c.setFont("Helvetica-Bold", 9)
        for x, h in [(40, "Date"), (100, "Transaction"), (360, "Withdrawals"), (440, "Deposits"), (515, "Balance")]:
            c.drawString(x, y, h)
        c.setFont("Helvetica", 8.5); return y - 14

    y = heads(y)
    for i, r in enumerate(t):
        if y < 70 or i == 22:  # forced page break mid-month
            c.drawString(40, 40, "Continued on next page"); c.showPage()
            c.setFont("Helvetica", 8); c.drawString(40, 815, "Southern Cross Credit Union - page 2")
            y = heads(790)
        dt = date.fromisoformat(r["date"]).strftime("%d %b")
        desc = r["description"]
        line1, line2 = (desc[:34], desc[34:]) if len(desc) > 34 else (desc, "")
        bal = r["balance"]
        bal_s = f"{abs(bal):,.2f} {'CR' if bal >= 0 else 'DR'}"
        c.drawString(40, y, dt); c.drawString(100, y, line1)
        if r["debit"]: c.drawRightString(410, y, f"{r['debit']:,.2f}")
        if r["credit"]: c.drawRightString(485, y, f"{r['credit']:,.2f}")
        c.drawRightString(570, y, bal_s); y -= 12
        if line2:
            c.drawString(100, y, line2.strip()); y -= 12
    c.save()
    truth.update(opening_balance=-320.00, closing_balance=t[-1]["balance"], transactions=t)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, fn in [("clean_us", clean_us), ("signed_uk", signed_uk), ("messy_au", messy_au), ("long_us", long_us)]:
        truth = {}
        fn(OUT / f"{name}.pdf", truth)
        (OUT / f"{name}.truth.json").write_text(json.dumps(truth, indent=1))
        print(f"{name}: {len(truth['transactions'])} txns, closing {truth['closing_balance']}")
