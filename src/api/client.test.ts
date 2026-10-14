import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, api, unwrap } from './client';

function stubFetch(status: number, body: unknown) {
  const fetchMock = vi.fn<(request: Request) => Promise<Response>>(
    async () => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }),
  );
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

describe('api client', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    document.cookie = 'csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT';
  });

  it('returns data on success', async () => {
    stubFetch(200, { id: '1', username: 'rececao', display_name: 'Equipa Receção', role: 'STAFF' });

    await expect(unwrap(api.GET('/api/v1/me'))).resolves.toMatchObject({ username: 'rececao' });
  });

  it('turns the shared error format into an ApiError', async () => {
    stubFetch(401, { error: { code: 'not_authenticated', message: 'Inicie sessão para continuar.', details: {} } });

    const error = await unwrap(api.GET('/api/v1/me')).catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 401, code: 'not_authenticated', message: 'Inicie sessão para continuar.' });
  });

  it('sends the CSRF token on writes but not on reads', async () => {
    document.cookie = 'csrftoken=token-123';
    const fetchMock = stubFetch(200, {});

    // Any path works for the header check; writes are typed per endpoint once they exist.
    await (api as unknown as { POST: (path: string) => Promise<unknown> }).POST('/api/v1/me');
    await api.GET('/api/v1/me');

    const [write, read] = fetchMock.mock.calls.map(([request]) => request);
    expect(write.headers.get('X-CSRFToken')).toBe('token-123');
    expect(read.headers.get('X-CSRFToken')).toBeNull();
  });
});
