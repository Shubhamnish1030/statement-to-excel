import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from statement2excel import Statement, Transaction, check

def st(rows, closing):
    return Statement(bank_name="b", account_holder="h", period="p", currency="USD",
                     opening_balance=100.0, closing_balance=closing,
                     transactions=[Transaction(date="2026-01-01", description="x", debit=d, credit=c, balance=b) for d, c, b in rows])

def test_clean_rows_pass():
    flags, run, ok = check(st([(10, 0, 90), (0, 50, 140)], 140))
    assert flags == [None, None] and ok

def test_misread_amount_is_flagged_once():
    # row 1 printed debit 10 but was misread as 1.0: only that row is flagged, later rows resync
    flags, run, ok = check(st([(1.0, 0, 90), (0, 50, 140)], 140))
    assert flags[0] == "expected 99.00" and flags[1] is None and ok

def test_wrong_closing_balance():
    _, _, ok = check(st([(10, 0, 90)], 95))
    assert not ok
