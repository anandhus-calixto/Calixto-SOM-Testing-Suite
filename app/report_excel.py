"""
report_excel.py
Writes the Excel test report in the layout of the paper report
(AM64X_Test_Report.xlsx): Calixto logo, title, Doc no / Customer / Part no,
grouped column headers, one row per SOM (at least 25 rows) and the
Tested / Verified / Approved By block.

Sheet 1 "Power & Visual Inspection": only when the board config has
         "inspection" (one column per item, grouped as in the config).
Sheet 2 "Peripheral Test": one column per peripheral test (and display).
"""
import os
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

LOGO_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "report_logo.png")
MIN_ROWS = 25            # the paper form always has 25 numbered rows

THIN = Side(style="thin")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)

F_TITLE = Font(name="Arial", size=14, bold=True)
F_META = Font(name="Calibri", size=12)
F_HEAD = Font(name="Calibri", size=10, bold=True)
F_CELL = Font(name="Calibri", size=9, bold=True)
F_SIGN = Font(name="Calibri", size=10)

FILL_HEAD = PatternFill("solid", start_color="D9E1F2", end_color="D9E1F2")
FILL_PASS = PatternFill("solid", start_color="C6EFCE", end_color="C6EFCE")
FILL_FAIL = PatternFill("solid", start_color="FFC7CE", end_color="FFC7CE")
F_PASS = Font(name="Calibri", size=9, bold=True, color="006100")
F_FAIL = Font(name="Calibri", size=9, bold=True, color="9C0006")
F_NONE = Font(name="Calibri", size=9, color="808080")


def _style_range(ws, cell_range, font=None, align=None, fill=None, border=BOX):
    for row in ws[cell_range]:
        for c in row:
            if border is not None:
                c.border = border
            if font is not None:
                c.font = font
            if align is not None:
                c.alignment = align
            if fill is not None:
                c.fill = fill


def _merge(ws, r1, c1, r2, c2, value=None, **style):
    rng = f"{get_column_letter(c1)}{r1}:{get_column_letter(c2)}{r2}"
    if (r1, c1) != (r2, c2):
        ws.merge_cells(rng)
    if value is not None:
        ws.cell(row=r1, column=c1, value=value)
    _style_range(ws, rng, **style)


def _write_sheet(ws, title, part_no, groups, sessions, cell_fn, remarks_fn):
    """groups: [(GROUP HEADER, [(column header, key), ...]), ...]
    cell_fn(session, key) -> (text, kind) with kind "pass" / "fail" / "none".
    remarks_fn(session) -> text for the REMARKS column."""
    n_items = sum(len(cols) for _g, cols in groups)
    last = 3 + n_items + 1                  # A=SL NO, B:C=BOARD NO, ..., REMARKS
    remarks_col = last

    # Column widths
    ws.column_dimensions["A"].width = 7
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 14
    for col in range(4, remarks_col):
        ws.column_dimensions[get_column_letter(col)].width = 12
    ws.column_dimensions[get_column_letter(remarks_col)].width = 30

    # Rows 1-3: logo + title, right-hand box
    ws.row_dimensions[1].height = 15
    ws.row_dimensions[2].height = 42
    ws.row_dimensions[3].height = 17
    _merge(ws, 1, 1, 3, last - 1, f"Test Report\n{title}", font=F_TITLE, align=CENTER, border=None)
    _style_range(ws, f"A1:{get_column_letter(last - 1)}3", border=None)
    for c in range(1, last):
        ws.cell(row=1, column=c).border = Border(top=THIN)
        ws.cell(row=3, column=c).border = Border(bottom=THIN)
    ws.cell(row=1, column=1).border = Border(top=THIN, left=THIN)
    ws.cell(row=2, column=1).border = Border(left=THIN)
    ws.cell(row=3, column=1).border = Border(bottom=THIN, left=THIN)
    _merge(ws, 1, last, 3, last, border=BOX)
    if os.path.exists(LOGO_PATH):
        try:
            from openpyxl.drawing.image import Image as XLImage
            logo = XLImage(LOGO_PATH)
            logo.height = 66
            logo.width = int(66 * 334 / 116)
            ws.add_image(logo, "A1")
        except Exception:
            pass   # Pillow missing: report without the logo

    # Row 4: Doc no / Customer / Part no
    ws.row_dimensions[4].height = 18
    third = max(1, last // 3)
    _merge(ws, 4, 1, 4, third, "Doc no. :", font=F_META, align=LEFT)
    _merge(ws, 4, third + 1, 4, 2 * third, "Customer :", font=F_META, align=LEFT)
    _merge(ws, 4, 2 * third + 1, 4, last, f"Part no. : {part_no}", font=F_META, align=LEFT)

    # Rows 5-6: headers
    ws.row_dimensions[5].height = 18
    ws.row_dimensions[6].height = 32
    head = dict(font=F_HEAD, align=CENTER, fill=FILL_HEAD)
    _merge(ws, 5, 1, 6, 1, "SL. NO", **head)
    _merge(ws, 5, 2, 6, 3, "BOARD NO.", **head)
    col = 4
    for group, cols in groups:
        _merge(ws, 5, col, 5, col + len(cols) - 1, group.upper(), **head)
        for header, _key in cols:
            _merge(ws, 6, col, 6, col, header, **head)
            col += 1
    _merge(ws, 5, remarks_col, 6, remarks_col, "REMARKS", **head)

    # Data rows
    first = 7
    n_rows = max(MIN_ROWS, len(sessions))
    for i in range(n_rows):
        r = first + i
        ws.row_dimensions[r].height = 18
        _merge(ws, r, 1, r, 1, i + 1, font=F_CELL, align=CENTER)
        session = sessions[i] if i < len(sessions) else None
        _merge(ws, r, 2, r, 3, session["som_serial"] if session else None, font=F_CELL, align=CENTER)
        col = 4
        for _group, cols in groups:
            for _header, key in cols:
                c = ws.cell(row=r, column=col)
                c.border = BOX
                c.alignment = CENTER
                c.font = F_CELL
                if session:
                    text, kind = cell_fn(session, key)
                    c.value = text
                    if kind == "pass":
                        c.fill, c.font = FILL_PASS, F_PASS
                    elif kind == "fail":
                        c.fill, c.font = FILL_FAIL, F_FAIL
                    else:
                        c.font = F_NONE
                col += 1
        rem = ws.cell(row=r, column=remarks_col, value=remarks_fn(session) if session else None)
        rem.border, rem.alignment, rem.font = BOX, LEFT, F_CELL
        if session and rem.value:
            lines = str(rem.value).count("\n") + 1
            ws.row_dimensions[r].height = max(18, 13 * lines)

    # Sign-off block
    r = first + n_rows
    testers = sorted({s["tester"] for s in sessions if s.get("tester") not in (None, "", "N/A")})
    dates = sorted({s["timestamp"][:10] for s in sessions if s.get("timestamp")})
    date_text = dates[0] if len(dates) == 1 else (f"{dates[0]} to {dates[-1]}" if dates else "")
    name_end = max(4, last - 4)
    for i, label in enumerate(("Tested By", "Verified By", "Approved By")):
        row = r + i
        ws.row_dimensions[row].height = 20
        _merge(ws, row, 1, row, 2, label, font=F_SIGN, align=LEFT)
        _merge(ws, row, 3, row, name_end, ", ".join(testers) if i == 0 else None, font=F_SIGN, align=LEFT)
        _merge(ws, row, name_end + 1, row, name_end + 1, "Date", font=F_SIGN, align=LEFT)
        _merge(ws, row, name_end + 2, row, last, date_text if i == 0 else None, font=F_SIGN, align=LEFT)

    # Print: A4 landscape, fit to one page wide
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = 9
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_area = f"A1:{get_column_letter(last)}{r + 2}"
    ws.freeze_panes = "D7"


def write_report(path, board_name, part_no, sessions, inspection_cfg, peripherals,
                 key_fn, item_name_fn):
    """sessions: list of saved-session dicts (som_serial, evb_serial,
    tester, timestamp, results). peripherals: [(key, column header)].
    key_fn(group, item) -> results key of an inspection item."""
    title = f"{board_name} SOM"
    wb = Workbook()
    wb.remove(wb.active)

    def status(session, key):
        return str(session["results"].get(key, {}).get("status", ""))

    if inspection_cfg:
        groups = []
        fault_keys = set()
        for group_name, items in inspection_cfg:
            cols = []
            for item in items:
                name = item_name_fn(item)
                key = key_fn(group_name, name)
                if not isinstance(item, str):
                    fault_keys.add(key)
                cols.append((name.upper() if not isinstance(item, str) else name, key))
            groups.append((group_name, cols))

        def inspect_cell(session, key):
            st = status(session, key)
            if st == "PASS":
                return ("NIL" if key in fault_keys else "OK"), "pass"
            if st.startswith("FAIL"):
                return (st.split(":", 1)[1].strip() if ":" in st else "FAIL"), "fail"
            return "-", "none"

        def inspect_remarks(session):
            missing = [name for _g, cols in groups for name, key in cols if not status(session, key)]
            return f"Not checked: {', '.join(missing)}" if missing else ""

        _write_sheet(wb.create_sheet("Power & Visual Inspection"), title, part_no,
                     groups, sessions, inspect_cell, inspect_remarks)

    def periph_cell(session, key):
        st = status(session, key)
        if st == "PASS":
            return "PASS", "pass"
        if st.startswith("FAIL"):
            return "FAIL", "fail"
        if st:
            return st, "none"
        return "-", "none"

    def periph_remarks(session):
        notes = []
        for key, header in peripherals:
            res = session["results"].get(key, {})
            if str(res.get("status", "")).startswith("FAIL"):
                detail = str(res.get("detail", "")).strip().splitlines()
                notes.append(f"{header}: {detail[0][:80] if detail else 'FAIL'}")
        if session.get("evb_serial") not in (None, "", "N/A"):
            notes.append(f"EVB: {session['evb_serial']}")
        return "\n".join(notes)

    _write_sheet(wb.create_sheet("Peripheral Test"), title, part_no,
                 [("Peripheral Test", [(h, k) for k, h in peripherals])],
                 sessions, periph_cell, periph_remarks)

    wb.properties.creator = "Calixto SOM Testing Suite"
    wb.properties.created = datetime.now()
    wb.save(path)
