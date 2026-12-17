import { useAuth } from '../../core/auth';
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

  useBindings([
    B.point(),
    B.dwell('Choose'),
    B.tap('Choose now'),
    B.back(back),
    B.menu(() => setPaused(true)),
    B.stroke('sweep_right', 'Back', back),
  ]);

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
          <p>
            Changes apply instantly. Every option is a fixed choice, with nothing to type.
            {user && <> Signed in as <b>{user.name}</b>.</>}
          </p>
        </div>
        <div className={s.cols}>
          <section className={s.col}>
            <span className="overline">Interaction</span>
            {rows('interaction')}
          </section>
          <section className={s.col}>
            <span className="overline">Display &amp; feedback</span>
            {rows('display')}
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
