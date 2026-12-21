#!/usr/bin/env python3
"""The Phase IV evaluation report: scenarios, heuristics and the ANOVA together.

    training/.venv/bin/python tools/plot_experiment.py    # the figure
    python tools/build_report.py                          # the .docx
    soffice --headless --convert-to pdf <the .docx>

The scenarios are read from their own files and the evaluation from its own
script, so this document cannot say something different from either.
"""

from __future__ import annotations

import math
import re
import statistics as st
from pathlib import Path

import build_heuristics_pdf as h
from build_experiment_workbook import HAND, PICTURE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = ROOT / "deliverables" / "01-user-scenarios"
FIGURE = ROOT / "deliverables" / "02-experiment" / "route_times.png"
OUT = ROOT / "deliverables" / "AnatoMotion_Evaluation_Report.docx"
WIDTH = 6.75


def rich(p, text, size=9):
    """`**bold**`, `*italic*`, `code` and links, as runs."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    for piece in re.split(r"(\*\*.+?\*\*|`[^`]+`|(?<!\w)\*[^*]+?\*(?!\w))", text):
        if not piece:
            continue
        bold = piece.startswith("**")
        code = piece.startswith("`")
        italic = not bold and piece.startswith("*") and piece.endswith("*") and len(piece) > 2
        r = p.add_run(piece.replace("*", "") if bold or italic else piece.strip("`") if code else piece)
        r.font.name = "Consolas" if code else h.FONT
        r.font.size = Pt(size - 1 if code else size)
        r.bold, r.italic = bold, italic
        r.font.color.rgb = h.INK
    return p


def scenario(doc, path):
    """One scenario file: headings, steps, notes and its record table."""
    lines = path.read_text().splitlines()
    title = lines[0].lstrip("# ").replace("—", "–")
    h.heading(doc, title, size=14, space_before=0)
    i = 1
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.startswith("## "):
            h.heading(doc, line[3:], size=10.5, color=h.INK, space_before=5, level=3)
            i += 1
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip().replace("**", "") for c in lines[i].strip("|").split("|")]
                if not all(set(c) <= set("-: ") for c in cells) or not any(cells):
                    rows.append(cells)
                i += 1
            h.table(doc, rows, [2.6, 0.9, 3.25] if len(rows[0]) == 3 else [WIDTH / len(rows[0])] * len(rows[0]))
            h.para(doc, "", size=4, space_after=0)
        elif line.strip().startswith("```"):
            i += 1
            while not lines[i].strip().startswith("```"):
                p = h.para(doc, space_after=1, indent=0.45)
                rich(p, f"`{lines[i].strip()}`")
                i += 1
            i += 1
        elif line.startswith(">"):
            block = []
            while i < len(lines) and lines[i].startswith(">"):
                block.append(lines[i].lstrip("> "))
                i += 1
            rich(h.para(doc, indent=0.2, space_after=5), " ".join(block))
        else:
            # A paragraph, a bullet or a step, together with its wrapped lines.
            step = re.match(r"(\d+\.|-) +", line)
            block, i = [line.strip()], i + 1
            while (i < len(lines) and lines[i].strip() and not re.match(r"(\d+\. |- |\||>|#|\s*```)", lines[i])):
                block.append(lines[i].strip())
                i += 1
            text = " ".join(block)
            if text.startswith("**Who**"):
                # Four short facts, one under the other.
                for fact in re.split(r" (?=\*\*(?:Goal|Time|Needs)\*\*)", text):
                    rich(h.para(doc, space_after=1), fact)
                continue
            p = h.para(doc, indent=0.3 if step or line.startswith(" ") else 0, space_after=2)
            if step:
                p.paragraph_format.first_line_indent = Inches(-0.25)
                text = re.sub(r"^- ", "•  ", text)
            rich(p, text)


def anova(doc):
    n = len(HAND)
    diffs = [a - b for a, b in zip(HAND, PICTURE)]
    grand = st.mean(HAND + PICTURE)
    ss_total = sum((v - grand) ** 2 for v in HAND + PICTURE)
    ss_users = 2 * sum(((a + b) / 2 - grand) ** 2 for a, b in zip(HAND, PICTURE))
    ss_route = n * sum((m - grand) ** 2 for m in (st.mean(HAND), st.mean(PICTURE)))
    ss_error = ss_total - ss_users - ss_route
    ms_route, ms_users, ms_error = ss_route, ss_users / (n - 1), ss_error / (n - 1)
    f = ms_route / ms_error
    t = math.sqrt(f)
    # Two-tailed p for Student's t with 4 degrees of freedom, in closed form.
    assert n - 1 == 4
    x = t / math.sqrt(4 + t * t)
    p = 1 - x * (1 + 0.5 * (1 - x * x))
    eta = ss_route / (ss_route + ss_error)
    half = 2.776 * st.stdev(diffs) / math.sqrt(n)
    mean_d = st.mean(diffs)

    h.heading(doc, "C1.  The question", space_before=2)
    h.para(doc, "Can a student open a module faster by showing its organ card to the camera than by the "
                "open-close-open hand gesture? The gesture brings up the list of modules, and the student then points "
                "at one. The card opens its module directly.")
    h.heading(doc, "C2.  The design")
    h.para(doc, "Five users did both routes, once each. Every person is compared with themselves, so this is a "
                "one-way repeated-measures design with two levels. The measure is the time in seconds until the module "
                "was open.")
    h.heading(doc, "C3.  The measurements")
    rows = [["User", "Hand gesture (s)", "Organ card (s)", "Saved by the card (s)"]]
    rows += [[i + 1, a, b, a - b] for i, (a, b) in enumerate(zip(HAND, PICTURE))]
    rows += [["Mean", f"{st.mean(HAND):.1f}", f"{st.mean(PICTURE):.1f}", f"{mean_d:.1f}"],
             ["Std deviation", f"{st.stdev(HAND):.1f}", f"{st.stdev(PICTURE):.1f}", f"{st.stdev(diffs):.1f}"]]
    h.table(doc, rows, [1.5, 1.75, 1.75, 1.75], align_right=(0, 1, 2, 3))
    p_fig = h.para(doc, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=6, space_after=2)
    p_fig.add_run().add_picture(str(FIGURE), width=Inches(5.0))
    h.para(doc, "Each line is one user. All five were faster with the card.", size=9, italic=True,
           color=h.MUTED, align=WD_ALIGN_PARAGRAPH.CENTER)
    h.heading(doc, "C4.  The analysis")
    h.table(doc, [
        ["Source", "SS", "df", "MS", "F", "p"],
        ["Route", f"{ss_route:.1f}", 1, f"{ms_route:.2f}", f"{f:.2f}", f"{p:.3f}"],
        ["Users", f"{ss_users:.1f}", n - 1, f"{ms_users:.2f}", "", ""],
        ["Error", f"{ss_error:.1f}", n - 1, f"{ms_error:.2f}", "", ""],
        ["Total", f"{ss_total:.1f}", 2 * n - 1, "", "", ""],
    ], [1.75, 1.1, 0.8, 1.1, 1.0, 1.0], align_right=(1, 2, 3, 4, 5))
    h.para(doc, "", size=4, space_after=0)
    for line in (
        "SS total = Σ (x − x̄)²     SS route = n × Σ (route mean − x̄)²     SS users = k × Σ (user mean − x̄)²",
        f"SS error = SS total − SS route − SS users = {ss_total:.1f} − {ss_route:.1f} − {ss_users:.1f} = {ss_error:.1f}",
        f"MS = SS ÷ df,  so  F = MS route ÷ MS error = {ms_route:.2f} ÷ {ms_error:.2f} = {f:.2f}",
        "F critical (α = 0.05; 1, 4) = 7.71.  F is larger, so the difference is significant.",
    ):
        h.para(doc, line, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
    h.para(doc, "", size=4, space_after=0)
    h.para(doc, f"The effect of route is significant: F(1, {n - 1}) = {f:.2f}, p = {p:.3f}, partial η² = {eta:.2f}. "
                f"The card was {mean_d:.1f} seconds faster on average, a saving of {mean_d / st.mean(HAND):.0%}.",
           bold=True)
    h.para(doc, f"The 95 % confidence interval for the saving runs from {mean_d - half:.1f} to {mean_d + half:.1f} "
                "seconds. The card is faster, but five users cannot say precisely by how much. With two conditions "
                f"this is the same test as a paired t-test: t({n - 1}) = {t:.2f}, and t² = F.")
    h.para(doc, "Separating the users matters. They account for most of the variation in the table: some people are "
                "slow on both routes. The repeated-measures design removes that before the two routes are compared.")
    h.heading(doc, "C5.  What it means for the design")
    h.para(doc, "The gesture asks the student to remember a movement and then to point at a list. The card asks them "
                "to pick up the thing they want. The result supports keeping the card as the main way into a module and "
                "the gesture as the way that needs nothing in the hand.")
    h.heading(doc, "C6.  Limits")
    for text in (
        "Five users, one attempt each. An unlucky attempt counts as much as a typical one.",
        "Which route each person tried first was not recorded. If everyone began with the gesture, part of the "
        "saving could be practice. A repeat should alternate the order.",
        "The recorded sheet does not say when the timer was started. The comparison holds as long as it was the "
        "same for both routes.",
    ):
        h.para(doc, "•  " + text, indent=0.12, space_after=3)
    h.para(doc, "The workbook AnatoMotion_Experiment_ANOVA.xlsx holds the same analysis as live formulas.",
           size=9.5, color=h.MUTED, space_before=4)
    return f, p


def part(doc, text, intro):
    h.heading(doc, text, size=18, color=h.INK, space_before=0, level=1)
    h.para(doc, intro, color=h.MUTED, space_after=8)


def main():
    doc = h.new_document()
    files = sorted(SCENARIOS.glob("0*.md"))
    h.para(doc, "AnatoMotion", size=26, bold=True, space_after=0)
    h.para(doc, "Evaluation report: user scenarios, heuristic evaluation and experiment", size=14,
           color=h.ACCENT, space_after=4)
    h.para(doc, "CS484 Human–Computer Interaction, Phase IV, Fall 2026. MSA University.", color=h.MUTED, space_after=2)
    h.para(doc, "Eyad Magdy Kamal, Mohamed Salah, Fahd Ehab, Zeyad Saeed, Amr Khaled, Badr Mohamed",
           color=h.MUTED, space_after=12)
    summary = h.para(doc, space_after=10)  # filled in below, once the numbers exist
    h.table(doc, [["Part", "What is in it"],
                  ["A", f"{len(files)} user scenarios, each with a table to record what happened"],
                  ["B", "The heuristic evaluation against the eight VR/AR heuristics, with the VR-HWI score"],
                  ["C", "The experiment: gesture against card, analysed with a repeated-measures ANOVA"]],
            [0.6, 6.15], size=10)

    doc.add_page_break()
    part(doc, "Part A.  User scenarios",
         "Scripts to follow at the machine. Each names the person, the goal, every step, and what should happen.")
    for i, path in enumerate(files):
        if i:
            doc.add_page_break()
        scenario(doc, path)

    doc.add_page_break()
    part(doc, "Part B.  Heuristic evaluation", "The app scored against the eight VR/AR heuristics from Lecture 12.")
    index = h.write(doc, prefix="B")

    doc.add_page_break()
    part(doc, "Part C.  The experiment", "Two ways to open a module, compared on the same five people.")
    f, p = anova(doc)

    rich(summary, f"**In short.** Showing an organ card opens a module about a third faster than the hand gesture "
                  f"(F(1, 4) = {f:.2f}, p = {p:.3f}, five users). The app scores **{index:.1f} out of 100** on the "
                  "VR-HWI index. Its most serious remaining problem is tired arms, which comes with working in "
                  "mid-air.", size=11)
    doc.save(OUT)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
