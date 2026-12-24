import type { ReactNode } from 'react';
import { useApp } from '../core/store';
import { B, useBindings } from '../input/bindings';
import { GestureLegend } from './GestureLegend';
import s from './shell.module.css';
import { TopBar } from './TopBar';

/**
 * Global layout (SPEC §3.2): top bar, content, gesture legend.
 *
 * It also gives every screen the two sweeps of the open hand (item 5): left
 * goes back, right goes forward again to the screen Back just left - the way a
 * browser's two arrows work. `sweeps={false}` turns them off where leaving by
 * accident would cost something: the quiz, calibration, the welcome screen.
 */
export function Screen({
  crumbs,
  back = true,
  sweeps = true,
  children,
}: {
  crumbs: string[];
  back?: boolean;
  sweeps?: boolean;
  children: ReactNode;
}) {
  const goBack = useApp((st) => st.back);
  const goForward = useApp((st) => st.forward);
  const canForward = useApp((st) => st.ahead.length > 0);
  useBindings(
    sweeps
      ? [
          ...(back ? [B.stroke('sweep_left', 'Back', goBack)] : []),
          ...(canForward ? [B.stroke('sweep_right', 'Forward', goForward)] : []),
        ]
      : [],
  );
  return (
    <div className={s.screen}>
      <TopBar crumbs={crumbs} back={back} />
      <main className={s.content}>{children}</main>
      <GestureLegend />
    </div>
  );
}
