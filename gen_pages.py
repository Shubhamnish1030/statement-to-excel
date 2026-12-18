"""Generate the search landing pages in web/ (one per bank and per use case). Rerun after edits."""
from pathlib import Path

WEB = Path(__file__).parent / "web"

BANKS = {
    "sbi": ("SBI", "State Bank of India", "OnlineSBI or the YONO app",
            "Long UPI narrations often wrap onto two or three lines. We join those back into one transaction."),
    "hdfc": ("HDFC Bank", "HDFC Bank", "NetBanking or the HDFC Bank app",
             "Statements with a cheque/reference number column and a separate value date are handled: We keep the transaction date and the full narration, and the closing balance is checked against the summary at the end."),
    "icici": ("ICICI Bank", "ICICI Bank", "iMobile Pay or Internet Banking",
              "Statements with Withdrawal and Deposit columns and long remarks are split into clean rows. Each row is re-added against the printed balance, so a misread amount shows up immediately."),
    "axis": ("Axis Bank", "Axis Bank", "the Axis Mobile app or Internet Banking",
             "Statements that start with an opening balance row are handled automatically: we use the opening balance as the starting point for the row-by-row check."),
    "kotak": ("Kotak", "Kotak Mahindra Bank", "Kotak NetBanking or the Kotak app",
              "Some statement formats mark amounts with Dr/Cr in a single column instead of separate columns. We split them into proper Debit and Credit columns."),
    "pnb": ("PNB", "Punjab National Bank", "PNB ONE or Internet Banking",
            "PNB statements can come as scanned or image-based PDFs from the branch. Those work too: the AI reads the page image, and the balance check catches misreads."),
}

USES = {
    "bank-statement-to-excel-for-itr": ("Bank statement to Excel for ITR filing",
        "Filing your income tax return means finding interest credits, large deposits and capital-gains payouts across a whole year of statements. In Excel you can filter, sort and total them in minutes: filter descriptions for \"INT\" to get savings interest, or sort credits to find anything that needs explaining."),
    "bank-statement-to-excel-for-tally": ("Convert bank statement PDF to Excel for Tally import",
        "Tally bank reconciliation and Excel-to-Tally import utilities need a clean sheet with Date, Narration, Debit, Credit and Balance columns. Typing that from a PDF takes hours per client. Our output has exactly those columns, with every row already checked against the printed balance."),
    "bank-statement-to-excel-for-loan": ("Bank statement to Excel for loan and visa applications",
        "Lenders, embassies and landlords often want income and average balance figures from 6-12 months of statements. Convert each month to Excel, then use SUMIF on credits for monthly income and AVERAGE on the balance column."),
    "bank-statement-pdf-to-excel": ("Bank statement PDF to Excel converter (any bank)",
        "Free PDF-to-Excel converters copy text line by line, so wrapped descriptions become extra rows and amounts land in the wrong column. We extract transactions, not text, and then re-add every row against the printed running balance."),
}

STYLE = """body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;max-width:760px;margin:0 auto;padding:24px 20px 60px;line-height:1.65;color:#15181d}
a{color:#0b6e4f}h1{font-size:1.9rem;line-height:1.2}h2{font-size:1.2rem;margin-top:30px}
.cta{display:inline-block;background:#0b6e4f;color:#fff;text-decoration:none;padding:13px 22px;border-radius:10px;font-weight:600;margin:10px 0}
ol li{margin:6px 0}.note{color:#5d6472;font-size:.9rem}"""

FOOT = """<h2>Why the balance check matters</h2>
<p>AI is good at reading statements, but one misread digit in 300 rows is easy to miss. So we don't trust the AI alone. For every row, plain arithmetic checks that the previous balance plus credits minus debits equals the balance printed on the statement. Rows that don't add up are highlighted red, so you check 2 rows instead of 200.</p>
<h2>Price</h2><p>₹99 for up to 10 pages, ₹199 for 11-40 pages. No signup. If we can't read the statement, you're refunded automatically.</p>
<p><a class="cta" href="/">Convert your statement →</a></p>
<p class="note">Files are deleted within 30 minutes. See the <a href="/privacy">privacy policy</a>.</p>
<p class="note"><a href="/">Home</a> · {links}</p>"""


def page(slug, title, desc, body):
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} | StatementToExcel</title><meta name="description" content="{desc}">
<link rel="canonical" href="{{{{BASE_URL}}}}/{slug}"><style>{STYLE}</style></head><body>
<p><a href="/">← StatementToExcel</a></p>{body}</body></html>
"""


def main():
    all_links = [(f"{k}-bank-statement-to-excel", f"{v[0]} statement to Excel") for k, v in BANKS.items()] + \
                [(k, v[0].split(" for ")[-1].capitalize() if " for " in v[0] else "Any bank") for k, v in USES.items()]
    links = " · ".join(f'<a href="/{s}">{t}</a>' for s, t in all_links)

    for key, (short, full, where, quirk) in BANKS.items():
        slug = f"{key}-bank-statement-to-excel"
        title = f"Convert {short} Bank Statement PDF to Excel"
        desc = f"Turn your {full} statement PDF into a clean Excel file with Date, Description, Debit, Credit and Balance columns. Password-protected PDFs supported. Every row checked."
        body = f"""<h1>{title}</h1>
<p>Download your statement PDF from {where}, upload it here, and get an Excel file with one clean row per transaction. Password-protected PDFs are fine: enter the password and it's used once to open the file.</p>
<p><a class="cta" href="/">Upload {short} statement →</a></p>
<h2>How it handles {short} statements</h2><p>{quirk}</p>
<h2>Steps</h2><ol><li>Download the statement PDF from {where}.</li><li>Upload it on the <a href="/">home page</a> and enter the PDF password if it asks.</li>
<li>Pay ₹99 by UPI, card or netbanking.</li><li>Download the Excel file. Red rows, if any, are the ones to compare against your PDF.</li></ol>
{FOOT.format(links=links)}
<p class="note">Not affiliated with {full}. The bank name is used only to describe compatibility.</p>"""
        (WEB / f"{slug}.html").write_text(page(slug, title, desc, body))

    for slug, (title, text) in USES.items():
        desc = title + ". Upload the PDF, get a checked Excel file in about a minute. ₹99."
        body = f"""<h1>{title}</h1><p>{text}</p><p><a class="cta" href="/">Convert a statement →</a></p>
<h2>What you get</h2><ul><li>A <b>Transactions</b> sheet: Date, Description, Debit, Credit, Balance and a Check column</li>
<li>A <b>Summary</b> sheet: bank, period, total debits and credits, printed vs recomputed closing balance</li>
<li>Works with SBI, HDFC, ICICI, Axis, Kotak, PNB and most other banks, including scanned and password-protected PDFs</li></ul>
{FOOT.format(links=links)}"""
        (WEB / f"{slug}.html").write_text(page(slug, title, desc, body))
    print(len(BANKS) + len(USES), "pages written")


if __name__ == "__main__":
    main()
