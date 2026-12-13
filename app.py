"""Demo UI: streamlit run app.py  (drag a bank statement PDF in, download Excel out)"""
import tempfile
from pathlib import Path
import streamlit as st
from statement2excel import extract, check, write_xlsx

st.set_page_config(page_title="Statement to Excel", layout="wide")
st.title("Bank statement PDF or photo → Excel")
st.caption("Every row is re-added: opening balance + credits − debits must equal the printed balance. Rows that don't add up are flagged red.")
files = st.file_uploader("Bank statement: one PDF, or photos of each page (in order)",
                         type=["pdf", "jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
if files:
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for i, f in enumerate(files):
            p = Path(d) / f"{i:03d}_{Path(f.name).name}"; p.write_bytes(f.getvalue()); paths.append(p)
        pdf = paths[0]
        with st.spinner("Reading statement..."):
            stmt, _ = extract(*paths)
        flags, running, closing_ok = check(stmt)
        out = pdf.with_suffix(".xlsx")
        bad = write_xlsx(stmt, flags, running, closing_ok, out)
        c1, c2, c3 = st.columns(3)
        c1.metric("Transactions", len(stmt.transactions))
        c2.metric("Rows needing review", bad)
        c3.metric("Closing balance", f"{running:,.2f} {stmt.currency}", "matches" if closing_ok else "MISMATCH")
        st.dataframe([{"Date": t.date, "Description": t.description, "Debit": t.debit or None,
                       "Credit": t.credit or None, "Balance": t.balance, "Check": fl or "OK"}
                      for t, fl in zip(stmt.transactions, flags)], use_container_width=True)
        st.download_button("Download Excel", out.read_bytes(), file_name=out.name)
