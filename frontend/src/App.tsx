import { useEffect } from 'react';
import { startInput, usePointer } from './input';
import { ScaffoldCheck } from './ScaffoldCheck';
import { DwellCursor } from './ui/DwellCursor';

export function App() {
  useEffect(startInput, []);
  const pointer = usePointer();
  return (
    <>
      <ScaffoldCheck />
      {pointer && <DwellCursor x={pointer.x} y={pointer.y} />}
    </>
  );
}
