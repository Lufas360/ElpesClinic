import { QueryClientProvider, type QueryClient } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { createQueryClient } from './queryClient';

/** Pass `client` in tests to inspect query state; the app lets the provider create one. */
export function ApiProvider({ children, client }: { children: ReactNode; client?: QueryClient }) {
  const [ownClient] = useState(createQueryClient);
  return <QueryClientProvider client={client ?? ownClient}>{children}</QueryClientProvider>;
}
