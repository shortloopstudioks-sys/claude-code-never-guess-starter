#!/usr/bin/env python3
"""PDF tables -> one checked Excel workbook (Data, Exceptions, Reconciliation, About).

usage:
  python pdf_to_excel.py INPUT.pdf [MORE.pdf ...] --out OUT.xlsx
         [--key SKU] [--numeric "Qty,Unit price,Amount"] [--required "SKU,Qty"]
         [--line-check "Amount=Qty*Unit price"] [--amount Amount] [--total-label Total]
         [--date "Date"] [--date-order auto|dmy|mdy|ymd]
         [--decimal auto|dot|comma] [--tolerance 0.01] [--summary OUT.json] [--strict]

Column names are matched case-insensitively and then used exactly as printed in the PDF header.
Date columns (--date) are stored as real Excel dates. With --date-order auto, 03/04/2026 is ambiguous and is
flagged, not guessed; 13/04/2026 and 2026-04-03 are certain. Impossible dates (31/02) are flagged.

Rules this script follows:
  * Nothing is guessed. A value it cannot read with certainty is left blank and listed on Exceptions.
  * Every data row keeps its source file and page, so any number can be traced back.
  * After writing, the workbook is re-opened and checked (row count, column sums, exception references).

Exit codes: 0 done (exceptions may exist), 1 self-check failed, 2 bad arguments / unreadable input,
            3 --strict and at least one exception.
Runs locally. Needs: pdfplumber, openpyxl.
"""
from __future__ import annotations

import argparse, json, re, sys
from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pdfplumber
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment

RED = PatternFill("solid", fgColor="F8D7D3")
AMBER = PatternFill("solid", fgColor="FCEBC5")
BOLD = Font(bold=True)

# ----------------------------------------------------------------- numbers
_CUR = re.compile(r"[€$£¥]|EUR|USD|GBP|CHF|SEK|NOK|DKK", re.I)
_UNAMBIG_COMMA = re.compile(r"^-?\d+,\d{1,2}$|^-?\d{1,3}(\.\d{3})+,\d+$")   # 12,5  1.234,56
_UNAMBIG_DOT = re.compile(r"^-?\d+\.\d{1,2}$|^-?\d{1,3}(,\d{3})+\.\d+$")    # 12.5  1,234.56
_AMBIG = re.compile(r"^-?\d{1,3}[.,]\d{3}$")                                  # 1,234 or 1.234


def clean_num_text(s: str) -> str:
    s = _CUR.sub("", s).replace(" ", "").replace(" ", "").replace(" ", "").replace("'", "")
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    if s.endswith("-"):
        neg, s = True, s[:-1]
    return ("-" if neg and not s.startswith("-") else "") + s


def infer_decimal(samples: list[str]) -> str | None:
    """Look only at unambiguous numbers and return 'comma' or 'dot' (majority), or None."""
    c = Counter()
    for raw in samples:
        s = clean_num_text(raw)
        if _UNAMBIG_COMMA.match(s):
            c["comma"] += 1
        elif _UNAMBIG_DOT.match(s):
            c["dot"] += 1
    if not c:
        return None
    (top, n), *rest = c.most_common()
    if rest and rest[0][1] == n:
        return None
    return top


def parse_number(raw, decimal: str | None) -> tuple[Decimal | None, str | None]:
    """Return (value, problem). problem is None when the value is certain."""
    if raw is None or str(raw).strip() == "":
        return None, "empty"
    s = clean_num_text(str(raw).strip())
    if not re.fullmatch(r"-?[\d.,]+", s):
        return None, "not a number"
    if _AMBIG.match(s) and decimal is None:
        return None, "ambiguous separator (thousands or decimal?)"
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
    elif "," in s:
        if decimal == "dot":
            if not re.fullmatch(r"-?\d{1,3}(,\d{3})+", s):
                return None, "comma in a number, but this document uses a dot for decimals"
            dec = None
        else:
            dec = ","
    elif "." in s:
        if decimal == "comma":
            if not re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
                return None, "dot in a number, but this document uses a comma for decimals"
            dec = None
        else:
            dec = "."
    else:
        dec = None
    if dec == ",":
        s = s.replace(".", "").replace(",", ".")
    elif dec == ".":
        s = s.replace(",", "")
    else:
        s = s.replace(",", "").replace(".", "")
    try:
        return Decimal(s), None
    except InvalidOperation:
        return None, "not a number"


_DATE_ISO = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$")
_DATE_XY = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2}|\d{4})$")


def parse_date(raw, order: str) -> tuple[date | None, str | None]:
    """Return (date, problem). order: auto | dmy | mdy | ymd. Never picks between day and month on its own."""
    s = (raw or "").strip()
    if not s:
        return None, "empty"
    m = _DATE_ISO.match(s)
    if m:
        y, a, b = map(int, m.groups())
        parts = (y, a, b)
    else:
        m = _DATE_XY.match(s)
        if not m:
            return None, "not a date this script reads (use dd/mm/yyyy, mm/dd/yyyy or yyyy-mm-dd)"
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            return None, "two-digit year: century not certain"
        if order == "dmy":
            parts = (y, b, a)
        elif order == "mdy":
            parts = (y, a, b)
        elif a > 12 and b <= 12:
            parts = (y, b, a)
        elif b > 12 and a <= 12:
            parts = (y, a, b)
        elif a == b:
            parts = (y, a, b)
        else:
            return None, "ambiguous date (day/month or month/day?): set --date-order"
    try:
        return date(*parts), None
    except ValueError:
        return None, "impossible date"


# ----------------------------------------------------------------- extraction
def norm_header(cells) -> tuple:
    return tuple(re.sub(r"\s+", " ", (c or "")).strip().lower() for c in cells)


def extract(pdf_path: Path, total_label: str):
    """Yield table rows with page numbers, plus the stated totals found in the page text."""
    rows, header, stated = [], None, []
    total_rx = re.compile(rf"^\s*{re.escape(total_label)}\b[^\d\-(]*([-(]?[\d][\d.,'\s ]*\)?)\s*(?:[€$£]|EUR|USD|GBP)?\s*$", re.I | re.M)
    with pdfplumber.open(pdf_path) as pdf:
        for pno, page in enumerate(pdf.pages, 1):
            for table in page.extract_tables():
                for r in table:
                    cells = [(c or "").replace("\n", " ").strip() for c in r]
                    if not any(cells):
                        continue
                    if header is None:
                        header = cells
                        continue
                    if norm_header(cells) == norm_header(header):
                        continue  # header repeated on a new page
                    if cells and cells[0].strip().lower().startswith(total_label.lower()):
                        continue  # a total row inside the table is reconciliation, not data
                    rows.append({"page": pno, "cells": cells})
            text = page.extract_text() or ""
            for m in total_rx.finditer(text):
                stated.append({"page": pno, "raw": m.group(1).strip()})
    return header, rows, stated


# ----------------------------------------------------------------- main build
def build(args) -> dict:
    numeric = [c.strip() for c in (args.numeric or "").split(",") if c.strip()]
    required = [c.strip() for c in (args.required or "").split(",") if c.strip()]
    dates = [c.strip() for c in (args.date or "").split(",") if c.strip()]
    line_check = None
    if args.line_check:
        m = re.fullmatch(r"\s*(.+?)\s*=\s*(.+?)\s*\*\s*(.+?)\s*", args.line_check)
        if not m:
            raise SystemExit("--line-check must look like 'Amount=Qty*Unit price'")
        line_check = m.groups()

    data_rows, exceptions, recon = [], [], []
    header_ref = None
    for pdf_path in args.inputs:
        header, rows, stated = extract(pdf_path, args.total_label)
        if header is None:
            exceptions.append(dict(file=pdf_path.name, page="", row="", column="", raw="",
                                   issue="no table found", action="Check the PDF is not a scan; scans need OCR first."))
            recon.append(dict(file=pdf_path.name, rows=0, column=args.amount or "", sum=None, stated=None, diff=None,
                              status="NO TABLE"))
            continue
        if header_ref is None:
            header_ref = header
        elif norm_header(header) != norm_header(header_ref):
            exceptions.append(dict(file=pdf_path.name, page=1, row="", column="", raw=" | ".join(header),
                                   issue="different column headers from the first file",
                                   action="Columns were matched by position. Confirm the layout is the same."))
        col_idx = {h.lower(): i for i, h in enumerate(header_ref)}

        def canon(name):
            """Match a column name case-insensitively and return it exactly as printed in the header."""
            if name is None:
                return None
            k = re.sub(r"\s+", " ", name).strip().lower()
            if k not in col_idx:
                raise SystemExit(f"column '{name}' not in header {header_ref}")
            return header_ref[col_idx[k]]
        numeric, required, dates = [canon(c) for c in numeric], [canon(c) for c in required], [canon(c) for c in dates]
        args.key, args.amount = canon(args.key), canon(args.amount)
        if line_check:
            line_check = tuple(canon(c) for c in line_check)
        both = set(numeric) & set(dates)
        if both:
            raise SystemExit(f"column(s) {sorted(both)} given as both --numeric and --date")

        decimal = {"dot": "dot", "comma": "comma"}.get(args.decimal) or infer_decimal(
            [r["cells"][col_idx[c.lower()]] for r in rows for c in numeric if col_idx[c.lower()] < len(r["cells"])]
            + [s["raw"] for s in stated])

        for r in rows:
            rid = len(data_rows) + 1
            cells = r["cells"]
            rec = {"_id": rid, "_file": pdf_path.name, "_page": r["page"], "_status": "OK"}
            def flag(col, raw, issue, action):
                exceptions.append(dict(file=pdf_path.name, page=r["page"], row=rid, column=col, raw=raw, issue=issue, action=action))
                rec["_status"] = "CHECK"
            if len(cells) != len(header_ref):
                flag("", " | ".join(cells), f"{len(cells)} cells, header has {len(header_ref)}",
                     "Row kept as read; check it against the PDF.")
            for i, h in enumerate(header_ref):
                raw = cells[i] if i < len(cells) else ""
                if h in numeric:
                    val, prob = parse_number(raw, decimal)
                    if prob == "empty":
                        rec[h] = None
                        if h in required:
                            flag(h, raw, "required value missing", "Ask the client for the value. Left blank.")
                    elif prob:
                        rec[h] = None
                        flag(h, raw, prob, "Left blank. Read it on the PDF page and enter it by hand.")
                    else:
                        rec[h] = val
                elif h in dates:
                    val, prob = parse_date(raw, args.date_order)
                    rec[h] = val
                    if prob == "empty":
                        if h in required:
                            flag(h, raw, "required value missing", "Ask the client for the value. Left blank.")
                    elif prob:
                        flag(h, raw, prob, "Left blank. Read it on the PDF page, or set --date-order if the client confirms it.")
                else:
                    rec[h] = raw
                    if h in required and not raw:
                        flag(h, raw, "required value missing", "Ask the client for the value. Left blank.")
            if line_check:
                tgt, a, b = line_check
                if all(isinstance(rec.get(x), Decimal) for x in (tgt, a, b)):
                    exp = (rec[a] * rec[b]).quantize(Decimal("0.01"))
                    if abs(exp - rec[tgt]) > Decimal(str(args.tolerance)):
                        flag(tgt, str(rec[tgt]), f"{a} x {b} = {exp}, PDF says {rec[tgt]}",
                             "Kept the PDF value. Ask which one is right.")
            data_rows.append(rec)

        if args.key:
            seen = Counter(rec[args.key] for rec in data_rows if rec["_file"] == pdf_path.name and rec.get(args.key))
            for rec in data_rows:
                if rec["_file"] == pdf_path.name and seen.get(rec.get(args.key), 0) > 1:
                    exceptions.append(dict(file=pdf_path.name, page=rec["_page"], row=rec["_id"], column=args.key,
                                           raw=rec[args.key], issue=f"{args.key} appears {seen[rec[args.key]]} times",
                                           action="Both rows kept. Confirm whether this is a duplicate or two lines."))
                    rec["_status"] = "CHECK"

        if args.amount:
            mine = [x for x in data_rows if x["_file"] == pdf_path.name]
            total = sum((x[args.amount] for x in mine if isinstance(x.get(args.amount), Decimal)), Decimal("0"))
            blanks = sum(1 for x in mine if x.get(args.amount) is None)
            st = None
            if stated:
                st, prob = parse_number(stated[-1]["raw"], decimal)
            if st is None:
                status = "NO STATED TOTAL"
            elif abs(st - total) <= Decimal(str(args.tolerance)):
                status = "MATCH" if not blanks else "MATCH (but blank amounts exist)"
            else:
                status = "MISMATCH"
            recon.append(dict(file=pdf_path.name, rows=len(mine), column=args.amount, sum=total, stated=st,
                              diff=(total - st) if st is not None else None, status=status,
                              pages=Counter(x["_page"] for x in mine)))
            if status == "MISMATCH":
                exceptions.append(dict(file=pdf_path.name, page=stated[-1]["page"], row="", column=args.amount,
                                       raw=stated[-1]["raw"], issue=f"sum of rows {total} vs stated total {st} (diff {total - st})",
                                       action="Look at the rows flagged above first; one of them usually explains the gap."))

    if header_ref is None:
        raise SystemExit("no table found in any input")
    write_xlsx(args, header_ref, numeric, data_rows, exceptions, recon, dates)
    summary = {
        "inputs": [p.name for p in args.inputs], "out": str(args.out), "rows": len(data_rows),
        "rows_to_check": sum(1 for r in data_rows if r["_status"] == "CHECK"), "exceptions": len(exceptions),
        "reconciliation": [{k: (str(v) if isinstance(v, Decimal) else v) for k, v in r.items() if k != "pages"} for r in recon],
    }
    summary["date_columns"] = {d: {"read": sum(1 for r in data_rows if isinstance(r.get(d), date)),
                                   "blank_or_flagged": sum(1 for r in data_rows if not isinstance(r.get(d), date))} for d in dates}
    summary["self_check"] = self_check(args.out, header_ref, numeric, data_rows, exceptions, dates)
    return summary


def write_xlsx(args, header, numeric, data_rows, exceptions, recon, dates=()):
    wb = Workbook()
    ws = wb.active; ws.title = "Data"
    cols = ["source_file", "page"] + header + ["status"]
    ws.append(cols)
    for rec in data_rows:
        ws.append([rec["_file"], rec["_page"]] + [float(rec[h]) if isinstance(rec.get(h), Decimal) else rec.get(h) for h in header] + [rec["_status"]])
        for i, h in enumerate(header):
            if h in dates and rec.get(h) is not None:
                ws.cell(row=ws.max_row, column=i + 3).number_format = "yyyy-mm-dd"
        if rec["_status"] == "CHECK":
            for c in ws[ws.max_row]:
                c.fill = AMBER
    ex = wb.create_sheet("Exceptions")
    ex.append(["file", "page", "data row", "column", "value as read", "issue", "what to do"])
    for e in exceptions:
        ex.append([e["file"], e["page"], e["row"], e["column"], str(e["raw"]), e["issue"], e["action"]])
        for c in ex[ex.max_row]:
            c.fill = RED
    rc = wb.create_sheet("Reconciliation")
    rc.append(["file", "rows extracted", "column", "sum of rows", "stated total in PDF", "difference", "status", "rows per page"])
    for r in recon:
        f = lambda v: float(v) if isinstance(v, Decimal) else v
        rc.append([r["file"], r["rows"], r["column"], f(r["sum"]), f(r["stated"]), f(r["diff"]), r["status"],
                   ", ".join(f"p{p}: {n}" for p, n in sorted(r.get("pages", {}).items()))])
        if r["status"] != "MATCH":
            rc[rc.max_row][6].fill = RED
    ab = wb.create_sheet("About")
    for line in [
        ["Built", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")],
        ["Command", " ".join(sys.argv)],
        ["Rule", "Nothing is guessed: unreadable values are blank and listed on Exceptions."],
        ["Rule", "Amber rows on Data are the rows listed on Exceptions."],
        ["Rule", "Every row keeps its source file and page number."],
    ]:
        ab.append(line)
    for sh in wb.worksheets:
        for c in sh[1]:
            c.font = BOLD
        sh.freeze_panes = "A2"
        for col in sh.columns:
            width = max(len(str(c.value or "")) for c in col[:200])
            sh.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)
    wb.save(args.out)


def self_check(path, header, numeric, data_rows, exceptions, dates=()) -> dict:
    """Re-open the saved file and compare it with what was extracted."""
    wb = load_workbook(path, read_only=True)
    rows = list(wb["Data"].iter_rows(values_only=True))
    hdr, body = rows[0], rows[1:]
    problems = []
    if len(body) != len(data_rows):
        problems.append(f"Data has {len(body)} rows, extracted {len(data_rows)}")
    for h in numeric:
        i = hdr.index(h)
        a = sum(Decimal(str(r[i])) for r in body if r[i] is not None)
        b = sum((x[h] for x in data_rows if isinstance(x.get(h), Decimal)), Decimal("0"))
        if abs(a - b) > Decimal("0.005"):
            problems.append(f"column {h}: sheet sum {a} != extracted sum {b}")
    for h in dates:
        i = hdr.index(h)
        got = [r[i].date() if isinstance(r[i], datetime) else r[i] for r in body]
        want = [x.get(h) for x in data_rows]
        if got != want:
            problems.append(f"date column {h}: sheet values differ from parsed dates")
    ex = list(wb["Exceptions"].iter_rows(values_only=True))[1:]
    if len(ex) != len(exceptions):
        problems.append(f"Exceptions sheet has {len(ex)} rows, expected {len(exceptions)}")
    ids = {r["_id"] for r in data_rows}
    for e in ex:
        if e[2] not in (None, "") and e[2] not in ids:
            problems.append(f"exception points to missing data row {e[2]}")
    status_i = hdr.index("status")
    flagged = {e[2] for e in ex if e[2] not in (None, "")}
    for n, r in enumerate(body, 1):
        if (r[status_i] == "CHECK") != (n in flagged):
            problems.append(f"data row {n}: status {r[status_i]} does not match Exceptions")
    wb.close()
    return {"passed": not problems, "problems": problems}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--key")
    ap.add_argument("--numeric")
    ap.add_argument("--required")
    ap.add_argument("--line-check")
    ap.add_argument("--amount")
    ap.add_argument("--total-label", default="Total")
    ap.add_argument("--date", help="comma-separated date columns")
    ap.add_argument("--date-order", default="auto", choices=["auto", "dmy", "mdy", "ymd"])
    ap.add_argument("--decimal", default="auto", choices=["auto", "dot", "comma"])
    ap.add_argument("--tolerance", type=float, default=0.01)
    ap.add_argument("--summary", type=Path)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    for p in args.inputs:
        if not p.is_file():
            print(f"not a file: {p}", file=sys.stderr); sys.exit(2)
    try:
        summary = build(args)
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr); sys.exit(2)
        raise
    out = json.dumps(summary, indent=2, default=str)
    if args.summary:
        args.summary.write_text(out)
    print(out)
    if not summary["self_check"]["passed"]:
        sys.exit(1)
    if args.strict and summary["exceptions"]:
        sys.exit(3)


if __name__ == "__main__":
    main()
