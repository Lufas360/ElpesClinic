import { useState } from 'react';
import { fieldErrors, mayHaveHappened } from './client';
import { useSave } from './useSave';

/** Creates something exactly once. The page chooses its id, so when the answer is lost the very same
 * request can be sent again. Until then `unconfirmed` is true and nothing else can be sent. */
export function useSendOnce<Request extends { id: string }, Made extends object>(send: (request: Request) => Promise<Made>) {
  const { save, ...state } = useSave();
  const [unconfirmed, setUnconfirmed] = useState<Request>();

  /** Answers with what was made, as it is now. */
  async function submit(details: Omit<Request, 'id'>) {
    const request = unconfirmed ?? { ...details, id: crypto.randomUUID() } as Request;
    let made: Made | undefined;
    await save(async () => { made = await send(request); }, async (failure) => {
      // After a lost answer only a refusal that names what is wrong says that nothing was saved: the
      // API looks for the same request before any check that can change. The session may also have
      // ended, or Google or Meta be busy.
      const known = fieldErrors(failure).size > 0;
      setUnconfirmed(mayHaveHappened(failure) || (unconfirmed && !known) ? request : undefined);
      return false;
    });
    if (made) setUnconfirmed(undefined);
    return made;
  }

  return {
    ...state, submit, unconfirmed: Boolean(unconfirmed),
    failure: unconfirmed && state.lost
      ? 'Não foi possível confirmar se ficou guardado. Confirme o mesmo pedido antes de continuar.' : state.failure,
  };
}
