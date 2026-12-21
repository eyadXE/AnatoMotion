#!/usr/bin/env python3
"""The experiment workbook: five users, two routes, and the ANOVA on them.

The numbers are the ones recorded in Phase_2/WhatsApp Image 2026-12-21.jpeg -
five users timed opening a module two ways. Nothing here is invented; the
yellow cells hold exactly what was measured and everything else is a live
formula, so correcting a timing re-runs the whole analysis.

    python tools/build_experiment_workbook.py
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables" / "02-experiment" / "AnatoMotion_Experiment_ANOVA.xlsx"

# --- the measurements ------------------------------------------------------
# Seconds, until the module was open. The recorded sheet does not say when the
# timer was started, so neither does the workbook.
#   Hand    = open-close-open the palm, the module list appears, point at one.
#   Picture = hold the organ card up; the app opens that module directly.
USERS = [1, 2, 3, 4, 5]
HAND = [44, 78, 35, 105, 90]
PICTURE = [28, 45, 20, 60, 80]

N = len(USERS)
K = 2  # two routes

INK = "FF1F2933"
MUTED = "FF6B7280"
HEAD = "FFD9E2EC"
ENTRY = "FFFFF4CC"
CALC = "FFF1F3F6"
GOOD = "FFE4F5EC"
WARN = "FFFDEBE4"

H1 = Font(name="Calibri", size=16, bold=True, color=INK)
H2 = Font(name="Calibri", size=11, bold=True, color=INK)
BODY = Font(name="Calibri", size=11, color=INK)
BOLD = Font(name="Calibri", size=11, bold=True, color=INK)
SMALL = Font(name="Calibri", size=9, color=MUTED)
BIG = Font(name="Calibri", size=20, bold=True, color=INK)

thin = Side(style="thin", color="FFC7CDD6")
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
CENTRE = Alignment(horizontal="center", vertical="center")
WRAP = Alignment(horizontal="left", vertical="top", wrap_text=True)


def put(ws, row, col, value=None, *, font=BODY, fill=None, border=True, align=None, fmt=None):
    c = ws.cell(row=row, column=col, value=value)
    c.font = font
    if fill:
        c.fill = PatternFill("solid", fgColor=fill)
    if border:
        c.border = BOX
    if align:
        c.alignment = align
    if fmt:
        c.number_format = fmt
    return c


wb = Workbook()

# =========================================================================
# Data
# =========================================================================
ws = wb.active
ws.title = "Data"
ws.sheet_view.showGridLines = False
for col, w in zip("ABCDEFG", (15, 14, 14, 14, 13, 4, 52)):
    ws.column_dimensions[col].width = w

put(ws, 1, 1, "Experiment: two ways to open a module", font=H1, border=False)
put(ws, 2, 1, "Five users, each timed on both routes, in seconds, until the module was open.",
    font=SMALL, border=False)

for j, h in enumerate(["User", "Hand (s)", "Picture (s)", "Difference", "User mean"], start=1):
    put(ws, 4, j, h, font=H2, fill=HEAD, align=CENTRE)

for i, u in enumerate(USERS):
    r = 5 + i
    put(ws, r, 1, u, font=BOLD, align=CENTRE)
    put(ws, r, 2, HAND[i], fill=ENTRY, align=CENTRE)
    put(ws, r, 3, PICTURE[i], fill=ENTRY, align=CENTRE)
    put(ws, r, 4, f"=B{r}-C{r}", fill=CALC, align=CENTRE)
    # The per-user mean is what the ANOVA removes as "between users": the
    # within-subjects design exists precisely so that a slow person being slow
    # on both routes does not count against either route.
    put(ws, r, 5, f"=AVERAGE(B{r}:C{r})", fill=CALC, align=CENTRE, fmt="0.00")

FIRST, LAST = 5, 4 + N
stats = [
    ("Mean", "AVERAGE"),
    ("Std deviation", "STDEV"),
    ("Minimum", "MIN"),
    ("Maximum", "MAX"),
]
for i, (label, fn) in enumerate(stats):
    r = LAST + 2 + i
    put(ws, r, 1, label, font=BOLD if i == 0 else BODY, border=False)
    for col in (2, 3, 4, 5):
        L = get_column_letter(col)
        put(ws, r, col, f"={fn}({L}{FIRST}:{L}{LAST})",
            font=BOLD if i == 0 else BODY, fill=CALC, align=CENTRE, fmt="0.00")

note = LAST + 2 + len(stats) + 1
put(ws, note, 1,
    "Hand  =  open, close and open the palm; the module list appears; point at a module.  "
    "Picture  =  hold the organ card up to the camera; the app opens that module directly.",
    font=SMALL, border=False, align=WRAP)
ws.merge_cells(start_row=note, start_column=1, end_row=note, end_column=7)
ws.row_dimensions[note].height = 30

chart = BarChart()
chart.type = "col"
chart.title = "Time to open a module, by user"
chart.y_axis.title = "Seconds"
chart.x_axis.title = "User"
chart.height, chart.width = 7.5, 13
data = Reference(ws, min_col=2, max_col=3, min_row=4, max_row=LAST)
cats = Reference(ws, min_col=1, min_row=FIRST, max_row=LAST)
chart.add_data(data, titles_from_data=True)
chart.set_categories(cats)
ws.add_chart(chart, "G4")

# =========================================================================
# ANOVA
# =========================================================================
ws = wb.create_sheet("ANOVA")
ws.sheet_view.showGridLines = False
for col, w in zip("ABCDEFG", (26, 18, 10, 13, 15, 12, 46)):
    ws.column_dimensions[col].width = w

put(ws, 1, 1, "One-way repeated-measures ANOVA", font=H1, border=False)
put(ws, 2, 1,
    "The same five users did both routes, so this is a within-subjects design. With two conditions it is "
    "equivalent to a paired t-test, and F = t² — both are reported so either can be quoted.",
    font=SMALL, border=False, align=WRAP)
ws.merge_cells("A2:G2")
ws.row_dimensions[2].height = 28

put(ws, 4, 1, "Working", font=H2, fill=HEAD)
for col in range(2, 8):
    put(ws, 4, col, fill=HEAD)

rows = [
    ("Participants (n)", f"={N}"),
    ("Conditions (k)", f"={K}"),
    ("Grand mean", f"=AVERAGE(Data!B{FIRST}:C{LAST})"),
    ("SS total", f"=SUMPRODUCT((Data!B{FIRST}:C{LAST}-$B$7)^2)"),
    ("SS between users", f"={K}*SUMPRODUCT((Data!$E${FIRST}:$E${LAST}-$B$7)^2)"),
    ("SS between routes", f"={N}*((Data!B{LAST + 2}-$B$7)^2+(Data!C{LAST + 2}-$B$7)^2)"),
    ("SS error", "=B8-B9-B10"),
]
for i, (label, formula) in enumerate(rows):
    r = 5 + i
    put(ws, r, 1, label, font=BOLD)
    put(ws, r, 2, formula, fill=CALC, align=CENTRE, fmt="0.000")

put(ws, 13, 1, "ANOVA table", font=H2, border=False)
for j, h in enumerate(["Source", "SS", "df", "MS", "F", "p"], start=1):
    put(ws, 14, j, h, font=H2, fill=HEAD, align=CENTRE)

df_cond, df_err, df_subj = K - 1, (K - 1) * (N - 1), N - 1
put(ws, 15, 1, "Route (within)", font=BOLD)
put(ws, 15, 2, "=B10", fill=CALC, align=CENTRE, fmt="0.000")
put(ws, 15, 3, df_cond, fill=CALC, align=CENTRE)
put(ws, 15, 4, f"=B15/{df_cond}", fill=CALC, align=CENTRE, fmt="0.000")
put(ws, 15, 5, "=D15/D17", fill=CALC, align=CENTRE, fmt="0.000")
put(ws, 15, 6, f"=FDIST(E15,{df_cond},{df_err})", fill=CALC, align=CENTRE, fmt="0.0000")

put(ws, 16, 1, "Users (between)", font=BODY)
put(ws, 16, 2, "=B9", fill=CALC, align=CENTRE, fmt="0.000")
put(ws, 16, 3, df_subj, fill=CALC, align=CENTRE)
put(ws, 16, 4, f"=B16/{df_subj}", fill=CALC, align=CENTRE, fmt="0.000")
for col in (5, 6):
    put(ws, 16, col, "—", fill=CALC, align=CENTRE)

put(ws, 17, 1, "Error", font=BODY)
put(ws, 17, 2, "=B11", fill=CALC, align=CENTRE, fmt="0.000")
put(ws, 17, 3, df_err, fill=CALC, align=CENTRE)
put(ws, 17, 4, f"=B17/{df_err}", fill=CALC, align=CENTRE, fmt="0.000")
for col in (5, 6):
    put(ws, 17, col, "—", fill=CALC, align=CENTRE)

put(ws, 18, 1, "Total", font=BOLD)
put(ws, 18, 2, "=B8", fill=CALC, align=CENTRE, fmt="0.000")
put(ws, 18, 3, K * N - 1, fill=CALC, align=CENTRE)
for col in (4, 5, 6):
    put(ws, 18, col, "—", fill=CALC, align=CENTRE)

put(ws, 20, 1, "Partial eta squared", font=BOLD)
put(ws, 20, 2, "=B10/(B10+B11)", fill=CALC, align=CENTRE, fmt="0.000")
put(ws, 20, 7, "Effect size. 0.01 small · 0.06 medium · 0.14 large.", font=SMALL, border=False)

put(ws, 21, 1, "Significant at .05?", font=BOLD)
put(ws, 21, 2, '=IF(F15<0.05,"YES","no")', fill=GOOD, align=CENTRE, font=BOLD)

put(ws, 23, 1, "Paired t-test (the same test, stated the other way)", font=H2, border=False)
for j, h in enumerate(["Mean difference", "SD of differences", "t", "df", "p (two-tailed)", "Cohen's dz"], start=1):
    put(ws, 24, j, h, font=H2, fill=HEAD, align=CENTRE)
put(ws, 25, 1, f"=AVERAGE(Data!D{FIRST}:D{LAST})", fill=CALC, align=CENTRE, fmt="0.00")
put(ws, 25, 2, f"=STDEV(Data!D{FIRST}:D{LAST})", fill=CALC, align=CENTRE, fmt="0.00")
put(ws, 25, 3, f"=A25/(B25/SQRT({N}))", fill=CALC, align=CENTRE, fmt="0.000")
put(ws, 25, 4, df_subj, fill=CALC, align=CENTRE)
put(ws, 25, 5, f"=TDIST(ABS(C25),{df_subj},2)", fill=CALC, align=CENTRE, fmt="0.0000")
put(ws, 25, 6, "=A25/B25", fill=CALC, align=CENTRE, fmt="0.000")
put(ws, 26, 1, "F = t² — the two tests agree by construction when there are only two conditions.",
    font=SMALL, border=False)
ws.merge_cells("A26:G26")

put(ws, 28, 1, "Sentence for the report", font=H2, border=False)
ws.merge_cells("A29:G30")
put(ws, 29, 1,
    '="A one-way repeated-measures ANOVA on the time to open a module found "'
    '&IF(F15<0.05,"a significant","no significant")&" effect of route, F('
    f'{df_cond},{df_err}'
    ') = "&TEXT(E15,"0.00")&", p = "&TEXT(F15,"0.000")&", partial eta squared = "&TEXT(B20,"0.00")&'
    '". The card route (M = "&TEXT(Data!C' + str(LAST + 2) + ',"0.0")&" s, SD = "&TEXT(Data!C'
    + str(LAST + 3) + ',"0.0")&") was faster than the hand gesture (M = "&TEXT(Data!B' + str(LAST + 2)
    + ',"0.0")&" s, SD = "&TEXT(Data!B' + str(LAST + 3) + ',"0.0")&"), a mean saving of "'
    '&TEXT(A25,"0.0")&" s or "&TEXT(A25/Data!B' + str(LAST + 2) + ',"0%")&". n = ' + str(N) + '."',
    font=BODY, align=WRAP, fill=GOOD)
ws.row_dimensions[29].height = 36

put(ws, 32, 1,
    "Read with care: five users is a small sample. The effect here is large enough to clear that bar, but a "
    "study this size cannot estimate the size of the difference precisely, and it cannot say the two routes "
    "are equal for every kind of user.",
    font=SMALL, border=False, align=WRAP)
ws.merge_cells("A32:G33")

# =========================================================================
# Method
# =========================================================================
ws = wb.create_sheet("Method")
ws.sheet_view.showGridLines = False
ws.column_dimensions["A"].width = 3
ws.column_dimensions["B"].width = 100

lines = [
    ("h1", "How this was measured"),
    ("gap", ""),
    ("h2", "The task"),
    ("p", "A student gets to one of their modules. Timing stops when the module is on screen. The sheet the "
          "times were recorded on does not say when the timer was started: write it here before submitting."),
    ("gap", ""),
    ("h2", "The two routes"),
    ("p", "Hand — open, close and open the gesture hand. The module list appears. Point at a module and dwell."),
    ("p", "Picture — hold the organ card up to the camera. The app recognises which card it is and opens that "
          "module directly, skipping the list."),
    ("gap", ""),
    ("h2", "Design"),
    ("p", "Within-subjects: all five users did both routes, so each person is their own control. This removes "
          "differences in general speed between people, which is why the ANOVA below separates SS between users "
          "from the error term."),
    ("gap", ""),
    ("h2", "What the numbers are"),
    ("p", "Seconds, one timing per user per route. They are in the yellow cells on the Data sheet and nowhere "
          "else; every other number in this workbook is a formula over them."),
    ("gap", ""),
    ("h2", "Limitations, stated plainly"),
    ("p", "• Five users. Enough for this effect, not enough to describe the population."),
    ("p", "• One trial per route per user, so an unlucky attempt counts as much as a typical one."),
    ("p", "• Order was not recorded. If everyone tried the hand route first, some of the gap could be practice "
          "rather than the interface. This is the most important thing to fix in a repeat."),
]
r = 2
for kind, text in lines:
    c = ws.cell(row=r, column=2, value=text)
    if kind == "h1":
        c.font = H1
        ws.row_dimensions[r].height = 24
    elif kind == "h2":
        c.font = Font(name="Calibri", size=12, bold=True, color="FF2563EB")
        ws.row_dimensions[r].height = 20
    else:
        c.font = BODY
        c.alignment = WRAP
        if len(text) > 95:
            ws.row_dimensions[r].height = 30
    r += 1

OUT.parent.mkdir(parents=True, exist_ok=True)
for sheet in wb.worksheets:  # one landscape page each, if anybody prints it
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = 1, 0
    sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)


def save() -> None:
    """Write the workbook with its results stored next to the formulas.

    openpyxl writes formulas and no values, so a previewer - or Excel before
    "Enable Editing" is pressed - would show empty cells. LibreOffice opens it,
    calculates, and saves both.
    """
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / OUT.name
        wb.save(raw)
        done = Path(tmp) / "out"
        subprocess.run(
            ["soffice", "--headless", "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", str(done), str(raw)],
            check=True, capture_output=True,
        )
        shutil.copy(done / OUT.name, OUT)


if __name__ == "__main__":
    save()
    print(f"wrote {OUT}")
