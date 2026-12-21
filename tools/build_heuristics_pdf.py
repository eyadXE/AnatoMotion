#!/usr/bin/env python3
"""The heuristic evaluation, as a PDF.

Evaluates AnatoMotion against the eight VR/AR heuristics taught in
Phase_2/Lec12-vr-heuristics.pdf, with the 0-4 severity scale and the VR-HWI
weighted index from the same deck.

    python tools/build_heuristics_pdf.py
    soffice --headless --convert-to pdf <the .docx>
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables" / "03-heuristic-evaluation" / "AnatoMotion_Heuristic_Evaluation.docx"

FONT = "Arial"  # has a same-width stand-in on Linux, so the PDF matches Word
INK = RGBColor(0x1F, 0x29, 0x33)
MUTED = RGBColor(0x6B, 0x72, 0x80)
ACCENT = RGBColor(0xB0, 0x4A, 0x3A)

# ---------------------------------------------------------------------------
# The evaluation.
#
# weight  = context-sensitive importance (w_i in the VR-HWI formula). They sum
#           to 1.00 and are justified in the report: this is AR on a monitor,
#           not a head-mounted display, so the cybersickness-driven weighting
#           of the lecture's VR case does not transfer unchanged.
# findings = (what was found, severity 0-4, the evidence for it)
# ---------------------------------------------------------------------------
HEURISTICS = [
    {
        "n": 1,
        "name": "Perceptual consistency",
        "ask": "Does the world behave coherently?",
        "weight": 0.14,
        "notes": "Image stability, coherent lighting, logical object motion, natural scale.",
        "findings": [
            ("The organ is drawn at its real size on the card, from the card's known "
             "height and a solved 6-DoF pose, so a heart is 12 cm.", 0,
             "cards/quad.py solves with SOLVEPNP_IPPE; card_height_m is configured."),
            ("The AR view opens with the organ standing still over the camera picture. It is "
             "steady, but it is not attached to anything: move the camera and the organ stays "
             "where it was on the screen.", 2,
             "Chosen because a hand-held card shook it. Following the card is one button away."),
            ("Following the card, which way round the organ sits depends on the webcam, and the "
             "app cannot know which. It ships a Flip button instead of a guess.", 1,
             "Only when following the card, which is no longer how the view opens."),
            ("The per-frame pose jitters by a pixel or two at the corners, which is a "
             "visible wobble on a model held at arm's length.", 1,
             "Smoothed with a jump cut and coasting, so what remains is small."),
            ("No spatial audio. The lecture's framework expects sound to reinforce where "
             "events are; this app is silent apart from spoken alerts.", 1,
             "Low impact on a monitor, where the sound stage and the screen coincide anyway."),
        ],
    },
    {
        "n": 2,
        "name": "Spatial orientation and navigation",
        "ask": "Can users build a mental map?",
        "weight": 0.10,
        "notes": "Landmarks, stable transitions, no sudden perspective shifts.",
        "findings": [
            ("Breadcrumbs name the path on every screen, and the route stack never "
             "takes you somewhere you did not choose.", 0, "ui/Screen.tsx, core/store.ts."),
            ("The AR view keeps the camera at the origin and moves only the organ, so "
             "the user's own viewpoint never jumps.", 0,
             "OrganScene sets camera.position to 0 in AR."),
            ("There is no spatial audio or landmark structure in the AR scene, because "
             "there is no scene - one object sits on one card.", 0,
             "Not applicable rather than missing: the heuristic assumes a world to navigate."),
            ("Back is a button in the corner, not a gesture. The swipe that used to do "
             "it was removed as unreliable, which is correct, but it leaves navigation "
             "dependent on finding one fixed target.", 1,
             "The button is large, always in the same place, and in the legend."),
        ],
    },
    {
        "n": 3,
        "name": "Interaction naturalness",
        "ask": "Do objects suggest what can be done?",
        "weight": 0.16,
        "notes": "Gestures, object physics and affordances should support action.",
        "findings": [
            ("Rotating by closing a fist and moving it is the physical-world mapping: "
             "the organ turns the way your hand turns.", 0, "G3, interpretation/gestures/grab.py."),
            ("Turning the card turns the organ. This is the strongest affordance in the "
             "app - the thing you hold is the thing you manipulate.", 0,
             "The card pose drives the model directly."),
            ("Showing a card to open its module is a real-world action with no screen "
             "equivalent, and it was 34% faster than the gesture route in our own timing study.", 0,
             "F(1,4) = 13.13, p = 0.022; see the experiment workbook."),
            ("Open-close-open to reveal the module list is arbitrary - a learned code, "
             "not an affordance. Nothing about the hand shape suggests 'show my modules'.", 2,
             "Chosen because every natural pose was already taken; the legend names it "
             "on screen at all times, which is mitigation, not a fix."),
            ("Selection by holding still is slower than a click and has no physical "
             "analogue, but air interfaces have no click to offer.", 1,
             "Dwell time is adjustable in Settings (0.6 / 0.8 / 1.2 s)."),
        ],
    },
    {
        "n": 4,
        "name": "Embodiment and agency",
        "ask": "Does the user feel in control?",
        "weight": 0.14,
        "notes": "Movement mapping and environmental response; latency erodes confidence.",
        "findings": [
            ("End-to-end latency is about 15 ms at 30.8 fps with hands, pen, gaze and "
             "card recognition all running, so the cursor tracks the hand.", 0,
             "Measured on the development machine."),
            ("Every timed gesture shows its progress as it forms - the dwell ring, the "
             "hold ring - so the user can pull out before it fires.", 0,
             "DwellCursor and HoldProgress."),
            ("The menu used to open by itself: a quick fist during a pump reads as most "
             "of a thumbs-up. Fixed by requiring a longer thumb and a 0.7 s still hold, "
             "and by standing the thumbs-up down while a pump is under way.", 1,
             "Was severity 3 before the fix; retained here as a resolved finding."),
            ("With no hand in view the colour pen detector would accept any green object "
             "as the cursor - on an ordinary desk, a quarter of all frames. A new pen "
             "track now requires a hand.", 1,
             "Was severity 3; pen state went from 'low' on 49% of frames to 'lost' on 100%."),
            ("The pointer is lost whenever the hand leaves the frame, and the frame is "
             "narrow. Users must learn where the camera can see.", 2,
             "The tracking chips report it, but recovery is the user's problem."),
            ("A pen left resting after an answer used to answer the next quiz question by "
             "itself. After any selection the pen must now move before holding still "
             "counts again.", 1,
             "Was severity 4: it submitted answers nobody chose. InteractionManager.ts."),
        ],
    },
    {
        "n": 5,
        "name": "Comfort and safety",
        "ask": "Does interaction cause discomfort?",
        "weight": 0.11,
        "notes": "Sensory conflict, muscle fatigue, physical constraints.",
        "findings": [
            ("No head-mounted display, no locomotion, no imposed camera movement, so "
             "the cybersickness risk the framework is most concerned with does not "
             "arise here.", 0,
             "AR is composited on a monitor; the user's viewpoint is their own eyes."),
            ("Holding an arm up to point, and a card up to the camera, is tiring. This "
             "is gorilla-arm fatigue and it is inherent to mid-air interaction.", 3,
             "Partly mitigated: the AR organ stands still by itself, so no card has to be "
             "put down, and view tools duplicate every gesture for one-handed use. "
             "A long session is still physically demanding and we have not measured it."),
            ("The session clock suggests a break after a while.", 0, "Context rule 'long-session'."),
            ("PERCLOS drowsiness detection runs continuously and suggests a break.", 0,
             "interpretation/affect.py."),
        ],
    },
    {
        "n": 6,
        "name": "Cognitive load",
        "ask": "Is attention guided, not hijacked?",
        "weight": 0.13,
        "notes": "Diegetic, contextual cues over text-heavy overlays and competing stimuli.",
        "findings": [
            ("At most four main actions per screen, and at most six organ cards per "
             "view, following Hick's law.", 0, "SPEC 3.3."),
            ("Ten seconds of focus bring coloured light to the edges, shapes floating up the "
             "sides and a few kind words. It rewards attention and also competes for it, next to "
             "the reading panel.", 2,
             "Requested by the team. The middle of the screen stays clear, it never runs in a "
             "quiz or a lecture, and Settings turns it off."),
            ("The gesture legend is always on screen. It is necessary - the vocabulary "
             "is learned, not discovered - but it is permanent text furniture of the "
             "kind the heuristic warns against.", 2,
             "Nothing hides it once it has been learned."),
            ("During a quiz the structure names and the reading panel are hidden, so "
             "attention is on the model.", 0, "Context rule 'quiz'."),
            ("The expression badge and the attention strip are extra things on screen "
             "during study and during a quiz respectively.", 1,
             "Defensible: a camera that watches a face and says nothing about what it "
             "sees is the arrangement people object to."),
        ],
    },
    {
        "n": 7,
        "name": "System transparency and feedback",
        "ask": "Does the system explain why it responded?",
        "weight": 0.12,
        "notes": "Every action needs a readable consequence; feedback loops prevent loss of control.",
        "findings": [
            ("Every adaptation announces itself in a banner naming cause and effect, "
             "and Settings switches all of them off.", 0,
             "Three invariants enforced across the rule table in core/context.ts."),
            ("The tracking chips say continuously what the camera can and cannot see.", 0,
             "TopBar PEN and HAND chips."),
            ("The expression reading is shown back to the person it is read from, with "
             "'from facial movement' attached rather than a claim about feelings.", 0,
             "ExpressionBadge; follows Barrett et al. 2019."),
            ("Gaze calibration now reports the accuracy it achieved and refuses a fit "
             "that is too inaccurate, instead of saying 'calibrated' over a useless "
             "mapping.", 0,
             "Was severity 4 - the mapping was fitted against the wrong coordinate "
             "system and silently reported as success."),
            ("The AR view always says how to turn the organ, or which card it is on.", 0, "ArHint."),
            ("The organ-card detector gives no visible progress while it makes up its "
             "mind over four frames; the module simply opens.", 1,
             "A third of a second, so the gap is short, but there is no 'nearly'."),
        ],
    },
    {
        "n": 8,
        "name": "Learning and adaptation support",
        "ask": "Can users learn by doing?",
        "weight": 0.10,
        "notes": "Progressive mechanics, adaptive difficulty, personalisation, biometric responsiveness.",
        "findings": [
            ("A tutorial teaches each gesture in turn, with practice that does not "
             "navigate anywhere.", 0, "features/tutorial, six lessons."),
            ("The legend on every screen is generated from that screen's bindings, so "
             "what it says and what the service listens for cannot drift apart.", 0,
             "input/bindings.ts."),
            ("Biometric responsiveness, which the lecture calls out specifically, is "
             "present: expression drives the focus reward, and gaze drives the quiz "
             "invigilation.", 0, "Context rule 'deep-focus' and core/focusMonitor.ts."),
            ("Calibration is per person and stored with the account, so the app adapts "
             "to each user's eyes and reach.", 0, "profiles.calibration."),
            ("Difficulty does not adapt. Quiz questions are a fixed bank and the order "
             "is seeded, not responsive to how the student is doing.", 2,
             "The framework asks for dynamic adjustment of difficulty; we do not have it."),
            ("Progress tracking exists but is thin - structures viewed and quiz scores, "
             "with no sense of mastery over time.", 1, "profiles.progress."),
        ],
    },
]

SEVERITY = {
    0: "No issue",
    1: "Cosmetic",
    2: "Minor",
    3: "Major",
    4: "Critical",
}


def mean(values):
    return sum(values) / len(values) if values else 0.0


def para(doc, text="", *, size=9.5, bold=False, italic=False, color=INK,
         align=None, space_after=4, space_before=0, indent=0.0):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_after = Pt(space_after)
    pf.space_before = Pt(space_before)
    if align is not None:
        p.alignment = align
    if indent:
        pf.left_indent = Inches(indent)
    if text:
        r = p.add_run(text)
        r.font.name = FONT
        r.font.size = Pt(size)
        r.bold = bold
        r.italic = italic
        r.font.color.rgb = color
    return p


def heading(doc, text, size=13, color=ACCENT, space_before=12, level=2):
    """A real heading, so Word's navigation pane and table of contents see it."""
    p = para(doc, text, size=size, bold=True, color=color,
             space_before=space_before, space_after=3)
    p.style = doc.styles[f"Heading {level}"]
    pf = p.paragraph_format
    pf.space_before, pf.space_after, pf.keep_with_next = Pt(space_before), Pt(3), True
    return p


def table(doc, rows, widths, *, size=8, header=True, align_right=()):
    t = doc.add_table(rows=0, cols=len(widths))
    t.autofit = False
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    t._tbl.tblPr.append(layout)
    for i, w in enumerate(widths):
        t.columns[i].width = Inches(w)
    for r_i, row in enumerate(rows):
        row_el = t.add_row()
        # A row stays on one page, and the header repeats on the next.
        props = row_el._tr.get_or_add_trPr()
        props.append(OxmlElement("w:cantSplit"))
        if header and r_i == 0:
            props.append(OxmlElement("w:tblHeader"))
        cells = row_el.cells
        for c_i, (cell, w) in enumerate(zip(row, widths)):
            cells[c_i].width = Inches(w)
            cp = cells[c_i].paragraphs[0]
            cp.paragraph_format.space_after = Pt(1)
            cp.paragraph_format.space_before = Pt(1)
            if c_i in align_right:
                cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = cp.add_run(str(cell))
            r.font.name = FONT
            r.font.size = Pt(size)
            r.bold = header and r_i == 0
            r.font.color.rgb = INK
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:color"), "C7CDD6")
        borders.append(el)
    t._tbl.tblPr.append(borders)
    return t


def new_document():
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = FONT
    st.font.size = Pt(10.5)
    st.paragraph_format.space_after = Pt(3)
    for sec in doc.sections:
        sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)  # A4
        sec.top_margin = sec.bottom_margin = Inches(0.65)
        sec.left_margin = sec.right_margin = Inches(0.75)
    return doc


def write(doc, prefix=""):
    """The whole evaluation, into any document. `prefix` numbers its sections."""
    # --- method ---
    heading(doc, prefix + "1.  Method", space_before=4)
    para(doc, "The framework is the eight-domain VR heuristic set from Lec12, which was chosen over "
              "Nielsen's ten because this application puts a 3D object in the user's physical space "
              "and is operated with the body. As the lecture puts it: screen heuristics are necessary, "
              "but in VR they are not sufficient.")
    para(doc, "Each heuristic was checked against the code, the test runs and our own use, findings were "
              "recorded, and each was rated on the lecture's scale:")
    table(doc, [["0", "1", "2", "3", "4"],
                ["No issue", "Cosmetic", "Minor", "Major", "Critical"]],
          [1.3] * 5, align_right=(0, 1, 2, 3, 4))
    para(doc, "")

    para(doc, "Weighting.", bold=True, space_after=2)
    para(doc, "The lecture's VR-HWI uses context-sensitive weights, and the context here differs from "
              "head-mounted VR in one way that matters: there is no HMD, no locomotion and no imposed "
              "camera movement, so the sensory conflict that drives cybersickness does not arise. "
              "Comfort is therefore weighted below what an HMD study would use — though not out, because "
              "mid-air interaction has its own fatigue problem. Interaction naturalness and embodiment "
              "carry the most weight, because gesture and pose are the whole input vocabulary here, and "
              "cognitive load and transparency follow, because the app replaces a familiar pointing "
              "device with a learned one.")

    para(doc, "Scoring.", bold=True, space_after=2, space_before=6)
    para(doc, "For each heuristic, s = (4 − mean severity) ÷ 4 × 100, so 100 means no issues found and "
              "0 would mean every finding was critical. VR-HWI = Σ wᵢ·sᵢ over the eight domains.")

    # --- the table of results ---
    rows = [["#", "Heuristic", "Findings", "Mean sev.", "Worst", "Weight", "Score"]]
    total = 0.0
    for h in HEURISTICS:
        sev = [f[1] for f in h["findings"]]
        m = mean(sev)
        score = (4 - m) / 4 * 100
        total += h["weight"] * score
        rows.append([h["n"], h["name"], len(sev), f"{m:.2f}", max(sev),
                     f"{h['weight']:.2f}", f"{score:.1f}"])
    rows.append(["", "VR-HWI (weighted)", "", "", "", f"{sum(h['weight'] for h in HEURISTICS):.2f}",
                 f"{total:.1f}"])

    heading(doc, prefix + "2.  Results")
    table(doc, rows, [0.35, 2.05, 0.7, 0.8, 0.6, 0.65, 0.65], align_right=(0, 2, 3, 4, 5, 6))
    para(doc, "")
    para(doc, f"VR-HWI = {total:.1f} / 100.", size=14, bold=True, color=ACCENT, space_before=4)
    para(doc, "Read it as a summary of this evaluation, not as a grade. The index compresses "
              f"{sum(len(h['findings']) for h in HEURISTICS)} findings into one number, and the findings below are what can actually be "
              "acted on.", size=10, color=MUTED)

    worst = sorted(
        ((h["name"], f[0], f[1]) for h in HEURISTICS for f in h["findings"] if f[1] >= 2),
        key=lambda x: -x[2],
    )
    heading(doc, prefix + "3.  What to fix first")
    para(doc, "Issues at severity 2 or above, worst first.", size=10, color=MUTED, space_after=6)
    table(doc, [["Sev.", "Heuristic", "Issue"]] +
          [[s, name, text] for name, text, s in worst],
          [0.5, 1.75, 4.5], align_right=(0,))

    # --- domain by domain ---
    para(doc, "", size=4, space_after=0)
    heading(doc, prefix + "4.  Domain by domain", space_before=0)

    for h in HEURISTICS:
        sev = [f[1] for f in h["findings"]]
        m = mean(sev)
        heading(doc, f"{h['n']}.  {h['name']}", size=11.5, color=INK, space_before=9, level=3)
        para(doc, f"ASK / {h['ask']}", size=10, italic=True, color=ACCENT, space_after=2)
        para(doc, h["notes"], size=10, color=MUTED, space_after=5)
        table(doc,
              [["Finding", "Sev.", "Evidence"]] +
              [[f[0], f"{f[1]} {SEVERITY[f[1]]}", f[2]] for f in h["findings"]],
              [3.0, 0.95, 2.8], align_right=(1,))
        para(doc, f"Mean severity {m:.2f}  ·  score {(4 - m) / 4 * 100:.1f}  ·  weight {h['weight']:.2f}",
             size=9, italic=True, color=MUTED, space_before=3)

    # --- limitations ---
    para(doc, "", size=4, space_after=0)
    heading(doc, prefix + "5.  Limitations of this evaluation", space_before=0)
    for text in [
        "The lecture asks for three to five evaluators working independently, then a structured "
        "synthesis. This is one draft pass by the development side, made from the code, the test runs "
        "and our own use. People who built a thing know where not to look, so it probably finds fewer "
        "problems than exist. The severities should be checked by the other team members.",
        "No outside users were observed. The user scenarios are written for that second pass.",
        "The weights are our judgement, argued in section 1. Other weights change the index, not the "
        "findings.",
        "Faults fixed during development stay in the list. They are rated by what remains after the "
        "fix, and the evidence column says how severe they were before.",
        "Fatigue was not measured. Its severity of 3 rests on the literature and our own use.",
    ]:
        para(doc, "•  " + text, size=10.5, indent=0.12, space_after=5)

    heading(doc, prefix + "6.  Conclusion")
    ranked = sorted(HEURISTICS, key=lambda h: mean([f[1] for f in h["findings"]]))
    def average(h):
        return mean([f[1] for f in h["findings"]])

    lowest = [h["name"].lower() for h in ranked if average(h) == average(ranked[-1])]
    para(doc, f"AnatoMotion scores {total:.1f} on the VR-HWI. The strongest domain is "
              f"{ranked[0]['name'].lower()}. The weakest: {' and '.join(sorted(lowest))}. The AR organ "
              "is steady but not fixed to the room, and the focus animation shares the screen with the "
              "reading. The single most severe finding is elsewhere, in comfort and safety. Mid-air "
              "interaction makes people hold their arms up, and interface design can shorten that but "
              "not remove it.")
    para(doc, "The two findings most worth acting on are both about learned rather than natural "
              "interaction: the open-close-open gesture is a code with no affordance behind it, and the "
              "gesture legend is permanent text furniture that exists because the vocabulary has to be "
              "learned. Both are honest consequences of building an interface with no keyboard, no mouse "
              "and no click — and both are places where the card, which is a real object with a real "
              "affordance, already shows the better answer.")

    return total


def main():
    doc = new_document()
    para(doc, "Heuristic Evaluation of AnatoMotion", size=20, bold=True, space_after=2)
    para(doc, "Against the eight VR/AR heuristics (Lec12), with 0–4 severity and the VR-HWI index",
         size=11, italic=True, color=MUTED, space_after=4)
    para(doc, "AnatoMotion — a camera-driven anatomy tutor with a 3D viewer and card-based AR.  "
              "CS484 Human–Computer Interaction, Phase IV.  MSA University.",
         size=9.5, color=MUTED, space_after=6)
    total = write(doc)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(f"wrote {OUT}  VR-HWI = {total:.1f}")


if __name__ == "__main__":
    main()
