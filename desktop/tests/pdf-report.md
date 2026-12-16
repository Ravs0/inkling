# PDF fixing tests

Messy contracts made as PDFs four ways: Word (Times New Roman, justified, hanging clause numbers), Arial left-aligned, Georgia justified with bold run-in headings, and a full two-page Word contract with page-number footers and a bordered table. Inkling's fast fixer corrected each one inside the PDF.

| PDF | Pages | Time | Fixes | Paragraphs rewritten | Pages re-flowed | Left as comments | Expected corrections | Other text kept | Colliding lines | Comments |
|---|---|---|---|---|---|---|---|---|---|---|
| word-tnr | 1 | 0.95 s | 37 | 10 | 1 | 0 | 17/17 | yes | 0 | 6 |
| arial-left | 1 | 1.08 s | 37 | 9 | 1 | 0 | 17/17 | yes | 0 | 5 |
| georgia-runin | 1 | 0.51 s | 37 | 9 | 1 | 0 | 17/17 | yes | 0 | 5 |
| word-dense | 2 | 2.53 s | 111 | 27 | 2 | 0 | 19/19 | yes | 0 | 5 |

Word + Claude rewrite of word-tnr.pdf: 47 s, 9 paragraphs redrafted, Word file attached inside the PDF: word-tnr (Inkling rewrite).docx.
