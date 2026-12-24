import { focusManager, QueryCache, QueryClient } from '@tanstack/react-query';
import { type ApiError, mayNotSee } from './client';

// By itself TanStack Query only notices a tab that was hidden. A window beside another one is
// always visible, and coming back to it only gives it the focus.
focusManager.setEventListener((onFocus) => {
  const back = () => onFocus();
  for (const event of ['visibilitychange', 'focus']) window.addEventListener(event, back);
  return () => { for (const event of ['visibilitychange', 'focus']) window.removeEventListener(event, back); };
});

/** Once staff may not see something any more, only reading it again says that they may: a failure
 * of another kind in between changes nothing. */
const refusals = new WeakMap<object, ApiError>();

/** What nothing on screen reads: under another filter or on another page it would be there again. */
function forgetTheRest(cache: QueryCache) {
  for (const query of cache.getAll()) if (!query.isActive()) query.reset();
}

/** The session ended for everything on screen, whatever was asked for. An answer that is still on
 * its way may be from before, and would bring the rest back. The Agenda, Mensagens and their older
 * dialogs don't hide what they show yet: that follows in TEE-34 (test case 13). */
export function endSession(client: QueryClient, refusal: ApiError) {
  const cache = client.getQueryCache();
  forgetTheRest(cache);
  for (const query of cache.getAll()) if (query.isActive()) {
    refusals.set(query, refusal);
    void query.cancel({ revert: true });
    query.setState({ status: 'error', error: refusal });
  }
}

export function createQueryClient() {
  const queryCache: QueryCache = new QueryCache({
    onError(error, query) {
      const before = refusals.get(query);
      if (mayNotSee(error)) { refusals.set(query, error); forgetTheRest(queryCache); }
      else if (before) query.setState({ error: before });
    },
    onSuccess(_, query) {
      refusals.delete(query);
      // Somebody is signed in again, so the rest of what the end of the session hid comes back too.
      void client.refetchQueries({ predicate: (other) => refusals.get(other)?.status === 401 }, { cancelRefetch: false });
    },
  });
  // A query without data forgets why it failed as soon as it is asked again, and what was refused
  // would look allowed until the answer is there.
  queryCache.subscribe((event) => {
    if (event.type !== 'updated' || event.action.type !== 'fetch') return;
    const refusal = refusals.get(event.query);
    if (refusal) event.query.setState({ status: 'error', error: refusal });
  });
  const client = new QueryClient({ queryCache, defaultOptions: { queries: { refetchOnWindowFocus: false } } });
  return client;
}
