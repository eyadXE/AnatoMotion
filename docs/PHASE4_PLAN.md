# Phase IV: the scenario, the requirements it implies, and the plan

This file is the working checklist. The scenario below is the user's, in their words,
reorganised into the two roles. Everything the app does has to be traceable to a line here.

## The scenario

**A student** signs in by face and reaches their own modules by one of two routes: holding an
organ photo up to the camera, or opening and closing their hand. Opening a module shows the
3D model and the material; expression monitoring runs while they study and reports what it
reads. The quiz ends the module. While the quiz is on, gaze tracking watches whether their
attention is still on the exam, and a spoken alert brings them back if it is not. They submit
at the end.

**A teacher** signs in and sees every module and every student. They put students into a
module, and tick a box to set that module's quiz for a student. A results page shows every
student's score together with how much of the quiz they spent looking at it. *Start teaching*
asks which module, then opens the lecture view: the 3D model, with an AR option that puts the
organ in the room.

## Requirements

| ID | Requirement | Brief item |
|---|---|---|
| R1 | A student sees **only** the modules their teacher gave them - no browsing the whole library | 1 |
| R2a | Showing an organ card to the camera opens **that module** directly | 2, 4 |
| R2b | Open-close-open the hand opens the module list | 2 |
| R3 | A module always carries its quiz, and the quiz is reachable from the module | 1 |
| R4 | Expression monitoring runs while studying and reports its reading on screen | 7 |
| R5 | Gaze tracking runs during the quiz; losing attention triggers a **spoken** alert | 8 |
| R6 | The student submits the quiz and sees the result | 1 |
| R7 | A teacher sees all modules and all students | 1 |
| R8 | A teacher adds and removes students from a module | 1 |
| R9 | A teacher ticks a box to set the quiz for a student | 1 |
| R10 | A results page: scores, focus percentage, and the look-away analysis from gaze | 8, 10 |
| R11 | *Start teaching* -> choose a module -> the lecture view with the 3D model | 1 |
| R12 | The lecture view has an AR option showing the organ in the room, interactive | 3 |
| R13 | A notebook that trains the organ-card CNN from scratch, with loss curves, and a folder of cards to show in the demo | 2, 4 |
| R14 | Every hand gesture works, and there is a way to prove it | 4, 5 |

## Plan

### A. Make the gestures provably work (R14)
- [x] A1 The one-hand rule: a lone hand gestures as well as points
- [x] A2 Harden it - a flickering colour-pen detection must not silence the gestures
- [x] A3 `scripts/gesture-doctor.py`: a live readout of exactly what the service sees
- [x] A4 Tests for both

### B. The student's workflow (R1, R3, R4)
- [x] B1 The student's home reveals modules by gesture, card, or pointer - and nothing else
- [x] B2 The organ library is the teacher's lecture chooser, not a student door
- [x] B3 A module opened by a student always offers its quiz
- [x] B4 An expression badge while studying, with the confidence behind it

### C. The quiz (R5, R6, R9)
- [x] C1 `quizAssigned` per enrolment, set by the teacher
- [x] C2 A focus monitor during the quiz: off-screen gaze and a missing face
- [x] C3 A spoken alert when attention leaves the exam
- [x] C4 Focus and look-away figures stored with the result

### D. The teacher's workflow (R7-R12)
- [x] D1 Modules and students on one screen
- [x] D2 The quiz checkbox per student
- [x] D3 Results: score, focus percentage, look-aways
- [x] D4 Start teaching -> module -> lecture view
- [ ] D5 The AR option in the lecture view - labelled and wired; needs a marker in front of the real camera

### E. The organ-card CNN (R2a, R13)
- [x] E1 A dataset built from the six organ thumbnails
- [x] E2 A notebook: preprocessing, training from scratch, loss curves
- [x] E3 ONNX export, and the detector behind `cv2.dnn`
- [x] E4 A card opens its module directly, timed as the object route
- [x] E5 A folder of cards to show on a phone in the demo

### F. Documentation and tests
- [x] F1 Requirement docs updated for the changed meanings
- [x] F2 End-to-end tests for both workflows
