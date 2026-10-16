import type { ReactNode } from 'react';
import { GestureLegend } from './GestureLegend';
import s from './shell.module.css';
import { TopBar } from './TopBar';

/** Global layout (SPEC §3.2): top bar, content, gesture legend. */
export function Screen({ crumbs, back = true, children }: { crumbs: string[]; back?: boolean; children: ReactNode }) {
  return (
    <div className={s.screen}>
      <TopBar crumbs={crumbs} back={back} />
      <main className={s.content}>{children}</main>
      <GestureLegend />
    </div>
  );
}
