# Amr — CRUD, context awareness, and the ANOVA

Read [the shared page](../README.md) first for how the app fits together.

1. **CRUD.** Accounts, modules and quiz results: creating, reading, updating and
   deleting them, with no keyboard.
2. **Context awareness.** The app notices the situation and adapts to it.
3. **ANOVA.** Is showing a card faster than using a gesture?

---

# Part 1 — CRUD

## Where the code is

| File | What it does |
|---|---|
| [`accounts/store.py`](../../backend/anatomotion_vision/accounts/store.py) | the accounts |
| [`accounts/modules.py`](../../backend/anatomotion_vision/accounts/modules.py) | who has which module, its quiz, and the result |
| [`accounts/profiles.py`](../../backend/anatomotion_vision/accounts/profiles.py) | each person's settings, calibration and progress |
| [`accounts/jsonfile.py`](../../backend/anatomotion_vision/accounts/jsonfile.py) | safe reading and writing |
| [`transport/http_api.py`](../../backend/anatomotion_vision/transport/http_api.py) | the web addresses the app calls |
| [`ModulesScreen.tsx`](../../frontend/src/features/teacher/ModulesScreen.tsx) | the teacher gives out modules |
| [`ClassProgressScreen.tsx`](../../frontend/src/features/teacher/ClassProgressScreen.tsx) | the teacher reads the results |

## The four operations

| | Who | How, on screen | Address |
|---|---|---|---|
| **Create** | anyone | Sign up, look at the camera | `POST /api/auth/face-signup` |
| | teacher | hold still on a student's card | `PUT /api/modules/{module}/students/{id}` |
| **Read** | teacher | Results | `GET /api/class` |
| | student | My modules | `GET /api/modules` |
| **Update** | teacher | tick the Quiz box | `PUT /api/modules/{module}/students/{id}/quiz` |
| | student | hand in a quiz | `POST /api/modules/{module}/result` |
| **Delete** | teacher | hold still on the card again | `DELETE /api/modules/{module}/students/{id}` |

**"Based on the context"** here means the role. A teacher and a student call the
same address and get different answers, and the *server* checks it:

```python
if not actor.is_teacher:
    raise AccountError("forbidden", "Only a teacher can give out modules.")
```

Hiding a button would not be enough, because anyone can call an address. There
is a test that signs in as a student and tries.

## Storage

Plain JSON files in `backend/data/`, which is not in git because it is personal:

```
users.json            accounts
modules.json          who has what, and their results
profiles/<id>.json    settings, calibration, progress
```

Two things make files safe enough:

* **A lock** for each file, so two requests cannot write at once.
* **Atomic writes**: write a temporary file, then rename it. A crash leaves the
  old file, never half of a new one.

---

# Part 2 — Context awareness

## Where the code is

| File | What it does |
|---|---|
| [`services/context/service.py`](../../backend/anatomotion_vision/services/context/service.py) | measures the situation |
| [`core/context.ts`](../../frontend/src/core/context.ts) | the rules |
| [`AdaptiveBanner.tsx`](../../frontend/src/ui/AdaptiveBanner.tsx) | tells the user what changed, and why |

## How it works

```mermaid
flowchart LR
  A[Light] --> S
  B[Pen and hand] --> S
  C[Clock] --> S
  S[Context service<br/>waits until it is sure] -- awareness --> R[Rule table]
  E[Expression and gaze] --> R
  G[Role and activity] --> R
  R --> U[The screen changes,<br/>and a banner says why]
```

The service reports facts ("the room is dim"). The app decides what to do.

Each rule is a row: a condition, an effect, and a sentence for the user.

| Rule | When | What changes |
|---|---|---|
| `lecture` | teaching | big labels, nothing recorded |
| `quiz` | in a quiz | structure names hidden |
| `dim-room` | too dark | asks for more light |
| `unsteady-tracking` | tracking is shaky | selecting takes longer |
| `stepped-away` | no pen and no face in view for 20 s | pauses |
| `deep-focus` | 10 s of focus | colour, shapes and kind words |
| `looks-stuck`, `looks-confused` | confused face | a hint |
| `looks-frustrated` | frustrated face | selecting takes longer |
| `looks-tired` | tired face | suggests a break |
| `reading-the-panel` | eyes on the panel | it stays open |
| `long-session` | 25 minutes | suggests a break |

**Three promises.** Every change says why. All but the first two can be switched
off in Settings. None of them changes what a gesture means.

**Waiting until it is sure.** Raw signals flicker. A new value has to last before
it counts (`Debounced`), and the time depends on the direction: 20 seconds to
decide you left, a fifth of a second to notice you are back.

---

# Part 3 — The ANOVA

| | |
|---|---|
| The workbook | [`AnatoMotion_Experiment_ANOVA.xlsx`](../../deliverables/02-experiment/AnatoMotion_Experiment_ANOVA.xlsx) |
| What builds it | [`tools/build_experiment_workbook.py`](../../tools/build_experiment_workbook.py) |

**The question.** Is it faster to open a module by showing its card than by the
open-close-open hand gesture?

**The design.** Five users did both, so it is a **repeated-measures** design.
Each person is compared with themselves.

| User | Hand (s) | Card (s) | Saved (s) |
|---|---|---|---|
| 1 | 44 | 28 | 16 |
| 2 | 78 | 45 | 33 |
| 3 | 35 | 20 | 15 |
| 4 | 105 | 60 | 45 |
| 5 | 90 | 80 | 10 |
| **Mean** | **70.4** | **46.6** | **23.8** |

| Source | SS | df | MS | F | p |
|---|---|---|---|---|---|
| Route | 1416.1 | 1 | 1416.1 | **13.13** | **0.022** |
| Users | 5509.0 | 4 | 1377.3 | | |
| Error | 431.4 | 4 | 107.85 | | |
| Total | 7356.5 | 9 | | | |

**In words.** The card was 23.8 seconds faster on average (34 %). The chance of
seeing a difference this large if the routes were really the same is about 2 %,
F(1, 4) = 13.13, p = 0.022, partial η² = 0.77. Every one of the five was faster
with the card.

**Why the Users row matters.** Some people are slow at everything: user 4 took
105 seconds and user 3 took 35. An ordinary ANOVA would mix that into the error
and miss the effect. Repeated measures takes it out first.

**The equation:** `F = MS route ÷ MS error = 1416.1 ÷ 107.85 = 13.13`. That is above the
critical value of 7.71, so the difference is significant. The workbook shows every
step on its *ANOVA equations* sheet. With only two
routes it is the same test as a paired t-test: t = 3.62, and 3.62² = 13.13.

---

## Test it

```bash
cd backend  && uv run pytest tests/test_accounts.py tests/test_api_accounts.py tests/test_context.py
cd frontend && npx vitest run context store auth routeTiming
cd frontend && npx playwright test accounts context
```

By hand: scenarios
[2](../../deliverables/01-user-scenarios/02-teacher-assigns-a-module.md),
[3](../../deliverables/01-user-scenarios/03-two-routes-to-a-module.md) and
[6](../../deliverables/01-user-scenarios/06-teacher-reads-the-results.md).

## Limits to say out loud

* Five users, one try each. It is a real result from a small sample.
* We did not write down which route each person tried first. If everyone did the
  hand first, part of the gain could be practice.
* JSON files suit one classroom computer, not a university.
* Anyone can sign up as a teacher. A code would need a keyboard.

## Questions you may be asked

**Why not a database?** One computer and a few dozen people. Files are readable,
need no setup, and are written safely.

**Why ANOVA for two conditions?** The course asked for it. With two it matches a
paired t-test exactly, and it still works if a third route is added.

**What does p = 0.022 mean?** If the routes were really equally fast, a gap this
big would turn up about 2 times in 100. It is not the chance that we are wrong.
