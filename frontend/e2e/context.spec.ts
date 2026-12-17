import { expect, test } from '@playwright/test';
import { API, LOCAL, apiLogin, resetAssignments, tap, signInAs } from './helpers';

/**
 * Item 2 end to end: the app behaves differently depending on the situation.
 *
 *  - a student opening assigned work sees the assignment strip and a way into
 *    the quiz;
 *  - during the quiz, structure names and the reading panel are gone, because
 *    the activity context says "quiz";
 *  - the result reaches the teacher's class view;
 *  - a teacher who pressed "Start lecture" gets the presentation layout.
 */

const STAMP = Date.now().toString(36).slice(-5);

async function assignTo(request: Parameters<typeof apiLogin>[0], username: string, title: string) {
  const teacher = await apiLogin(request, 'hani', 'teach123');
  const auth = { ...LOCAL, Authorization: `Bearer ${teacher.token}` };
  const roster = await (await request.get(`${API}/users`, { headers: auth })).json();
  const student = roster.users.find((u: { username: string }) => u.username === username);

  const created = await request.post(`${API}/assignments`, {
    headers: auth,
    data: {
      title,
      organ: 'heart',
      parts: ['mitral_valve', 'aortic_valve'],
      quiz: [
        {
          id: 'q1',
          type: 'choice',
          prompt: 'Which valve sits between the left atrium and the left ventricle?',
          options: ['Mitral valve', 'Aortic valve', 'Tricuspid valve', 'Pulmonary valve'],
          answer: 0,
        },
        {
          id: 'q2',
          type: 'choice',
          prompt: 'How many cusps does the aortic valve have?',
          options: ['One', 'Two', 'Three', 'Four'],
          answer: 2,
        },
      ],
      assignedTo: [student.id],
      dueAt: Date.now() / 1000 + 3600 * 20,
    },
  });
  const assignment = (await created.json()).assignment;

  const studentAuth = await apiLogin(request, username, 'study123');
  await request.put(`${API}/users/${student.id}/profile`, {
    headers: { ...LOCAL, Authorization: `Bearer ${studentAuth.token}` },
    data: { calibration: { box: [0.2, 0.2, 0.8, 0.8] }, progress: { tutorialDone: true } },
  });
  return { assignment, student, auth };
}

test('student: assigned work, then a quiz that hides the answers', async ({ page, request }) => {
  await resetAssignments(request);
  const { assignment, student, auth } = await assignTo(request, 'laila', `Valve quiz ${STAMP}`);

  await signInAs(page, request, 'laila', 'study123');
  await tap(page, /Open assigned work/);

  // The viewer shows what was assigned and how much of it has been studied.
  await expect(page.getByText(`Valve quiz ${STAMP}`)).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(/Mitral valve/)).toBeVisible();

  // The reading panel is there while studying...
  await expect(page.getByText('Organ overview')).toBeVisible();

  await tap(page, /Take the quiz/);

  // ...and gone in the quiz, together with the structure names. That is the
  // context rule firing, not anything the quiz screen does itself.
  await expect(page.getByText('Question 1 of 2')).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText('Organ overview')).toBeHidden();
  await expect(page.getByText(/Quiz: structure names are hidden/)).toBeVisible();

  // Answer by pointing: one right, one wrong.
  await tap(page, 'Mitral valve');
  await expect(page.getByText('✓ Correct')).toBeVisible();
  await expect(page.getByText('Question 2 of 2')).toBeVisible({ timeout: 5000 });
  await page.waitForTimeout(500);
  await tap(page, 'One');
  await expect(page.getByText('✗ Not that one')).toBeVisible();

  // Result, and it is sent to the teacher.
  await expect(page.getByText('1/2')).toBeVisible({ timeout: 5000 });
  await expect(page.getByText('Sent to your teacher')).toBeVisible();

  const report = await (await request.get(`${API}/class`, { headers: auth })).json();
  const row = report.students.find((r: { user: { id: string } }) => r.user.id === student.id);
  expect(row.submissions[assignment.id].score).toBe(1);
  expect(row.submissions[assignment.id].total).toBe(2);

  await request.delete(`${API}/assignments/${assignment.id}`, { headers: auth });
});

test('teacher: Start lecture gives the presentation layout', async ({ page, request }) => {
  // The teacher has calibrated before, so the lecture starts without the wizard.
  const teacher = await apiLogin(request, 'hani', 'teach123');
  await request.put(`${API}/users/${teacher.user.id}/profile`, {
    headers: { ...LOCAL, Authorization: `Bearer ${teacher.token}` },
    data: { calibration: { box: [0.2, 0.2, 0.8, 0.8] }, progress: { tutorialDone: true } },
  });

  await signInAs(page, request, 'hani', 'teach123');
  await expect(page.getByRole('tab', { name: 'Students' })).toBeVisible({ timeout: 20_000 });
  await page.getByRole('button', { name: /Start lecture/ }).click();

  await expect(page.getByRole('button', { name: 'Start studying' })).toBeVisible({ timeout: 20_000 });
  await tap(page, 'Start studying');
  await tap(page, 'Open Heart');

  // Lecture layout: no reading panel, and the app says why.
  await expect(page.getByText(/Lecture mode: large labels/)).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText('Organ overview')).toBeHidden();

  // Ending the lecture returns the normal layout.
  await page.keyboard.press('Backspace'); // swipe right = back to the library
  await page.waitForTimeout(300);
  await page.keyboard.press('Backspace'); // back to home
  await tap(page, /End lecture/);
  await expect(page.getByRole('tab', { name: 'Students' })).toBeVisible();
});
