import { expect, test } from '@playwright/test';
import { API, LOCAL, apiLogin, resetAssignments, resetQuestions, tap, uiLogin } from './helpers';

/**
 * Item 1 end to end: the scenario loop.
 *
 *   teacher signs in -> adds a student -> assigns study material and a quiz
 *   -> student signs in -> sees the assignment first on their home screen
 *   -> teacher sees the class view
 *
 * Plus the two rules that protect it: a student cannot reach the console, and
 * the keyboard does nothing once the study stage begins.
 */

const STAMP = Date.now().toString(36).slice(-5);
const NEW_STUDENT = { name: 'Test Student', username: `test${STAMP}`, password: 'study123' };

test('a wrong password is refused with a reason, and nothing is signed in', async ({ page }) => {
  await uiLogin(page, 'nour', 'definitely-wrong');
  await expect(page.getByRole('alert')).toContainText(/not right/i);
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
});

test('sign-up offers face enrolment, and skipping it still signs you in', async ({ page, request }) => {
  const username = `fresh${Date.now().toString(36).slice(-5)}`;
  await page.goto('/');
  await page.getByRole('button', { name: 'Create an account' }).click();
  await page.getByLabel('Full name').fill('Fresh Student');
  await page.getByLabel('Username').fill(username);
  await page.getByLabel('Password', { exact: true }).fill('pass1234');
  await page.getByLabel('Repeat password').fill('pass1234');
  await page.getByRole('button', { name: 'Create account' }).click();

  // Step two: the optional face, with a preview so you can see you are framed.
  await expect(page.getByRole('heading', { name: 'Set up face sign-in' })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(/not a photograph/)).toBeVisible();

  await page.getByRole('button', { name: /Skip/ }).click();
  // A student goes on to the camera check and then the calibration wizard.
  await expect(page.getByText(/Getting the camera ready|Show your pen|Start studying/)).toBeVisible({
    timeout: 20_000,
  });

  // Tidy up, or every run leaves another account behind.
  const teacher = await apiLogin(request, 'hani', 'teach123');
  const headers = { ...LOCAL, Authorization: `Bearer ${teacher.token}` };
  const { users } = await (await request.get(`${API}/users`, { headers })).json();
  for (const u of users as { id: string; name: string }[]) {
    if (u.name === 'Fresh Student') await request.delete(`${API}/users/${u.id}`, { headers });
  }
});

test('sign-up refuses a teacher without the access code', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Create an account' }).click();
  await expect(page.getByRole('heading', { name: 'Create an account' })).toBeVisible();

  await page.getByLabel('Full name').fill('Impostor Person');
  await page.getByLabel('Username').fill(`fake${STAMP}`);
  await page.getByLabel('Password', { exact: true }).fill('pass1234');
  await page.getByLabel('Repeat password').fill('pass1234');
  await page.getByRole('radio', { name: /Teacher/ }).click();
  await page.getByLabel('Teacher access code').fill('not-the-code');
  await page.getByRole('button', { name: 'Create account' }).click();

  await expect(page.getByRole('alert')).toContainText(/access code/i);
});

test('teacher: add a student, assign work with a quiz, then read the class view', async ({ page, request }) => {
  await uiLogin(page, 'hani', 'teach123');

  // A teacher lands in the console, not in the study stage.
  await expect(page.getByRole('tab', { name: 'Students' })).toBeVisible({ timeout: 20_000 });

  // --- Create
  await page.getByLabel('Full name').fill(NEW_STUDENT.name);
  await page.getByLabel('Username').fill(NEW_STUDENT.username);
  await page.getByLabel('Starting password').fill(NEW_STUDENT.password);
  await page.getByRole('button', { name: 'Add student' }).click();
  await expect(page.getByText(`@${NEW_STUDENT.username}`)).toBeVisible();

  // --- Update
  const row = page.locator('tr', { hasText: `@${NEW_STUDENT.username}` });
  await row.getByRole('button', { name: 'Edit' }).click();
  await row.getByLabel(`New name for ${NEW_STUDENT.name}`).fill('Renamed Student');
  await row.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('Renamed Student')).toBeVisible();

  // --- Assign study material and a quiz from the ready-made bank
  await page.getByRole('tab', { name: 'Assignments' }).click();
  await page.getByLabel('Organ').selectOption('heart');
  await page.getByRole('checkbox', { name: 'Mitral valve', exact: true }).check();
  await page.getByRole('checkbox', { name: 'Aortic valve', exact: true }).check();
  await page.getByLabel('Title (optional)').fill(`Valves ${STAMP}`);

  // The bank is ready-made: a quiz can be set without writing anything.
  await expect(page.getByRole('tab', { name: /Ready-made \(\d+\)/ })).toBeVisible();
  const first = page.getByRole('checkbox', { name: /Which valve sits between the left atrium/ });
  await expect(first).toBeVisible();
  await first.check();
  await expect(page.getByText(/Quiz — 1 question chosen/)).toBeVisible();

  // And "point at it" questions come from the ticked structures.
  await page.getByRole('tab', { name: /Point at it/ }).click();
  await page.getByRole('checkbox', { name: /Point at the mitral valve/ }).check();
  await expect(page.getByText(/Quiz — 2 questions chosen/)).toBeVisible();

  await page.getByRole('button', { name: 'Assign to class' }).click();
  await expect(page.locator('tr', { hasText: `Valves ${STAMP}` })).toBeVisible();

  // --- Read the class view
  await page.getByRole('tab', { name: 'Class progress' }).click();
  await expect(page.getByRole('heading', { name: 'Class progress' })).toBeVisible();
  await expect(page.getByText('Nour Adel')).toBeVisible();

  // --- Delete, with a confirmation step
  await page.getByRole('tab', { name: 'Students' }).click();
  const renamed = page.locator('tr', { hasText: `@${NEW_STUDENT.username}` });
  await renamed.getByRole('button', { name: 'Remove' }).click();
  await renamed.getByRole('button', { name: 'Really remove' }).click();
  await expect(page.getByText(`@${NEW_STUDENT.username}`)).toBeHidden();

  // Leave the e2e data as we found it, so repeated runs don't pile up.
  const teacher = await apiLogin(request, 'hani', 'teach123');
  const auth = { ...LOCAL, Authorization: `Bearer ${teacher.token}` };
  const { assignments } = await (await request.get(`${API}/assignments`, { headers: auth })).json();
  for (const a of assignments as { id: string; title: string }[]) {
    if (a.title.startsWith('Valves ')) await request.delete(`${API}/assignments/${a.id}`, { headers: auth });
  }
});

test('teacher: write a multiple-choice question, assign it, and see the grade', async ({ page, request }) => {
  await resetAssignments(request);
  await resetQuestions(request, 'kidney');
  await uiLogin(page, 'hani', 'teach123');
  await page.getByRole('tab', { name: 'Assignments' }).click();
  await page.getByLabel('Organ').selectOption('kidney');

  // Write one.
  const prompt = `Which part filters the blood? ${STAMP}`;
  await page.getByText('Add your own multiple-choice question').click();
  await page.getByLabel('Question', { exact: true }).fill(prompt);
  await page.getByLabel('Option 1', { exact: true }).fill('The glomerulus');
  await page.getByLabel('Option 2', { exact: true }).fill('The renal capsule');
  await page.getByLabel('Option 1 is correct').check();
  await page.getByLabel('Topic', { exact: true }).fill('Function');
  await page.getByRole('button', { name: 'Save question' }).click();

  // It lands in "Your questions", already ticked.
  await expect(page.getByRole('tab', { name: /Your questions \(\d+\)/ })).toBeVisible();
  await expect(page.getByText(prompt)).toBeVisible();
  await expect(page.getByText(/Quiz — \d+ questions? chosen/)).toBeVisible();

  // Assign it to one student, who then sits it.
  const teacher = await apiLogin(request, 'hani', 'teach123');
  const auth = { ...LOCAL, Authorization: `Bearer ${teacher.token}` };
  const roster = await (await request.get(`${API}/users`, { headers: auth })).json();
  const karim = roster.users.find((u: { username: string }) => u.username === 'karim');

  await page.getByLabel('Title (optional)').fill(`Kidney quiz ${STAMP}`);
  // Assign to Karim alone: untick everyone, then tick him. Naming the others
  // would break the moment another student exists.
  const assignTo = page.locator('label', { has: page.locator('input[type=checkbox]') }).filter({
    hasText: /Nabil|Adel|Fathy|Hegazy|Mostafa|Student/,
  });
  for (const box of await assignTo.locator('input[type=checkbox]').all()) {
    if (await box.isChecked()) await box.uncheck();
  }
  await page.getByRole('checkbox', { name: 'Karim Nabil' }).check();
  await page.getByRole('button', { name: 'Assign to class' }).click();
  await expect(page.locator('tr', { hasText: `Kidney quiz ${STAMP}` })).toBeVisible();

  const assignments = await (await request.get(`${API}/assignments`, { headers: auth })).json();
  const mine = assignments.assignments.find((a: { title: string }) => a.title === `Kidney quiz ${STAMP}`);
  expect(mine.quiz[0].prompt).toBe(prompt);
  expect(mine.assignedTo).toEqual([karim.id]);

  // The student answers it; the grade reaches the teacher's dashboard.
  const student = await apiLogin(request, 'karim', 'study123');
  await request.post(`${API}/assignments/${mine.id}/submit`, {
    headers: { ...LOCAL, Authorization: `Bearer ${student.token}` },
    data: { score: 1, total: 1, durationS: 12 },
  });

  await page.getByRole('tab', { name: 'Class progress' }).click();
  const row = page.locator('tr', { hasText: 'Karim Nabil' });
  await expect(row.getByText('1/1')).toBeVisible();

  await request.delete(`${API}/assignments/${mine.id}`, { headers: auth });
  await resetQuestions(request, 'kidney');
});

test('student: assigned work is the first thing on the home screen', async ({ page, request }) => {
  // Arrange: a clean slate, then the teacher assigns something to Salma.
  await resetAssignments(request);
  const teacher = await apiLogin(request, 'hani', 'teach123');
  const auth = { ...LOCAL, Authorization: `Bearer ${teacher.token}` };
  const roster = await (await request.get(`${API}/users`, { headers: auth })).json();
  const salma = roster.users.find((u: { username: string }) => u.username === 'salma');

  const created = await request.post(`${API}/assignments`, {
    headers: auth,
    data: {
      title: `Mitral valve ${STAMP}`,
      organ: 'heart',
      parts: ['mitral_valve'],
      quiz: [{ id: 'q1', type: 'point', prompt: 'Point at the mitral valve', partId: 'mitral_valve' }],
      assignedTo: [salma.id],
      dueAt: Date.now() / 1000 + 3600 * 20,
    },
  });
  const assignmentId = (await created.json()).assignment.id;

  // Salma has calibrated before, so she goes straight to the start menu.
  const salmaAuth = await apiLogin(request, 'salma', 'study123');
  await request.put(`${API}/users/${salma.id}/profile`, {
    headers: { ...LOCAL, Authorization: `Bearer ${salmaAuth.token}` },
    data: { calibration: { box: [0.2, 0.2, 0.8, 0.8] }, progress: { tutorialDone: true, lastOrgan: 'liver' } },
  });

  await uiLogin(page, 'salma', 'study123');

  // Her assigned work outranks "Continue: Liver" - the context rule from item 2.
  const assigned = page.getByRole('button', { name: /Open assigned work/ });
  await expect(assigned).toBeVisible({ timeout: 20_000 });
  await expect(assigned).toContainText(`Mitral valve ${STAMP}`);
  await expect(assigned).toContainText('due tomorrow');
  await expect(page.getByRole('button', { name: /Continue: Liver/ })).toBeHidden();

  // The identity chip names who is signed in, so work is never logged to the wrong account.
  await expect(page.getByTitle(/Salma Hegazy/)).toBeVisible();

  // The keyboard is not an input here.
  await page.keyboard.press('a');
  await expect(page.getByText(/keyboard is off here/i)).toBeVisible();

  // A student has no console, and the backend refuses even a direct call.
  await expect(page.getByRole('button', { name: 'Teacher console' })).toBeHidden();
  const refused = await request.get(`${API}/class`, {
    headers: { ...LOCAL, Authorization: `Bearer ${salmaAuth.token}` },
  });
  expect(refused.status()).toBe(403);

  // Clean up the assignment this test created.
  await request.delete(`${API}/assignments/${assignmentId}`, { headers: auth });
});

test('signing out returns to the keyboard stage', async ({ page, request }) => {
  const { token, user } = await apiLogin(request, 'karim', 'study123');
  await request.put(`${API}/users/${user.id}/profile`, {
    headers: { ...LOCAL, Authorization: `Bearer ${token}` },
    data: { calibration: { box: [0.2, 0.2, 0.8, 0.8] }, progress: { tutorialDone: true } },
  });
  await page.addInitScript((t) => localStorage.setItem('anatomotion.token', JSON.stringify(t)), token);
  await page.goto('/');
  await expect(page.getByRole('button', { name: 'Start studying' })).toBeVisible({ timeout: 20_000 });

  await tap(page, 'Sign out');
  await expect(page.getByRole('dialog')).toContainText('Sign out?');
  await tap(page, /^Sign out$/);
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
});
