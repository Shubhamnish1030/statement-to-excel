# Launching the pay-per-use site

The code is done and tested. Four steps need you, because they're accounts in your name.

## 1. Razorpay (≈15 min to sign up; activation takes 1-3 business days)
1. Sign up at razorpay.com → "Accept payments" → individual / unregistered business, with your PAN and bank account.
2. Website URL: the Render URL from step 2 (`https://statement-to-excel-xxxx.onrender.com`). The site already has the pages Razorpay checks: Terms, Privacy, Refunds & delivery, Contact, and pricing on the home page.
3. Business category: "Software / SaaS" or "IT services". Description: "Online tool that converts bank statement PDFs to Excel, ₹99 per statement."
4. Before activation you can still use **Test Mode**: Settings → API Keys → generate test keys (`rzp_test_...`). Put them in Render (step 2) and pay with Razorpay's test UPI/cards to check the whole flow.
5. Once activated, generate **Live** keys and replace the test keys in Render.

## 2. Render hosting (≈10 min, free)
1. render.com → sign in with GitHub → New → Blueprint → pick the `statement-to-excel` repo. It reads `render.yaml`.
2. Fill in the secret env vars:
   - `ANTHROPIC_API_KEY`: the content of `~/.anthropic_key` (paste it straight into Render, never into a chat)
   - `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`
   - `CONTACT_EMAIL`: e.g. shubhamchandrawanshijsr@gmail.com
   - `OWNER_NAME`: your full name (Razorpay wants the policy pages to name the operator)
3. The free plan sleeps after 15 min idle (first visit then takes ~50 s to wake). Switch to Starter ($7/mo) after the first few sales.

## 3. Set an Anthropic spend limit
console.anthropic.com → Limits: set a monthly cap (e.g. $20). Each statement costs ~₹6-60 in API fees, always paid for before the model runs.

## 4. Google Search Console (≈5 min)
search.google.com/search-console → add the site URL → verify (HTML tag method: tell Claude the tag, it gets added) → submit `/sitemap.xml`.
The 10 search pages (SBI/HDFC/ICICI/Axis/Kotak/PNB + ITR/Tally/loan/any-bank) start getting indexed in days, and traffic grows over weeks.

## Launch posts (no DMs; post once, link the site)
Check each community's self-promo rules first. Don't post the same text in many places on the same day.

**r/SideProject, r/IndiaInvestments weekly thread, r/developersIndia showcase:**
> I built a bank statement PDF → Excel converter that checks its own work
>
> Most converters copy text, so wrapped UPI narrations become extra rows. AI chatbots read
> it better but can silently misread a digit. This one uses Claude to extract the transactions,
> then plain Python re-adds every row against the printed running balance, and any row that
> doesn't add up is highlighted red. Handles password-protected PDFs and scans.
> ₹99 per statement, automatic refund if it can't read it, files deleted after 30 min.
> Would love feedback on the formats it breaks on: [link]

**Product Hunt / Indie Hackers / X:** same text, lead with the "checks its own work" angle.

## Ops
- Refund manually if someone emails within 7 days (Razorpay dashboard → Payments → Refund).
- If the logs show "REFUND FAILED", refund that payment ID by hand the same day.
- Regenerate search pages after editing `gen_pages.py`: `.venv/bin/python gen_pages.py`
- Tests: `.venv/bin/python -m pytest -q tests` (no API cost)
