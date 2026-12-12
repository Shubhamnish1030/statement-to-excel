# statement-to-excel

Turns a bank statement PDF into a clean Excel file (Date, Description, Debit, Credit, Balance), then re-adds every row: opening balance + credits − debits must equal the printed running balance. Rows that don't add up are highlighted red, so a bookkeeper checks 2 rows instead of 200.

```bash
python3 -m venv .venv && .venv/bin/pip install anthropic pydantic openpyxl reportlab streamlit pytest
export ANTHROPIC_API_KEY=...            # or: ant auth login
.venv/bin/python make_samples.py         # 3 fake statements (US / UK / AU layouts) + ground truth
.venv/bin/python statement2excel.py samples/messy_au.pdf
.venv/bin/python score.py samples/messy_au   # compare with ground truth
.venv/bin/streamlit run app.py           # drag-and-drop demo
```

Results on the bundled samples (claude-opus-5-5): 115/115 transactions exactly right, all balances reconcile. Cost about $0.05–0.10 per statement.
All sample data is invented.
