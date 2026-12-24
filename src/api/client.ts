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

const writeListeners = new Set<() => void>();

/** Calls `listener` after every write, also when it was refused or its answer was lost: by then
 * what is on screen may be old. Returns how to stop. */
export function onWrite(listener: () => void) {
  writeListeners.add(listener);
  return () => { writeListeners.delete(listener); };
}

function announce(request: Request) {
  if (unsafeMethods.has(request.method)) writeListeners.forEach((listener) => listener());
}

const announceWrites: Middleware = {
  onResponse({ request }) { announce(request); },
  onError({ request }) { announce(request); },
};

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  credentials: 'same-origin',
  // Look fetch up per call so tests and future interceptors can replace it.
  fetch: (request) => globalThis.fetch(request),
});
api.use(csrf, announceWrites);

const endListeners = new Set<(refusal: ApiError) => void>();

/** Calls `listener` with every answer that says that nobody is signed in any more. Returns how to stop. */
export function onSessionEnd(listener: (refusal: ApiError) => void) {
  endListeners.add(listener);
  return () => { endListeners.delete(listener); };
}

/** Unwraps an openapi-fetch result: returns the data or throws an ApiError. */
export async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await call;
  if (response.ok && data !== undefined) return data;
  const body = (error as ApiErrorBody | undefined)?.error;
  const refusal = new ApiError(
    response.status,
    body?.code ?? 'network_error',
    body?.message ?? 'Não foi possível contactar o servidor.',
    body?.details,
  );
  if (response.status === 401) endListeners.forEach((listener) => listener(refusal));
  throw refusal;
}

/** Whether a write that failed may still have happened: only a clear refusal says that it did not. */
export function mayHaveHappened(error: unknown) {
  return !(error instanceof ApiError && error.status >= 400 && error.status < 500 && error.status !== 408);
}

/** Whether the signed-in user may no longer see what was asked for: the session ended, or access
 * was taken away. */
export const mayNotSee = (error: unknown): error is ApiError =>
  error instanceof ApiError && (error.status === 401 || error.status === 403);

/** What is wrong with each field, from a refusal that names them. */
export function fieldErrors(error: unknown): Map<string, string> {
  if (!(error instanceof ApiError)) return new Map();
  return new Map(Object.entries(error.details).flatMap(([field, messages]) =>
    Array.isArray(messages) && typeof messages[0] === 'string' ? [[field, messages[0]] as const] : []));
}
