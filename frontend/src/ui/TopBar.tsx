import { APP_NAME, PREVIEW_URL } from '../app.config';
import { useApp } from '../core/store';
import { usePointerSource, useServiceState } from '../input';
import { GestureButton } from './GestureButton';
import s from './shell.module.css';
import { TrackingChip } from './TrackingChip';
import { UserChip } from './UserChip';

export function TopBar({ crumbs, back }: { crumbs: string[]; back: boolean }) {
  const goBack = useApp((st) => st.back);
  const preview = useApp((st) => st.settings.cameraPreview);
  const mode = useApp((st) => st.settings.mode);
  const service = useServiceState();
  const src = usePointerSource();
  const t = service.tracking;
  const penState = mode === 'hand_only' ? 'lost' : src === 'finger' ? 'low' : (t?.pen ?? 'lost');

  return (
    <header className={s.topbar}>
      {back ? (
        <GestureButton id="topbar:back" label="Back" icon="◀" className={s.back} onSelect={goBack} />
      ) : (
        <div className={s.wordmark}>{APP_NAME}</div>
      )}
      <nav className={s.crumbs} aria-label="Breadcrumb">
        {crumbs.map((c, i) => (
          <span key={i} style={{ display: 'contents' }}>
            {i > 0 && <span className={s.crumbSep}>›</span>}
            {i === crumbs.length - 1 ? <b>{c}</b> : <span>{c}</span>}
          </span>
        ))}
      </nav>
      <div className={s.status}>
        <div className={s.chips}>
          <UserChip />
          <TrackingChip
            label="PEN"
            state={penState}
            detail={mode === 'hand_only' ? 'Off (hand only)' : src === 'finger' ? 'Fingertip' : undefined}
          />
          <TrackingChip label="HAND" state={t?.hand ?? 'lost'} />
        </div>
        {preview && service.status?.camera === 'ok' && (
          <img className={s.preview} src={PREVIEW_URL} alt="Camera preview with hand and pen overlays" />
        )}
      </div>
    </header>
  );
}
