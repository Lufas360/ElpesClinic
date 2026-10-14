// The only way the web app talks to the backend (R-ARCH-API). Types come from
// src/api/schema.d.ts, generated from backend/openapi.json by `npm run api:schema`.
import createClient, { type Middleware } from 'openapi-fetch';
import type { components, paths } from './schema';

export type Schemas = components['schemas'];

/** The backend's one error format: {"error": {"code", "message", "details"}}. */
export type ApiErrorBody = {
  error: { code: string; message: string; details: Record<string, unknown> | unknown[] };
};

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: ApiErrorBody['error']['details'] = {},
  ) {
    super(message);
  }
}

const unsafeMethods = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);

function csrfToken(): string | undefined {
  return document.cookie
    .split('; ')
    .find((cookie) => cookie.startsWith('csrftoken='))
    ?.slice('csrftoken='.length);
}

// Django sessions: send the cookie and echo the CSRF token on writes.
const csrf: Middleware = {
  onRequest({ request }) {
    const token = csrfToken();
    if (unsafeMethods.has(request.method) && token) request.headers.set('X-CSRFToken', token);
    return request;
  },
};

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  credentials: 'same-origin',
  // Look fetch up per call so tests and future interceptors can replace it.
  fetch: (request) => globalThis.fetch(request),
});
api.use(csrf);

/** Unwraps an openapi-fetch result: returns the data or throws an ApiError. */
export async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await call;
  if (response.ok && data !== undefined) return data;
  const body = (error as ApiErrorBody | undefined)?.error;
  throw new ApiError(
    response.status,
    body?.code ?? 'network_error',
    body?.message ?? 'Não foi possível contactar o servidor.',
    body?.details,
  );
}
