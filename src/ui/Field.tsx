import { useId, type ReactNode } from 'react';

/** A labelled control with what to know about it and what is wrong with it underneath. Spread the
 * given props on the control. */
export default function Field({ label, note, error, children }: {
  label: string;
  note?: string;
  error?: string;
  children: (control: { id: string; 'aria-invalid'?: true; 'aria-describedby'?: string }) => ReactNode;
}) {
  const id = useId();
  return <div className="form-field">
    <label htmlFor={id}>{label}</label>
    {children({
      id,
      ...(error && { 'aria-invalid': true }),
      ...((note || error) && { 'aria-describedby': [note && `${id}-note`, error && `${id}-error`].filter(Boolean).join(' ') }),
    })}
    {note && <p className="field-note" id={`${id}-note`}>{note}</p>}
    {error && <p className="field-error" id={`${id}-error`}>{error}</p>}
  </div>;
}
