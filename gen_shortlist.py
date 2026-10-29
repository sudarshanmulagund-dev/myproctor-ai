import os
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation

BRANCHES = {
    "Computer Science":       "CS",
    "Information Technology": "IT",
    "Electronics":            "EC",
    "Mechanical":             "ME",
    "Civil":                  "CE",
}
SEMESTERS = [f"Semester {i}" for i in range(1, 9)]
VALID_REASONS = [
    "Attendance < 60%",
    "Not registered for exam",
    "Fee not paid",
    "Disciplinary action",
    "Other",
]

OUT_DIR = r"C:\Users\Sudarshan\OneDrive\Desktop\Shortlist_Excels"
os.makedirs(OUT_DIR, exist_ok=True)


def sc(cell, fill=None, font=None, align=None, border=None):
    if fill:   cell.fill = fill
    if font:   cell.font = font
    if align:  cell.alignment = align
    if border: cell.border = border


thin = Side(border_style="thin", color="3B5280")
BRD  = Border(left=thin, right=thin, top=thin, bottom=thin)

for branch, short in BRANCHES.items():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = branch[:31]

    # Title
    ws.merge_cells("A1:C1")
    ws["A1"] = f"{branch} - Shortlist Bulk Upload"
    sc(ws["A1"],
       PatternFill("solid", fgColor="1E3A5F"),
       Font(bold=True, color="FFFFFF", size=13),
       Alignment(horizontal="center", vertical="center"))
    ws.row_dimensions[1].height = 32

    # Instructions
    ws.merge_cells("A2:C2")
    ws["A2"] = "Fill: USN (e.g. 1MS21CS001)  |  Student Name  |  Reason. Upload via Admin -> Shortlist -> Bulk Upload"
    sc(ws["A2"],
       PatternFill("solid", fgColor="2D4A7A"),
       Font(italic=True, color="BDD7EE", size=10),
       Alignment(horizontal="left", vertical="center", wrap_text=True))
    ws.row_dimensions[2].height = 30

    # Valid reasons hint
    ws.merge_cells("A3:C3")
    ws["A3"] = "Valid Reasons: " + "  |  ".join(VALID_REASONS)
    sc(ws["A3"],
       PatternFill("solid", fgColor="1A3052"),
       Font(italic=True, color="94A3B8", size=9),
       Alignment(horizontal="left", vertical="center"))
    ws.row_dimensions[3].height = 18

    # Column headers
    for col, h in enumerate(["USN / Roll Number", "Student Name", "Reason"], 1):
        cell = ws.cell(row=4, column=col, value=h)
        sc(cell,
           PatternFill("solid", fgColor="2E75B6"),
           Font(bold=True, color="FFFFFF", size=10),
           Alignment(horizontal="center", vertical="center"),
           BRD)
    ws.row_dimensions[4].height = 22

    current_row = 5
    for sem in SEMESTERS:
        ws.merge_cells(f"A{current_row}:C{current_row}")
        ws[f"A{current_row}"] = f"  {sem}"
        sc(ws[f"A{current_row}"],
           PatternFill("solid", fgColor="0F2744"),
           Font(bold=True, color="60A5FA", size=10),
           Alignment(horizontal="left", vertical="center"))
        ws.row_dimensions[current_row].height = 20
        current_row += 1

        for r in range(5):
            fill_color = "1E293B" if r % 2 == 0 else "253047"
            fill = PatternFill("solid", fgColor=fill_color)
            for col in range(1, 4):
                cell = ws.cell(row=current_row, column=col, value="")
                sc(cell, fill,
                   Font(color="E2E8F0", size=10),
                   Alignment(horizontal="center", vertical="center"),
                   BRD)
            ws.row_dimensions[current_row].height = 18
            current_row += 1

    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 30
    ws.column_dimensions["C"].width = 35
    ws.freeze_panes = "A5"

    # Dropdown validation for Reason column
    joined = ",".join(VALID_REASONS)
    reason_formula = '"' + joined + '"'
    dv = DataValidation(
        type="list",
        formula1=reason_formula,
        allow_blank=True,
        showDropDown=False,
        showErrorMessage=True,
        errorTitle="Invalid Reason",
        error="Please choose a reason from the dropdown.",
    )
    dv.sqref = f"C5:C{current_row}"
    ws.add_data_validation(dv)

    fname = branch.replace(" ", "_") + "_Shortlist.xlsx"
    fpath = os.path.join(OUT_DIR, fname)
    wb.save(fpath)
    print(f"Saved: {fpath}")

print(f"\nDone! All files saved to: {OUT_DIR}")
