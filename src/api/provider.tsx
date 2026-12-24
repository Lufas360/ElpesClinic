import { QueryClientProvider, type QueryClient } from '@tanstack/react-query';
import { useEffect, useState, type ReactNode } from 'react';
import { onSessionEnd, onWrite } from './client';
import { queryKeys } from './queries';
import { createQueryClient, endSession } from './queryClient';

// Who is signed in doesn't change with a write. The attention list is keyed by the messaging
// session, so it is read again once that was checked again.
const ownSchedule = new Set<unknown>([queryKeys.me[0], queryKeys.notificationAttention(undefined)[0]]);

/** Reads what is on screen again, except what was read since: many writes already refresh the
 * lists they know they change. */
function refreshAfterWrite(client: QueryClient) {
  const before = client.getQueryCache().getAll().map((query) => [query, query.state] as const);
  setTimeout(() => {
    const old = new Set<unknown>(before.filter(([query, state]) =>
      // A read that was under way may have been answered before the write.
      (state === query.state || state.fetchStatus === 'fetching')
      && query.isActive() && !ownSchedule.has(query.queryKey[0])).map(([query]) => query));
    // The first read of something is never started twice, so one from before the write has to stop.
    void client.cancelQueries({ predicate: (query) => old.has(query) && query.state.data === undefined })
      .then(() => client.invalidateQueries({ predicate: (query) => old.has(query) }));
  }, 100);
}

/** Pass `client` in tests to inspect query state; the app lets the provider create one.
 *
 * Any write refreshes everything on screen. The same contact, conversation or appointment shows on
 * several pages, so no write has to know which ones it affects. */
export function ApiProvider({ children, client }: { children: ReactNode; client?: QueryClient }) {
  const [ownClient] = useState(createQueryClient);
  const queryClient = client ?? ownClient;
  useEffect(() => onWrite(() => refreshAfterWrite(queryClient)), [queryClient]);
  useEffect(() => onSessionEnd((refusal) => endSession(queryClient, refusal)), [queryClient]);
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}
