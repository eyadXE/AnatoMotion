import { useState } from 'react';
import { api } from '../../core/api';
import { useAuth, type PublicUser } from '../../core/auth';
import { optionLabel, SETTING_DEFS, type Settings } from '../../core/settings';
import { useApp } from '../../core/store';
import { useScreen } from '../../core/useScreen';
import { B, useBindings } from '../../input/bindings';
import { GestureButton } from '../../ui/GestureButton';
import { Screen } from '../../ui/Screen';
import { SegmentedControl } from '../../ui/SegmentedControl';
import s from './Settings.module.css';

/** S7: constrained controls only (segmented buttons), changes apply instantly. */
export function SettingsScreen() {
  useScreen('settings');
  const settings = useApp((st) => st.settings);
  const setSetting = useApp((st) => st.setSetting);
  const resetSettings = useApp((st) => st.resetSettings);
  const showToast = useApp((st) => st.showToast);
  const askConfirm = useApp((st) => st.askConfirm);
  const navigate = useApp((st) => st.navigate);
  const back = useApp((st) => st.back);
  const setPaused = useApp((st) => st.setPaused);
  const user = useAuth((st) => st.user);
  const setUser = useAuth((st) => st.setUser);
  const [faceBusy, setFaceBusy] = useState(false);

  /**
   * Face sign-in (Phase IV item 6), opt-in from here.
   *
   * Enrolling takes a few frames, averages them into one template and stores
   * only that. The copy below is part of the feature, not decoration: people
   * should know what is kept before they agree to it.
   */
  async function enrolFace() {
    if (!user) return;
    setFaceBusy(true);
    try {
      const res = await api<{ user: PublicUser }>(`/users/${user.id}/face`, { method: 'POST' });
      setUser(res.user);
      showToast('Face sign-in is on. Your password still works.');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not read your face');
    } finally {
      setFaceBusy(false);
    }
  }

  async function forgetFace() {
    if (!user) return;
    setFaceBusy(true);
    try {
      const res = await api<{ user: PublicUser }>(`/users/${user.id}/face`, { method: 'DELETE' });
      setUser(res.user);
      showToast('Face data deleted');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not delete it');
    } finally {
      setFaceBusy(false);
    }
  }

  useBindings([B.point(), B.dwell('Choose'), B.tap('Choose now'), B.back(back), B.menu(() => setPaused(true)), B.stroke('sweep_right', 'Back', back)]);

  const change = <K extends keyof Settings>(key: K, label: string, value: Settings[K]) => {
    setSetting(key, value);
    showToast(`Saved: ${label} · ${optionLabel(key, value)}`);
  };

  const rows = (section: 'interaction' | 'display') =>
    SETTING_DEFS.filter((d) => d.section === section).map((d) => (
      <div key={d.key} className={s.row}>
        <div>
          <b>{d.label}</b>
          <small>{d.hint}</small>
        </div>
        <SegmentedControl
          id={`settings:${d.key}`}
          options={d.options as { value: string | boolean; label: string }[]}
          value={settings[d.key] as string | boolean}
          onChange={(v) => change(d.key, d.label, v as Settings[typeof d.key])}
        />
      </div>
    ));

  return (
    <Screen crumbs={['Home', 'Settings']}>
      <div className={s.wrap}>
        <div className={s.head}>
          <h1>Settings</h1>
          <p>Changes apply instantly. Every option is a fixed choice, with nothing to type.</p>
        </div>
        <div className={s.cols}>
          <section className={s.col}>
            <span className="overline">Interaction</span>
            {rows('interaction')}
          </section>
          <section className={s.col}>
            <span className="overline">Display &amp; feedback</span>
            {rows('display')}
            <div className={s.row}>
              <div>
                <b>Face sign-in</b>
                <small>
                  {user?.faceEnrolled
                    ? 'On. Only a set of numbers is stored — not a photograph — and it never leaves this machine.'
                    : 'Optional. Look at the camera instead of typing your password.'}
                </small>
              </div>
              {user?.faceEnrolled ? (
                <GestureButton
                  id="settings:face-forget"
                  label="Delete face data"
                  icon="⌫"
                  variant="destructive"
                  disabled={faceBusy}
                  onSelect={() =>
                    askConfirm({
                      title: 'Delete your face data?',
                      body: 'Face sign-in stops working. Your password is unaffected.',
                      confirmLabel: 'Delete',
                      onConfirm: () => void forgetFace(),
                    })
                  }
                />
              ) : (
                <GestureButton
                  id="settings:face-enrol"
                  label={faceBusy ? 'Look at the camera…' : 'Set up face sign-in'}
                  icon="◉"
                  disabled={faceBusy}
                  onSelect={() => void enrolFace()}
                />
              )}
            </div>
            <div className={s.actions}>
              <GestureButton id="settings:recalibrate" label="Recalibrate" icon="◎" onSelect={() => navigate({ name: 'calibration' })} />
              <GestureButton
                id="settings:reset"
                label="Reset to defaults"
                icon="↺"
                variant="destructive"
                onSelect={() =>
                  askConfirm({
                    title: 'Reset all settings?',
                    body: 'Every option goes back to its default value.',
                    confirmLabel: 'Reset',
                    onConfirm: () => {
                      resetSettings();
                      showToast('Settings reset to defaults');
                    },
                  })
                }
              />
            </div>
          </section>
        </div>
      </div>
    </Screen>
  );
}
