import { useEffect, useState } from 'react';
import { ApiError } from '../../core/api';
import type { PublicUser } from '../../core/auth';
import { createStudent, deleteUser, listUsers, updateUser } from '../../core/teaching';
import { Avatar } from '../../ui/DeskScreen';
import s from '../../ui/desk.module.css';

/**
 * Students tab: the whole CRUD for item 1 in one screen.
 *
 * Create (add a student), Read (the roster), Update (rename, reset password,
 * unlock) and Delete (remove, with a confirmation step). The backend refuses
 * each of these unless a teacher's token is attached, and refuses outright on
 * another teacher's account.
 */
export function StudentsTab() {
  const [users, setUsers] = useState<PublicUser[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [editName, setEditName] = useState('');
  const [editPassword, setEditPassword] = useState('');
  const [form, setForm] = useState({ name: '', username: '', password: '' });

  async function refresh() {
    try {
      setUsers(await listUsers());
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load the roster.');
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'That did not work.');
    } finally {
      setBusy(false);
    }
  }

  const canAdd = form.name.trim().length >= 2 && form.username.trim().length >= 3 && form.password.length >= 4;
  const students = (users ?? []).filter((u) => u.role === 'student');
  const teachers = (users ?? []).filter((u) => u.role === 'teacher');

  return (
    <div className={s.split}>
      <section className={s.field} style={{ gap: 'var(--space-3)' }}>
        <h2 className={s.sectionTitle}>Students</h2>
        {error && (
          <p className={s.error} role="alert">
            <span aria-hidden>!</span>
            {error}
          </p>
        )}
        {users === null ? (
          <p className={s.empty}>Loading…</p>
        ) : students.length === 0 ? (
          <p className={s.empty}>No students yet. Add the first one on the right.</p>
        ) : (
          <table className={s.table}>
            <thead>
              <tr>
                <th>Name</th>
                <th>Last seen</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {students.map((u) => (
                <tr key={u.id}>
                  <td>
                    <div className={s.who}>
                      <Avatar name={u.name} color={u.avatarColor} />
                      <span>
                        <b>{u.name}</b>
                        <small>@{u.username}</small>
                      </span>
                    </div>
                    {editing === u.id && (
                      <div className={s.row} style={{ marginTop: 'var(--space-2)' }}>
                        <input
                          className={s.input}
                          aria-label={`New name for ${u.name}`}
                          value={editName}
                          placeholder="New full name"
                          onChange={(e) => setEditName(e.target.value)}
                        />
                        <input
                          className={s.input}
                          aria-label={`New password for ${u.name}`}
                          type="password"
                          value={editPassword}
                          placeholder="New password (optional)"
                          onChange={(e) => setEditPassword(e.target.value)}
                        />
                        <button
                          className={`${s.button} ${s.primary} ${s.small}`}
                          disabled={busy || (editName.trim().length < 2 && editPassword.length === 0)}
                          onClick={() =>
                            void run(async () => {
                              const patch: Record<string, unknown> = {};
                              if (editName.trim().length >= 2) patch.name = editName.trim();
                              if (editPassword.length >= 4) patch.password = editPassword;
                              await updateUser(u.id, patch);
                              setEditing(null);
                              setEditPassword('');
                            })
                          }
                        >
                          Save
                        </button>
                        <button className={`${s.button} ${s.ghost} ${s.small}`} onClick={() => setEditing(null)}>
                          Cancel
                        </button>
                      </div>
                    )}
                  </td>
                  <td>
                    {u.locked ? (
                      <span className={`${s.pill} ${s.pillWarn}`}>Locked</span>
                    ) : u.lastSeenAt ? (
                      new Date(u.lastSeenAt * 1000).toLocaleDateString()
                    ) : (
                      <span className={s.pill}>Never</span>
                    )}
                  </td>
                  <td>
                    <div className={s.rowActions}>
                      {u.locked && (
                        <button
                          className={`${s.button} ${s.small}`}
                          disabled={busy}
                          onClick={() => void run(() => updateUser(u.id, { unlock: true }))}
                        >
                          Unlock
                        </button>
                      )}
                      <button
                        className={`${s.button} ${s.small}`}
                        disabled={busy}
                        onClick={() => {
                          setEditing(editing === u.id ? null : u.id);
                          setEditName(u.name);
                          setEditPassword('');
                        }}
                      >
                        Edit
                      </button>
                      {confirmId === u.id ? (
                        <>
                          <button
                            className={`${s.button} ${s.danger} ${s.small}`}
                            disabled={busy}
                            onClick={() =>
                              void run(async () => {
                                await deleteUser(u.id);
                                setConfirmId(null);
                              })
                            }
                          >
                            Really remove
                          </button>
                          <button className={`${s.button} ${s.ghost} ${s.small}`} onClick={() => setConfirmId(null)}>
                            Keep
                          </button>
                        </>
                      ) : (
                        <button
                          className={`${s.button} ${s.danger} ${s.small}`}
                          disabled={busy}
                          onClick={() => setConfirmId(u.id)}
                        >
                          Remove
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {teachers.length > 0 && (
          <p className={s.notice}>
            Teachers on this machine: {teachers.map((t) => t.name).join(', ')}. A teacher account can only be created
            with the access code, and cannot be edited or removed from here.
          </p>
        )}
      </section>

      <section className={s.field} style={{ gap: 'var(--space-3)' }}>
        <h2 className={s.sectionTitle}>Add a student</h2>
        <div className={s.field}>
          <label className={s.label} htmlFor="add-name">
            Full name
          </label>
          <input
            id="add-name"
            className={s.input}
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
        </div>
        <div className={s.field}>
          <label className={s.label} htmlFor="add-username">
            Username
          </label>
          <input
            id="add-username"
            className={s.input}
            value={form.username}
            autoCapitalize="none"
            spellCheck={false}
            onChange={(e) => setForm({ ...form, username: e.target.value })}
          />
        </div>
        <div className={s.field}>
          <label className={s.label} htmlFor="add-password">
            Starting password
          </label>
          <input
            id="add-password"
            className={s.input}
            type="password"
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
          />
        </div>
        <button
          className={`${s.button} ${s.primary}`}
          disabled={!canAdd || busy}
          onClick={() =>
            void run(async () => {
              await createStudent({
                name: form.name.trim(),
                username: form.username.trim(),
                password: form.password,
              });
              setForm({ name: '', username: '', password: '' });
            })
          }
        >
          Add student
        </button>
        <p className={s.notice}>
          The student signs in with this username and password, then changes the password in Settings. Passwords are
          stored hashed — nobody, including you, can read them back.
        </p>
      </section>
    </div>
  );
}
