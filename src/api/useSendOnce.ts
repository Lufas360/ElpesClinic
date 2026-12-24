import { useLayoutEffect, useRef, useState } from 'react';
import { fieldErrors, mayHaveHappened } from './client';

/** Creates something exactly once. The page chooses its id, so when the answer is lost the very same
 * request can be sent again. Until then `unconfirmed` is true and nothing else can be sent. Put `form`
 * on the form: the first field a refusal names gets the focus. */
export function useSendOnce<Request extends { id: string }, Made extends object>(send: (request: Request) => Promise<Made>) {
  const sending = useRef(false);
  const [pending, setPending] = useState(false);
  const [unconfirmed, setUnconfirmed] = useState<Request>();
  const [error, setError] = useState<unknown>();
  const errors = fieldErrors(error);
  const form = useRef<HTMLFormElement>(null);
  useLayoutEffect(() => { if (error) form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(); }, [error]);

  /** Answers with what was made, as it is now. */
  async function submit(details: Omit<Request, 'id'>) {
    if (sending.current) return undefined;
    const request = unconfirmed ?? { ...details, id: crypto.randomUUID() } as Request;
    sending.current = true;
    setPending(true);
    setError(undefined);
    try {
      const made = await send(request);
      setUnconfirmed(undefined);
      return made;
    } catch (failure) {
      // After a lost answer only a refusal that names what is wrong says that nothing was saved: the
      // API looks for the same request before any check that can change. The session may also have
      // ended, or Google or Meta be busy.
      const known = fieldErrors(failure).size > 0;
      setUnconfirmed(mayHaveHappened(failure) || (unconfirmed && !known) ? request : undefined);
      setError(failure);
      return undefined;
    } finally {
      sending.current = false;
      setPending(false);
    }
  }

  return {
    form, submit, pending, unconfirmed: Boolean(unconfirmed), errors,
    failure: !error || errors.size ? ''
      : mayHaveHappened(error) ? 'Não foi possível confirmar se ficou guardado. Confirme o mesmo pedido antes de continuar.'
      : (error as Error).message,
  };
}
