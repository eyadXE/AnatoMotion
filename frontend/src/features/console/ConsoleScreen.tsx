import { useState } from 'react';
import { useAuth } from '../../core/auth';
import { useContext } from '../../core/context';
import { useApp } from '../../core/store';
import { Avatar, DeskScreen } from '../../ui/DeskScreen';
import s from '../../ui/desk.module.css';
import { AssignmentsTab } from './AssignmentsTab';
import { ClassTab } from './ClassTab';
import { StudentsTab } from './StudentsTab';

type Tab = 'students' | 'assignments' | 'class';

const TABS: { id: Tab; label: string }[] = [
  { id: 'students', label: 'Students' },
  { id: 'assignments', label: 'Assignments' },
  { id: 'class', label: 'Class progress' },
];

/**
 * Teacher console (desk stage).
 *
 * This is the teacher's half of the scenario: manage the class, set the study
 * material and the quiz, then read the results. "Start lecture" leaves for the
 * study stage, which is when the camera opens.
 */
export function ConsoleScreen() {
  const [tab, setTab] = useState<Tab>('students');
  const user = useAuth((st) => st.user);
  const logout = useAuth((st) => st.logout);
  const navigate = useApp((st) => st.navigate);

  return (
    <DeskScreen wide>
      <div className={s.actions} style={{ justifyContent: 'space-between' }}>
        <div className={s.who}>
          {user && <Avatar name={user.name} color={user.avatarColor} />}
          <span>
            <b>{user?.name}</b>
            <small>
              Teacher <span className={`${s.pill} ${s.pillTeacher}`}>console</span>
            </small>
          </span>
        </div>
        <div className={s.actions}>
          <button
            className={`${s.button} ${s.primary}`}
            title="Present to the class: large labels, no reading panel, nothing recorded to your progress"
            onClick={() => {
              // The "what" context for item 2: presenting, not studying.
              useContext.getState().setLectureMode(true);
              navigate({ name: 'boot' });
            }}
          >
            ▶ Start lecture
          </button>
          <button className={`${s.button} ${s.ghost}`} onClick={() => void logout()}>
            Sign out
          </button>
        </div>
      </div>

      <div className={s.tabs} role="tablist" aria-label="Console sections">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            className={`${s.tab} ${tab === t.id ? s.tabOn : ''}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'students' && <StudentsTab />}
      {tab === 'assignments' && <AssignmentsTab />}
      {tab === 'class' && <ClassTab />}
    </DeskScreen>
  );
}
