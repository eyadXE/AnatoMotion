import { useEffect, useState } from 'react';
import { APP_NAME, DEV_INPUT, HEALTH_URL } from './app.config';
import { usePointer, useServiceState } from './input';
import styles from './ScaffoldCheck.module.css';

type Health = { state: 'pending' } | { state: 'ok'; uptimeS: number } | { state: 'error' };

/**
 * M0 placeholder screen: proves the WS link, /health, tokens, font and the
 * dev pointer work end to end. Replaced by the S2 Start Menu in M3.
 */
export function ScaffoldCheck() {
  const service = useServiceState();
  const pointer = usePointer();
  const health = useHealth(service.connection === 'open');

  const ws = service.connection;
  return (
    <main className={styles.page}>
      {ws === 'reconnecting' && (
        <div className={styles.banner} role="status">
          Reconnecting to camera service…
        </div>
      )}
      <h1 className={styles.wordmark}>{APP_NAME}</h1>
      <p className={styles.tagline}>
        Learn anatomy with your hands: point with the pen, gesture with the other hand.
      </p>

      <ul className={styles.checks}>
        <Check label="Vision service (WebSocket)" value={ws === 'open' ? '✓ Connected' : ws === 'connecting' ? '… Connecting' : '✕ Reconnecting'} tone={ws === 'open' ? 'ok' : ws === 'connecting' ? 'warn' : 'bad'} />
        <Check
          label="/health"
          value={health.state === 'ok' ? `✓ OK (up ${health.uptimeS}s)` : health.state === 'pending' ? '… Waiting' : '✕ Unreachable'}
          tone={health.state === 'ok' ? 'ok' : health.state === 'pending' ? 'warn' : 'bad'}
        />
        <Check
          label="Camera"
          value={service.status ? (service.status.camera === 'ok' ? '✓ OK' : '– Not yet (M1)') : '…'}
          tone={service.status?.camera === 'ok' ? 'ok' : 'warn'}
        />
        <Check
          label="Pointer"
          value={pointer ? `✓ ${pointer.src} ${Math.round(pointer.x)}, ${Math.round(pointer.y)}` : '– Not tracked'}
          tone={pointer ? 'ok' : 'warn'}
        />
      </ul>

      {DEV_INPUT && <p className={styles.note}>Dev input enabled: the mouse simulates the pen pointer.</p>}
    </main>
  );
}

function Check({ label, value, tone }: { label: string; value: string; tone: 'ok' | 'warn' | 'bad' }) {
  return (
    <li className={styles.check}>
      <span className={styles.label}>{label}</span>
      <span className={styles[tone]}>{value}</span>
    </li>
  );
}

function useHealth(connected: boolean): Health {
  const [health, setHealth] = useState<Health>({ state: 'pending' });
  useEffect(() => {
    let cancelled = false;
    const poll = async () => {
      try {
        const res = await fetch(HEALTH_URL);
        const body = (await res.json()) as { ok: boolean; uptimeS: number };
        if (!cancelled) setHealth(body.ok ? { state: 'ok', uptimeS: body.uptimeS } : { state: 'error' });
      } catch {
        if (!cancelled) setHealth({ state: 'error' });
      }
    };
    void poll();
    const id = setInterval(poll, 2000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [connected]);
  return health;
}
