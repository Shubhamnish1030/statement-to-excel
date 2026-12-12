"""Compare an extracted .xlsx with the generator's ground truth: python score.py samples/messy_au"""
import json, sys
from openpyxl import load_workbook
base = sys.argv[1]
truth = json.load(open(base + ".truth.json"))["transactions"]
rows = list(load_workbook(base + ".xlsx")["Transactions"].iter_rows(min_row=2, values_only=True))
ok = 0
for i, t in enumerate(truth):
    if i >= len(rows): break
    d, desc, deb, cred, bal, _ = rows[i]
    same = (d == t["date"] and abs((deb or 0) - t["debit"]) < .005 and abs((cred or 0) - t["credit"]) < .005
            and bal is not None and abs(bal - t["balance"]) < .005)
    ok += same
    if not same: print("  row", i + 1, "got", rows[i][:5], "want", t)
print(f"{base}: {ok}/{len(truth)} rows exactly right (extracted {len(rows)})")
