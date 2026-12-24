import type { UseQueryResult } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { mayNotSee } from '../api/client';
import './workspace.css';

/** Shows what `query` read. Before that it says that it is loading, or why there is nothing to show
 * and how to try again. When only a refresh fails, what was read stays and may be out of date. Nobody
 * sees it any more when the session ended, but it is still there, with what was typed in it. */
export default function Loaded<Data>({ query, loading, failed, children }: {
  query: Pick<UseQueryResult<Data>, 'data' | 'error' | 'isError' | 'isFetching' | 'refetch'>;
  loading: string;
  failed: string;
  children: (data: Data) => ReactNode;
}) {
  const retry = () => { void query.refetch(); };
  const refused = mayNotSee(query.error) && query.error.message;
  const shown = query.data !== undefined && !refused;
  return <>
    {!query.isError ? !shown && <p className="empty" role="status">{loading}</p>
      : shown ? <StaleNotice reading={query.isFetching} onRetry={retry}>Não foi possível atualizar. O que vê pode estar desatualizado.</StaleNotice>
        : <div className="empty"><p role="alert">{refused || failed}</p><Retry reading={query.isFetching} onRetry={retry} /></div>}
    {query.data !== undefined && <div className="loaded" hidden={!shown}>{children(query.data)}</div>}
  </>;
}

/** Above something that may be old or incomplete. The button also says when it is being read again,
 * so only the sentence is an alert. */
export function StaleNotice({ reading, onRetry, children }: { reading: boolean; onRetry: () => void; children: ReactNode }) {
  return <div className="booking-notice stale-notice">
    <p role="alert">{children}</p><Retry reading={reading} onRetry={onRetry} />
  </div>;
}

export function Retry({ reading, onRetry, ...first }: { reading: boolean; onRetry: () => void; 'data-autofocus'?: boolean }) {
  return <button {...first} className="secondary-button" type="button" aria-disabled={reading} onClick={() => { if (!reading) onRetry(); }}>
    <span>{reading ? 'A atualizar…' : 'Tentar novamente'}</span></button>;
}
