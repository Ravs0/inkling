# Inkling case studies

Run 22 November 2026, 14:26. Any app: 12/12 passed. Word: 12/12 passed.

| # | Case | What it tests | Any app | Word |
|---|---|---|---|---|
| 1 | Service fees | “shall”, Indian money format, numbers in words, spelling, defined terms | PASS | PASS |
| 2 | Lease rent and deposit | money in lakh, day-first dates, months in words | PASS | PASS |
| 3 | Loan interest | US dollars in words, percentages, doublets, high-interest warning | PASS | PASS |
| 4 | Confidentiality | doublets “each and every” and “null and void”, years in words | PASS | PASS |
| 5 | Employee non-compete | warning: restraint after the contract ends is void (s.27) | PASS | PASS |
| 6 | Delay penalty | warning: penalty clauses (s.74), money format | PASS | PASS |
| 7 | One-sided arbitrator | warning: one party can't appoint the sole arbitrator | PASS | PASS |
| 8 | Plain English and typos | prior to → before, misspellings, repeated words | PASS | PASS |
| 9 | Notice and dates | days’ notice, with effect from → from, day-first dates | PASS | PASS |
| 10 | Minor and court bar | warnings: a minor can’t contract (s.11); barring courts is void (s.28) | PASS | PASS |
| 11 | Licence royalty | defined terms learned from the opening paragraph, percentages | PASS | PASS |
| 12 | Vague distribution duty | warnings: “best efforts” and “and/or” | PASS | PASS |

### 1. Service fees

**Typed:** the client will pay Rs 1,50,000/- within 30 days of reciept of a valid invoice.

**Inkling, any app:** The Client shall pay INR 1,50,000 (Indian Rupees One Lakh Fifty Thousand only) within thirty (30) days of receipt of a valid invoice.

**Inkling in Word:** The Client shall pay INR 1,50,000 (Indian Rupees One Lakh Fifty Thousand only) within thirty (30) days of receipt of a valid invoice.

**Warnings expected:** none · **raised:** none

### 2. Lease rent and deposit

**Typed:** the tenant must pay monthly rent of Rs 25000 on or before 05/06/2026 and a security deposit of Rs 2 lakh for a period of 36 months.

**Inkling, any app:** The tenant shall pay monthly rent of INR 25,000 (Indian Rupees Twenty-Five Thousand only) on or before 5 June 2026 and a security deposit of INR 2,00,000 (Indian Rupees Two Lakh only) for a period of thirty-six (36) months.

**Inkling in Word:** The tenant shall pay monthly rent of INR 25,000 (Indian Rupees Twenty-Five Thousand only) on or before 5 June 2026 and a security deposit of INR 2,00,000 (Indian Rupees Two Lakh only) for a period of thirty-six (36) months.

**Warnings expected:** none · **raised:** none

### 3. Loan interest

**Typed:** the borrower will repay the loan of $50,000 with interest at 36% per annum, and any and all disputes go to the courts at Delhi.

**Inkling, any app:** The borrower shall repay the loan of USD 50,000 (US Dollars Fifty Thousand only) with interest at thirty-six per cent (36%) per annum, and all disputes go to the courts at Delhi.

**Inkling in Word:** The borrower shall repay the loan of USD 50,000 (US Dollars Fifty Thousand only) with interest at thirty-six per cent (36%) per annum, and all disputes go to the courts at Delhi.

**Warnings expected:** interest · **raised:** interest

### 4. Confidentiality

**Typed:** the recipient will not disclose confidential information each and every time for 2 years, and this obligation is null and void if the information becomes public.

**Inkling, any app:** The recipient shall not disclose confidential information each time for two (2) years, and this obligation is void if the information becomes public.

**Inkling in Word:** The recipient shall not disclose confidential information each time for two (2) years, and this obligation is void if the information becomes public.

**Warnings expected:** none · **raised:** none

### 5. Employee non-compete

**Typed:** the employee shall not work for any competitor for 1 year after termination of employment.

**Inkling, any app:** The employee shall not work for any competitor for one (1) year after termination of employment.

**Inkling in Word:** The employee shall not work for any competitor for one (1) year after termination of employment.

**Warnings expected:** s27 · **raised:** s27

### 6. Delay penalty

**Typed:** if the supplier delays delivery, a penalty of Rs 10000 per day shall apply.

**Inkling, any app:** If the supplier delays delivery, a penalty of INR 10,000 (Indian Rupees Ten Thousand only) per day shall apply.

**Inkling in Word:** If the supplier delays delivery, a penalty of INR 10,000 (Indian Rupees Ten Thousand only) per day shall apply.

**Warnings expected:** penalty · **raised:** penalty

### 7. One-sided arbitrator

**Typed:** any dispute shall be referred to a sole arbitrator appointed by the Company.

**Inkling, any app:** Any dispute shall be referred to a sole arbitrator appointed by the Company.

**Inkling in Word:** Any dispute shall be referred to a sole arbitrator appointed by the Company.

**Warnings expected:** unarb · **raised:** unarb

### 8. Plain English and typos

**Typed:** prior to the commencment date, the vendor shall procede in accordance with the agreemnet and the the purchase order.

**Inkling, any app:** Before the commencement date, the vendor shall proceed in accordance with the agreement and the purchase order.

**Inkling in Word:** Before the commencement date, the vendor shall proceed in accordance with the agreement and the purchase order.

**Warnings expected:** none · **raised:** none

### 9. Notice and dates

**Typed:** either party may terminate by giving 3 months written notice with effect from 15/08/2026.

**Inkling, any app:** Either party may terminate by giving three (3) months’ written notice from 15 August 2026.

**Inkling in Word:** Either party may terminate by giving three (3) months’ written notice from 15 August 2026.

**Warnings expected:** none · **raised:** none

### 10. Minor and court bar

**Typed:** the seller, aged 16 years, waives the right to approach any court for any claim.

**Inkling, any app:** The seller, aged sixteen (16) years, waives the right to approach any court for any claim.

**Inkling in Word:** The seller, aged sixteen (16) years, waives the right to approach any court for any claim.

**Warnings expected:** minor, ouster · **raised:** minor, ouster

### 11. Licence royalty

**Typed:** the licensee will pay the licensor a royalty of 5% of net sales.

**Inkling, any app:** The Licensee shall pay the Licensor a royalty of five per cent (5%) of net sales.

**Inkling in Word:** The Licensee shall pay the Licensor a royalty of five per cent (5%) of net sales.

**Warnings expected:** none · **raised:** none

### 12. Vague distribution duty

**Typed:** the distributor shall use best efforts to promote and/or sell the products.

**Inkling, any app:** The distributor shall use best efforts to promote and/or sell the products.

**Inkling in Word:** The distributor shall use best efforts to promote and/or sell the products.

**Warnings expected:** best, andor · **raised:** andor, best
