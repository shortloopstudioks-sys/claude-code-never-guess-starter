---
name: pdf-to-excel-with-checks
description: Convert tables in text-based PDFs (invoices, statements, price lists) into one Excel workbook with a Data sheet, an Exceptions sheet for every value that could not be read with certainty, and a Reconciliation sheet comparing the sum of rows with the total printed in the PDF. Use when a client sends PDFs and wants a spreadsheet they can trust.
argument-hint: "<pdf or folder> [what the columns are]"
---

# PDF to Excel, with checks

Script: `${CLAUDE_SKILL_DIR}/scripts/pdf_to_excel.py` (needs `pdfplumber`, `openpyxl`; see `requirements.txt`).

## Steps

1. **Look before you run.** Open one PDF page with the Read tool. Note: the column headers exactly as printed, which columns are numbers, the key column (SKU, invoice line id), the label of the printed total ("Total", "Total TTC", "Amount due"), and whether decimals use a comma or a dot.
   - If the PDF is a scan (no selectable text), stop and tell the user: this script does not do OCR.
2. **Run on ONE file first** (the sample step) and show the user the Exceptions and Reconciliation sheets before running the rest:
   ```bash
   python "${CLAUDE_SKILL_DIR}/scripts/pdf_to_excel.py" input/invoice_01.pdf --out work/sample.xlsx \
     --key SKU --numeric "Qty,Unit price,Amount" --required "SKU,Qty" \
     --line-check "Amount=Qty*Unit price" --amount Amount --total-label Total \
     --summary work/sample_summary.json
   ```
   Column names are matched case-insensitively and written exactly as printed in the PDF header. `--decimal comma|dot` forces the separator; leave it on `auto` unless the sample shows a problem.
   Date columns: add `--date "Date"`. They are stored as real Excel dates. With the default `--date-order auto`, a date like 03/04/2026 is flagged as ambiguous instead of guessed; pass `--date-order dmy` or `mdy` only when the client or the document confirms the order.
3. **Full run** on all files into `output/`, with `--summary output/summary.json`.
4. **Read the summary JSON.** `self_check.passed` must be `true`. If it is `false`, the workbook does not match what was extracted: do not deliver, investigate.
5. **Report honestly:** rows extracted, rows to check, reconciliation status per file. A `MISMATCH` is a finding to show the client, not something to "fix" by editing numbers.

## Rules

- Never type a value into the Data sheet to make a total match. Values the script could not read stay blank and stay on Exceptions.
- Never delete an Exceptions row. If you resolved one with the client's answer, record the answer in a `client answers` note and re-run.
- Exit code 3 with `--strict` means exceptions exist. That is normal for real client files; it is a signal, not a failure.
