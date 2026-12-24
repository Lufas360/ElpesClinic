import { QueryObserver } from '@tanstack/react-query';
import { expect, it, vi } from 'vitest';
import { ApiError } from './client';
import { createQueryClient, endSession } from './queryClient';

it('forgets what is on screen but not read any more when the session ends: nothing would bring it back', () => {
  const client = createQueryClient();
  client.setQueryData(['name'], 'Ana Fictícia');
  const stop = new QueryObserver(client, { queryKey: ['name'], queryFn: vi.fn(), enabled: false }).subscribe(() => {});
  endSession(client, new ApiError(401, 'not_authenticated', 'Inicie sessão para continuar.'));

  expect(client.getQueryState(['name'])).toMatchObject({ status: 'pending', data: undefined });
  stop();
});
