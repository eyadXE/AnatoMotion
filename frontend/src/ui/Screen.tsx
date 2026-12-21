import type { ReactNode } from 'react';
import { GestureLegend } from './GestureLegend';
import s from './shell.module.css';
import { TopBar } from './TopBar';

/** Global layout (SPEC §3.2): top bar, content, gesture legend. */
export function Screen({ crumbs, back = true, children }: { crumbs: string[]; back?: boolean; children: ReactNode }) {
  return (
    <div className={s.screen}>
      {/* `data-chrome` is what calm mode fades (item 7). The content is never
          faded: standing back means quieting the furniture, not the anatomy. */}
      <div data-chrome>
        <TopBar crumbs={crumbs} back={back} />
      </div>
      <main className={s.content}>{children}</main>
      <div data-chrome>
        <GestureLegend />
      </div>
    </div>
  );
}
