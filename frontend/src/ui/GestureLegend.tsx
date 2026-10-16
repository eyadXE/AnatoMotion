import { useApp } from '../core/store';
import { DWELL_MS } from '../core/settings';
import { LEGEND_NAME, useActiveBindings } from '../input/bindings';
import s from './shell.module.css';

/** Generated from the active screen's bindings (SPEC §3.2): it can't drift from real behaviour. */
export function GestureLegend() {
  const bindings = useActiveBindings();
  const dwell = useApp((st) => DWELL_MS[st.settings.dwell] / 1000);
  return (
    <footer className={s.legend} aria-label="Gestures on this screen">
      <span className={s.legendTitle}>Gestures on this screen</span>
      {bindings.map((b, i) => {
        const meta = LEGEND_NAME[b.gesture];
        const name = b.gesture === 'dwell' ? `Hold still ${dwell} s` : (b.name ?? meta.name);
        return (
          <div key={`${b.gesture}-${i}`} className={s.legendItem}>
            <span aria-hidden>{meta.icon}</span>
            <b>{name}</b>
            <span>= {b.label}</span>
          </div>
        );
      })}
    </footer>
  );
}
