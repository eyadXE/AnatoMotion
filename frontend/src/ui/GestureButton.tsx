import { useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { type SelectMethod } from '../input/InteractionManager';
import { useGestureTarget } from '../input/useGestureTarget';
import { playCue } from '../core/sound';
import s from './ui.module.css';

export interface GestureButtonProps {
  id: string;
  label: ReactNode;
  icon?: ReactNode;
  variant?: 'primary' | 'secondary' | 'destructive';
  selected?: boolean;
  disabled?: boolean;
  onSelect?: (method: SelectMethod) => void;
  thumbsUp?: boolean;
  layer?: number;
  dwellMs?: number;
  className?: string;
  style?: CSSProperties;
  ariaLabel?: string;
}

/**
 * Figma `GestureButton`: idle, hover (border + glow), selected, disabled.
 * Selection by dwell, pinch-tap or (if `thumbsUp`) thumbs-up; never by mouse/touch.
 */
export function GestureButton({
  id, label, icon, variant = 'secondary', selected, disabled, onSelect, thumbsUp, layer, dwellMs,
  className, style, ariaLabel,
}: GestureButtonProps) {
  const ref = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState(false);
  useGestureTarget(ref, {
    id,
    disabled,
    thumbsUp,
    layer,
    dwellMs,
    destructive: variant === 'destructive',
    onHover: (h) => setHover(h),
    onSelect: onSelect
      ? (m) => {
          playCue();
          onSelect(m);
        }
      : undefined,
  });
  const cls = [
    s.btn,
    variant === 'primary' && s.primary,
    variant === 'destructive' && s.destructive,
    selected && s.selected,
    hover && !disabled && s.hover,
    disabled && s.disabled,
    className,
  ]
    .filter(Boolean)
    .join(' ');
  return (
    <div ref={ref} className={cls} style={style} role="button" aria-disabled={disabled} aria-pressed={selected} aria-label={ariaLabel}>
      {icon && <span className={s.icon} aria-hidden>{icon}</span>}
      {label}
    </div>
  );
}
