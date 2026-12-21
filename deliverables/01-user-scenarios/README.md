# User scenarios

Seven scenarios to run the app against. Each one is a **script you can follow at
the machine**, not a description of a feature: it names who is doing it, what
they are trying to achieve, every step, and what you should see. If a step does
not do what it says here, that is a defect — write it down.

| # | Scenario | Who | Time | Needs |
|---|---|---|---|---|
| [1](01-first-run-sign-up.md) | A new student signs up and gets going | Nour, student | 4 min | camera |
| [2](02-teacher-assigns-a-module.md) | A teacher gives out a module and sets its quiz | Dr Hani, teacher | 5 min | camera, two accounts |
| [3](03-two-routes-to-a-module.md) | Reaching a module two ways — the experiment | student | 6 min | camera, organ cards |
| [4](04-studying-with-ar.md) | Studying an organ, and holding it in your hand | student | 7 min | camera, organ cards |
| [5](05-sitting-the-quiz.md) | Sitting a quiz while the app watches attention | student | 8 min | camera, gaze calibrated |
| [6](06-teacher-reads-the-results.md) | A teacher reads scores, confusion and attention | Dr Hani, teacher | 4 min | scenario 5 done first |
| [7](07-focus-and-expressions.md) | The app reads your expression and adapts | student | 5 min | camera, a module open |

## Before you start

```bash
cd /home/pc/Desktop/HCI_project
scripts/dev.sh
```

Then open **http://127.0.0.1:5173**. `Ctrl+C` stops both halves.

**Sit centred, with a light facing you.** Most of what looks like a bug in a
camera interface is the camera not being able to see. The chips in the top
right say what it can see; check them before blaming anything else.

Print or display the organ cards from `training/cards/` — scenarios 3 and 4
need them.

## How to record what happens

Each scenario ends with a table. Fill it in as you go:

| Step | Worked? | What actually happened |
|---|---|---|

A scenario that fails at step 4 is more useful than one you abandon, so keep
going to the end and note every step.
