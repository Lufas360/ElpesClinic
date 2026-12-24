import { useLayoutEffect, useRef, useState } from 'react';
import { ApiError, fieldErrors, mayHaveHappened } from './client';

/** One save at a time, with what to say about it. Put `form` on the form: the first field a refusal
 * names gets the focus. Otherwise it goes back to what had it, because the browser takes it from
 * anything a form disables meanwhile. */
export function useSave() {
  const saving = useRef(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>();
  const errors = fieldErrors(error);
  const form = useRef<HTMLFormElement>(null);
  const focused = useRef<HTMLElement>(null);
  useLayoutEffect(() => { if (!pending && document.activeElement === document.body) focused.current?.focus(); }, [pending]);
  useLayoutEffect(() => { if (error) form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(); }, [error]);

  /** Answers whether it is saved now. After a failure `wasSaved` looks whether it is after all, as
   * when only the answer was lost. A refusal that names a wrong value never saved anything. */
  async function save(send: () => Promise<unknown>, wasSaved: (failure: unknown) => Promise<boolean>) {
    if (saving.current) return false;
    saving.current = true;
    focused.current = document.activeElement as HTMLElement | null;
    setPending(true);
    setError(undefined);
    try {
      await send();
      return true;
    } catch (failure) {
      if (await wasSaved(failure) && !fieldErrors(failure).size) return true;
      setError(failure);
      return false;
    } finally {
      saving.current = false;
      setPending(false);
    }
  }

  return {
    form, save, pending, errors, failure: !error || errors.size ? '' : explain(error),
    /** The last answer was lost, so it may have been saved. */
    lost: Boolean(error) && mayHaveHappened(error),
  };
}

/** What to tell staff about a save that failed. */
export function explain(error: unknown) {
  if (mayHaveHappened(error)) return 'Não foi possível confirmar se ficou guardado. Tente novamente.';
  if ((error as ApiError).status === 409) return 'Alguém alterou estes dados entretanto. Reveja-os e tente novamente.';
  return (error as ApiError).message;
}
