import { useState } from 'react';

type Option = readonly [value: string, label: string];

/** The options of a select whose list can change while the form is open: the `fixed` ones and what is
 * `offered`, once that is known. The `chosen` one stays, and says so when it is no longer offered:
 * without it the browser would show another one as the choice. */
export default function Options({ chosen, fixed = [], offered }: {
  chosen: string;
  fixed?: readonly Option[];
  offered: readonly Option[] | undefined;
}) {
  const [last, setLast] = useState<Option>();
  const all = [...fixed, ...offered ?? []];
  const now = all.find(([value]) => value === chosen);
  if (now && (now[0] !== last?.[0] || now[1] !== last[1])) setLast(now);
  // A form that was closed only remembers which one it was.
  const label = last?.[0] === chosen ? last[1] : 'Escolha anterior';
  return <>
    {all.map(([value, name]) => <option key={value} value={value}>{name}</option>)}
    {!now && chosen && <option value={chosen}>{offered ? `${label} (já não disponível)` : label}</option>}
  </>;
}
