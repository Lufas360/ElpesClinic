import { useState } from 'react';

/** What staff change in a form while colleagues may change the same record. `saved` is what was last
 * read: fields left alone follow it, and so does a field again once its new value is the saved one. */
export function useDraft<Field extends string>(saved: Record<Field, string>) {
  const [touched, setTouched] = useState<ReadonlyMap<Field, { from: string; to: string }>>(new Map());
  const changes = new Map([...touched].filter(([field, { to }]) => to !== saved[field]));
  if (changes.size < touched.size) setTouched(changes);

  return {
    dirty: changes.size > 0,
    /** The changed fields, each with its new value. */
    changes: [...changes].map(([field, { to }]) => [field, to] as const),
    changed: (field: Field) => changes.has(field),
    value: (field: Field) => changes.get(field)?.to ?? saved[field],
    set: (field: Field, to: string) => setTouched((current) =>
      new Map(current).set(field, { from: current.get(field)?.from ?? saved[field], to })),
    /** Whether a colleague saved something else in a field that is being changed here. */
    changedElsewhere: (field: Field) => changes.has(field) && changes.get(field)!.from !== saved[field],
  };
}
