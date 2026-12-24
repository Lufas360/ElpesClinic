import { useId, type ReactNode } from 'react';

/** A labelled control with what is wrong with it underneath. Spread the given props on the control. */
export default function Field({ label, error, children }: {
  label: string;
  error?: string;
  children: (control: { id: string; 'aria-invalid'?: true; 'aria-describedby'?: string }) => ReactNode;
}) {
  const id = useId();
  return <div className="form-field">
    <label htmlFor={id}>{label}</label>
    {children(error ? { id, 'aria-invalid': true, 'aria-describedby': `${id}-error` } : { id })}
    {error && <p className="field-error" id={`${id}-error`}>{error}</p>}
  </div>;
}
