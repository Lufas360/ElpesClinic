import { createContext, useContext, useId, useLayoutEffect } from 'react';

export type FormState = { dirty: boolean; busy: boolean };
/** Where a dialog hears from the forms inside it; without a state, that form is gone. */
export const Forms = createContext<(form: string, state?: FormState) => void>(() => {});

/** For a form somewhere inside a dialog: tells it what leaving would lose, and when to wait. */
export function useUnsaved({ dirty, busy }: FormState) {
  const report = useContext(Forms);
  const form = useId();
  // Layout, not passive: the dialog must not still be waiting when the page shows that it is saved.
  useLayoutEffect(() => {
    report(form, { dirty, busy });
    return () => report(form);
  }, [report, form, dirty, busy]);
}
