# statement-to-excel

Turns a bank statement (a PDF, a scan, or phone photos of each page) into a clean Excel file (Date, Description, Debit, Credit, Balance), then re-adds every row: opening balance + credits − debits must equal the printed running balance. Rows that don't add up are highlighted red, so a bookkeeper checks 2 rows instead of 200.

```bash
python3 -m venv .venv && .venv/bin/pip install anthropic pydantic openpyxl reportlab streamlit pytest pymupdf pillow numpy
export ANTHROPIC_API_KEY=...            # or: ant auth login
.venv/bin/python make_samples.py         # 4 fake statements (US / UK / AU layouts, one 520-row) + ground truth
.venv/bin/python make_scans.py           # scanned and phone-photo versions of each (image-only PDFs)
.venv/bin/python statement2excel.py samples/messy_au.pdf
.venv/bin/python statement2excel.py page1.jpg page2.jpg -o out.xlsx   # photos, one per page
.venv/bin/python score.py samples/messy_au   # compare with ground truth
.venv/bin/streamlit run app.py           # drag-and-drop demo (PDF or photos)
```

Long PDFs are split into 4-page chunks that are read in parallel and joined; the balance check then runs over the joined rows, so a row lost or doubled at a seam shows up red.

Results on the bundled samples (claude-opus-5-5), every row compared with the ground truth:

| Input | Rows exactly right |
|---|---|
| Clean PDFs (US, UK, AU layouts) | 115/115 |
| Office-scanner versions (grey, tilted, speckled, no text layer) | 115/115 |
| Phone-photo versions (skewed, shadowed, low resolution) | 115/115 |
| Phone photos as JPG files | 40/40 |
| 520-row, 10-page statement (5 parallel chunks) | 520/520 |

Cost is about $0.05–0.10 for a 1–2 page statement, about $0.75 for the 520-row one.
All sample data is invented; real statements, especially poor phone photos, will be harder.
