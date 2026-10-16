import { GestureButton } from './GestureButton';
import s from './ui.module.css';

interface Option<V> {
  value: V;
  label: string;
}

/** Figma `SegmentOption` row: a constrained choice, no free text (Error prevention). */
export function SegmentedControl<V extends string | boolean>({
  id, options, value, onChange,
}: {
  id: string;
  options: Option<V>[];
  value: V;
  onChange: (v: V) => void;
}) {
  return (
    <div className={s.segmented} role="radiogroup">
      {options.map((o) => (
        <GestureButton
          key={String(o.value)}
          id={`${id}:${String(o.value)}`}
          label={o.label}
          className={s.segment}
          selected={o.value === value}
          onSelect={() => o.value !== value && onChange(o.value)}
        />
      ))}
    </div>
  );
}
