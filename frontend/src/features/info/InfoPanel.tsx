import { useEffect, useRef, useState, type ComponentType, type MutableRefObject } from 'react';
import { SYSTEM_COLOR_VAR, SYSTEM_LABEL, type InfoContent, type OrganContent } from '../../core/content';
import { slot } from '../../core/registry';
import { useGestureTarget } from '../../input/useGestureTarget';
import { GestureButton } from '../../ui/GestureButton';
import s from './Info.module.css';

export interface InfoTabProps {
  info: InfoContent;
  isPart: boolean;
  organ: OrganContent;
  related: { id: string; name: string }[];
  onSelectRelated: (id: string) => void;
}

const SCROLL_PX_PER_S = 360;

/**
 * S5 Info Panel. Tabs come from the `viewer.info.tabs` slot, so a future
 * "Ask AI" tab is just another registered panel (SPEC §6.4).
 */
export function InfoPanel({
  organ, partId, open, onToggle, onSelectPart, bodyRef, panelRef,
}: {
  organ: OrganContent;
  partId: string | null;
  open: boolean;
  onToggle: () => void;
  onSelectPart: (id: string) => void;
  bodyRef: MutableRefObject<HTMLDivElement | null>;
  panelRef: MutableRefObject<HTMLElement | null>;
}) {
  const tabs = slot('viewer.info.tabs');
  const [tab, setTab] = useState(tabs[0]?.id ?? 'overview');
  const part = partId ? organ.parts.find((p) => p.id === partId) ?? null : null;
  const info: InfoContent = part ?? organ.overview;

  useEffect(() => {
    bodyRef.current?.scrollTo({ top: 0 });
  }, [partId, tab, bodyRef]);

  if (!open) {
    return (
      <aside ref={panelRef} className={s.rail}>
        <GestureButton id="info:show" label="« Show info" onSelect={onToggle} />
      </aside>
    );
  }

  const Active = (tabs.find((t) => t.id === tab) ?? tabs[0])?.component as ComponentType<InfoTabProps> | undefined;
  const related = (part?.related ?? [])
    .map((id) => organ.parts.find((p) => p.id === id))
    .filter((p): p is NonNullable<typeof p> => !!p)
    .map((p) => ({ id: p.id, name: p.name }));

  return (
    <aside ref={panelRef} className={s.panel} aria-label="Structure information">
      <GestureButton id="info:hide" label="» Hide" className={s.hide} onSelect={onToggle} />
      <div className={s.head}>
        <span className="overline">{part ? 'Selected structure' : 'Organ overview'}</span>
        <h2 className={s.name}>{info.name}</h2>
        {info.latin && <span className={s.latin}>{info.latin}</span>}
        <span className={s.tag}>
          <i style={{ background: `var(${SYSTEM_COLOR_VAR[info.system]})` }} />
          {SYSTEM_LABEL[info.system]} · {organ.organ.name}
        </span>
      </div>
      <div className={s.tabs} role="tablist">
        {tabs.map((t) => (
          <GestureButton key={t.id} id={`info:tab:${t.id}`} label={t.label} className={s.tab} selected={t.id === tab} onSelect={() => setTab(t.id)} />
        ))}
      </div>
      <div />
      <div className={s.bodyWrap}>
        <ScrollZone id="info:scroll-up" dir={-1} bodyRef={bodyRef} label="▲ Hold here to scroll up" />
        <div ref={bodyRef} className={s.body}>
          {Active && <Active info={info} isPart={!!part} organ={organ} related={related} onSelectRelated={onSelectPart} />}
          {!part && <div className={s.hintBox}>🖊️ Point at a structure with your pen to learn about it.</div>}
          {related.length > 0 && (
            <>
              <h3>Related structures</h3>
              <div className={s.related}>
                {related.map((r) => (
                  <GestureButton key={r.id} id={`info:related:${r.id}`} label={r.name} onSelect={() => onSelectPart(r.id)} />
                ))}
              </div>
            </>
          )}
          <p className={s.draft}>
            {info.reviewedBy ? `Reviewed by ${info.reviewedBy}.` : 'Draft text: not yet reviewed by the medical-student collaborator.'}
          </p>
        </div>
        <ScrollZone id="info:scroll-down" dir={1} bodyRef={bodyRef} label="▼ Hold here to scroll" />
      </div>
    </aside>
  );
}

/** 64 px dwell zone: scrolls steadily while the pen rests on it (Steering law: no thin scrollbars). */
function ScrollZone({ id, dir, bodyRef, label }: { id: string; dir: 1 | -1; bodyRef: MutableRefObject<HTMLDivElement | null>; label: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState(false);
  useGestureTarget(ref, { id, onHover: setHover, magnetism: false });
  useEffect(() => {
    if (!hover) return;
    let raf = 0;
    let last = performance.now();
    const start = last + 250; // short delay so passing over the zone doesn't scroll
    const step = (t: number) => {
      if (t > start) bodyRef.current?.scrollBy({ top: dir * SCROLL_PX_PER_S * ((t - last) / 1000) });
      last = t;
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [hover, dir, bodyRef]);
  return (
    <div ref={ref} className={s.scrollZone} style={{ display: 'grid', placeItems: 'center', borderRadius: 'var(--radius-md)', border: `var(--bw) dashed ${hover ? 'var(--accent)' : 'var(--border)'}` }}>
      {label}
    </div>
  );
}
