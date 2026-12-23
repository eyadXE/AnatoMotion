#!/usr/bin/env python3
"""The short Phase IV report: scenarios, experiment and heuristics, in about five pages.

    python tools/build_brief.py
    soffice --headless --convert-to pdf deliverables/AnatoMotion_Phase4_Report.docx

The experiment figures are computed from the recorded times, and the VR
heuristic scores are read from `build_heuristics_pdf.py`, so this cannot drift
from the workbook or the full evaluation.
"""

from __future__ import annotations

import math
import statistics as st
from pathlib import Path

import build_heuristics_pdf as h
from build_experiment_workbook import HAND, PICTURE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables" / "AnatoMotion_Phase4_Report.docx"
FIGURE = ROOT / "deliverables" / "02-experiment" / "route_times.png"
W = 6.77  # usable width, inches

# --- the four scenarios: who, goal, then step -> what the system does ---------
SCENARIOS = [
    ("A. A student studies a module", "Nour, a medical student", "learn the heart before the quiz", [
        ("Looks at the camera on the welcome screen.", "Face identification signs her in; no keyboard or mouse anywhere."),
        ("Shows the heart card to the camera (or opens, closes, opens her hand).", "Our CNN recognises the card and opens that module in one step."),
        ("Points the pen at a structure and holds still.", "Its name appears; holding still selects it and opens its notes."),
        ("Makes a fist and moves it; pinches and pulls.", "The 3D heart rotates and zooms."),
        ("Presses AR.", "The heart stands beside her in the live camera picture; a fist turns it."),
        ("Frowns at a hard part, then studies calmly for 30 s.", "Confused: a hint appears. Focused: a short encouraging message."),
        ("Draws a circle in the air; sweeps her open hand left.", "$1 recognises the circle (view resets) and the sweep (back)."),
    ]),
    ("B. A student sits the quiz", "Nour", "answer the heart quiz honestly", [
        ("Points at Take the quiz.", "A screen says what is watched; it offers gaze calibration if needed."),
        ("Follows nine dots with her eyes (13 s, once per person).", "Her gaze mapping is fitted and saved with her account."),
        ("Answers by pointing and holding still.", "Structure names and notes are hidden, so she answers from memory."),
        ("Looks away from the screen for 3 s.", "The app says out loud: \u201cPlease look back at your quiz.\u201d"),
        ("Looks away a second time.", "The quiz closes, hands itself in, and tells her why."),
        ("Reads her result.", "Score, time per question and her own gaze heatmap."),
    ]),
    ("C. A teacher assigns work and evaluates it", "Dr Hani", "give a module, then read the results", [
        ("Signs in by face as a teacher.", "The teaching screen opens, not a student's."),
        ("Modules & students \u2192 Heart \u2192 holds still on a student's card.", "The student is added; doing it again removes them."),
        ("Holds still on the Quiz box.", "The quiz opens for that student."),
        ("Opens Results the next day.", "Score, time, the questions the student looked confused on, % of the quiz spent looking at it, look-aways, and the gaze heatmap."),
        ("Sees \u201c\u26a0 Closed early\u201d on one paper.", "A short score is explained by the attention record, framed as a reason to ask, not proof."),
    ]),
    ("D. A teacher teaches a lecture", "Dr Hani, projector on", "show the heart to the room", [
        ("Start teaching \u2192 Heart.", "Lecture mode: large labels, no notes panel, nothing saved to his own progress."),
        ("Rotates and zooms with fist and pinch.", "The whole room follows on the projector."),
        ("Presses AR, then Card, and holds up the brain card.", "The brain appears on the card he is holding and turns with it."),
        ("Sweeps his open hand left, then right.", "Back to the module list, then forward again."),
        ("Gives a thumbs-up.", "The menu opens to end the lecture."),
    ]),
]

# --- Lecture 11: Nielsen's ten, as a consolidated matrix -----------------------
# (heuristic, finding, severity 0-4, recommendation)
NIELSEN = [
    ("Visibility of system status", "Dwell ring, PEN/HAND chips and a banner for every adaptation. The organ card gives no \u201cnearly\u201d progress.", 1, "Show a short progress ring while a card is being recognised."),
    ("Match with the real world", "Turning the card turns the organ; a fist rotates. But open-close-open to list modules is an arbitrary code.", 2, "Promote the card route, which is also 34% faster."),
    ("User control and freedom", "Back button, back/forward sweeps, dialogs to confirm. The quiz closes itself on the second look-away with no appeal.", 2, "Let the teacher reopen a closed quiz."),
    ("Consistency and standards", "One way to select everywhere (point and hold, or pinch). The legend is generated from each screen's bindings.", 1, "\u2014"),
    ("Error prevention", "Pen must move before reselecting; 0.7 s thumbs-up; gaze never selects. A quick open-hand reach can still fire a sweep.", 1, "Keep sweeps open-hand only; the opposite sweep undoes."),
    ("Recognition rather than recall", "Every screen lists its gestures at the bottom. Air strokes must still be remembered.", 1, "Show stroke shapes in the legend when \u270e is on."),
    ("Flexibility and efficiency", "Card shortcut, buttons duplicating gestures, adjustable dwell time.", 0, "\u2014"),
    ("Aesthetic and minimalist design", "At most four main actions per screen; the quiz hides labels. The legend is permanent text.", 1, "Fade the legend for experienced users."),
    ("Recognise and recover from errors", "Failed gaze calibration and failed face sign-in say what to change; near-miss strokes say what to fix.", 1, "\u2014"),
    ("Help and documentation", "Six-lesson tutorial and a ? stroke for help; no searchable help.", 1, "Add the gesture guide to the menu."),
]


def anova():
    n = len(HAND)
    grand = st.mean(HAND + PICTURE)
    ss_t = sum((v - grand) ** 2 for v in HAND + PICTURE)
    ss_u = 2 * sum(((a + b) / 2 - grand) ** 2 for a, b in zip(HAND, PICTURE))
    ss_r = n * sum((m - grand) ** 2 for m in (st.mean(HAND), st.mean(PICTURE)))
    ss_e = ss_t - ss_u - ss_r
    f = ss_r / (ss_e / (n - 1))
    t = math.sqrt(f)
    x = t / math.sqrt(4 + t * t)  # Student's t, 4 df, two-tailed, closed form
    p = 1 - x * (1 + 0.5 * (1 - x * x))
    return dict(n=n, ss_t=ss_t, ss_u=ss_u, ss_r=ss_r, ss_e=ss_e, ms_r=ss_r, ms_u=ss_u / (n - 1),
                ms_e=ss_e / (n - 1), f=f, p=p, eta=ss_r / (ss_r + ss_e))


def vr_scores():
    rows, total = [], 0.0
    for x in h.HEURISTICS:
        sev = [f[1] for f in x["findings"]]
        score = (4 - h.mean(sev)) / 4 * 100
        total += x["weight"] * score
        rows.append((x["name"], x["weight"], len(sev), h.mean(sev), max(sev), score))
    return rows, total


def bullet(doc, text, size=9.5):
    p = h.para(doc, "\u2022  " + text, size=size, space_after=2, indent=0.15)
    p.paragraph_format.first_line_indent = Inches(-0.13)


def main():
    a = anova()
    vr, hwi = vr_scores()
    n_mean = h.mean([s for _, _, s, _ in NIELSEN])
    saving = st.mean(HAND) - st.mean(PICTURE)

    doc = h.new_document()
    for sec in doc.sections:
        sec.top_margin = sec.bottom_margin = Inches(0.55)
        sec.left_margin = sec.right_margin = Inches(0.75)

    h.para(doc, "AnatoMotion \u2014 Phase IV Report", size=19, bold=True, space_after=0)
    h.para(doc, "User scenarios, experiment with ANOVA, and heuristic evaluation", size=11.5, color=h.ACCENT, space_after=2)
    h.para(doc, "CS484 Human\u2013Computer Interaction, Fall 2026, MSA University  \u00b7  Eyad Magdy Kamal, Mohamed Salah, "
                "Fahd Ehab, Zeyad Saeed, Amr Khaled, Badr Mohamed  \u00b7  github.com/eyadXE/Anotamtion_eLearning",
           size=8.5, color=h.MUTED, space_after=6)

    h.heading(doc, "Abstract", space_before=0)
    h.para(doc, "AnatoMotion is an anatomy tutor used without a keyboard or mouse. A webcam tracks a pen as the pointer, the free "
                "hand makes gestures, the face signs the user in, and an organ card opens its lesson or holds the organ in AR. "
                "While a student studies, the app reads facial expressions and adapts; during a quiz it tracks gaze, warns out "
                "loud when attention leaves, and sends the teacher a heatmap. We describe four user scenarios, then an experiment "
                f"with five users: opening a module by showing its card was {saving / st.mean(HAND):.0%} faster than by a hand "
                f"gesture (repeated-measures ANOVA, F(1, 4) = {a['f']:.2f}, p = {a['p']:.3f}). A heuristic evaluation against "
                f"Nielsen's ten heuristics (Lecture 11) gives a mean severity of {n_mean:.1f} out of 4, and against the eight VR "
                f"heuristics (Lecture 12) a VR-HWI of {hwi:.1f} out of 100. The main remaining problems are arm fatigue and gestures "
                "that have to be learned.")

    # ---- 1. scenarios -----------------------------------------------------------
    h.heading(doc, "1.  User scenarios")
    for title, who, goal, steps in SCENARIOS:
        h.para(doc, title, size=10.5, bold=True, color=h.INK, space_before=5, space_after=1).paragraph_format.keep_with_next = True
        h.para(doc, f"{who}  \u00b7  Goal: {goal}", size=8.5, italic=True, color=h.MUTED, space_after=2).paragraph_format.keep_with_next = True
        h.table(doc, [["#", "The user", "The system"]] + [[i + 1, u, s] for i, (u, s) in enumerate(steps)],
                [0.3, 2.85, 3.62], size=8.5, align_right=(0,))

    # ---- 2. experiment ----------------------------------------------------------
    h.heading(doc, "2.  Experiment: card versus hand gesture")
    h.para(doc, "Question: is a module opened faster by showing its organ card than by the open-close-open hand gesture "
                "(which lists the modules, then the user points at one)? Design: within-subjects, five users, each timed once on "
                "both routes. Measure: seconds until the module was open.")
    rows = [["User", "1", "2", "3", "4", "5", "Mean", "SD"],
            ["Hand gesture (s)", *HAND, f"{st.mean(HAND):.1f}", f"{st.stdev(HAND):.1f}"],
            ["Organ card (s)", *PICTURE, f"{st.mean(PICTURE):.1f}", f"{st.stdev(PICTURE):.1f}"],
            ["Saved (s)", *[x - y for x, y in zip(HAND, PICTURE)], f"{saving:.1f}", ""]]
    h.table(doc, rows, [1.45] + [0.6] * 5 + [0.83, 0.83], size=9, align_right=tuple(range(1, 8)))
    fig = h.para(doc, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=4, space_after=0)
    fig.add_run().add_picture(str(FIGURE), width=Inches(3.1))
    h.para(doc, "Each line is one user: all five were faster with the card.", size=8.5, italic=True, color=h.MUTED,
           align=WD_ALIGN_PARAGRAPH.CENTER)
    h.para(doc, "One-way repeated-measures ANOVA", bold=True, space_before=4, space_after=2)
    h.table(doc, [["Source", "SS", "df", "MS", "F", "p", "F crit (\u03b1 = .05)"],
                  ["Route", f"{a['ss_r']:.1f}", 1, f"{a['ms_r']:.2f}", f"{a['f']:.2f}", f"{a['p']:.3f}", "7.71"],
                  ["Users", f"{a['ss_u']:.1f}", 4, f"{a['ms_u']:.2f}", "", "", ""],
                  ["Error", f"{a['ss_e']:.1f}", 4, f"{a['ms_e']:.2f}", "", "", ""],
                  ["Total", f"{a['ss_t']:.1f}", 9, "", "", "", ""]],
            [1.3, 0.95, 0.55, 0.95, 0.8, 0.8, 1.42], size=9, align_right=(1, 2, 3, 4, 5, 6))
    h.para(doc, f"F = MS route \u00f7 MS error = {a['ms_r']:.2f} \u00f7 {a['ms_e']:.2f} = {a['f']:.2f}  >  F crit 7.71   "
                f"\u2192  significant (p = {a['p']:.3f}, partial \u03b7\u00b2 = {a['eta']:.2f})",
           bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=4)
    h.para(doc, "Insights", bold=True, space_before=2, space_after=1)
    bullet(doc, f"The card saved {saving:.1f} s on average ({saving / st.mean(HAND):.0%}). Picking up the object you want "
                "beats remembering a movement and then choosing from a list.")
    bullet(doc, "The users row is the largest: some people are slower at everything. Comparing each person with themselves "
                "removes that, which is why the effect is clear with only five users.")
    bullet(doc, "Limits: one attempt per route, and the order of the two routes was not recorded, so practice may account "
                "for part of the gap. A repeat should alternate the order.")

    # ---- 3. heuristics ----------------------------------------------------------
    h.heading(doc, "3.  Heuristic evaluation")
    h.para(doc, "3.1  Nielsen's ten usability heuristics  (Lecture 11)", size=11, bold=True, color=h.INK,
           space_after=1).paragraph_format.keep_with_next = True
    h.para(doc, "Method from the lecture: each heuristic checked against the app, problems rated on the 0\u20134 severity scale "
                "(0 none, 1 cosmetic, 2 minor, 3 major, 4 catastrophe), then collected in one consolidated table. This is "
                "one draft pass by the team; the lecture asks for 3\u20135 evaluators, averaged.",
           size=9, color=h.MUTED).paragraph_format.keep_with_next = True
    h.table(doc, [["ID", "Heuristic", "Finding", "Sev.", "Recommendation"]] +
            [[f"HE-{i + 1:02d}", name, finding, sev, rec] for i, (name, finding, sev, rec) in enumerate(NIELSEN)],
            [0.5, 1.35, 2.95, 0.4, 1.57], size=8, align_right=(3,))
    counts = {s: sum(1 for *_, x, _ in NIELSEN if x == s) for s in range(5)}
    h.para(doc, f"Result: mean severity {n_mean:.1f} / 4.  {counts[0]} heuristic with no problem, {counts[1]} cosmetic, "
                f"{counts[2]} minor, no major or catastrophic problems.", bold=True, space_before=4)
    bullet(doc, "Insight: the app is strongest at visibility and flexibility: it always says what it sees, and every gesture "
                "has a button. Its two minor problems are a learned gesture code (HE-02) and a quiz that cannot be reopened (HE-03).")

    h.para(doc, "3.2  VR / AR heuristics  (Lecture 12)", size=11, bold=True, color=h.INK, space_before=8, space_after=1)
    h.para(doc, "Method from the lecture: eight domains, findings rated 0\u20134, each domain scored "
                "s = (4 \u2212 mean severity) \u00f7 4 \u00d7 100, then weighted for this context (no headset, so comfort "
                "weighs less; gestures are the whole input, so interaction weighs more): VR-HWI = \u03a3 w\u1d62\u00b7s\u1d62.",
           size=9, color=h.MUTED)
    h.table(doc, [["Domain", "Weight", "Findings", "Mean sev.", "Worst", "Score"]] +
            [[name, f"{w:.2f}", n, f"{m:.2f}", worst, f"{s:.1f}"] for name, w, n, m, worst, s in vr] +
            [["VR-HWI", "1.00", sum(r[2] for r in vr), "", "", f"{hwi:.1f}"]],
            [2.9, 0.75, 0.8, 0.85, 0.65, 0.82], size=8.5, align_right=(1, 2, 3, 4, 5))
    worst = sorted(((f[1], x["name"], f[0]) for x in h.HEURISTICS for f in x["findings"] if f[1] >= 2), reverse=True)[:3]
    h.para(doc, f"Result: VR-HWI = {hwi:.1f} / 100. Strongest: system transparency; weakest: perceptual consistency.",
           bold=True, space_before=4)
    for sev, name, text in worst:
        bullet(doc, f"Severity {sev}, {name.lower()}: {text.split('. ')[0].rstrip('.')}.", size=9)
    h.para(doc, "Insights", bold=True, space_before=3, space_after=1)
    bullet(doc, "Mid-air interaction tires the arm, and no design removes that: keep sessions short and let the card and the "
                "buttons carry as much as possible. Where the app uses a real object it scores best, which matches the "
                "experiment.")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
