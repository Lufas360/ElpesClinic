import { act, waitFor } from '@testing-library/react';
import { expect, vi } from 'vitest';

type Call = { key: string; body: unknown; query: Record<string, string> };
type Answer = object | ((call: Call) => object | Promise<object>);

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

/** An error in the API's one format. */
export function failure(status: number, code: string, message: string, details: object = {}) {
  return json({ error: { code, message, details } }, status);
}

/** A page of a list; `more` says that another page follows. */
export function pageOf(results: object[], { count = results.length, more = false, previous = false } = {}) {
  return { count, next: more ? 'http://test/next' : null, previous: previous ? 'http://test/previous' : null, results };
}

/** Answers `fetch` by "METHOD /path" below /api/v1 and records every call. Change `answers` at any
 * time; a call without an answer is a 404. */
export function fakeApi(answers: Record<string, Answer>) {
  const calls: Call[] = [];
  vi.stubGlobal('fetch', vi.fn(async (request: Request) => {
    const url = new URL(request.url);
    const text = await request.text();
    const call = {
      key: `${request.method} ${url.pathname.replace('/api/v1', '')}`,
      body: text ? JSON.parse(text) : undefined,
      query: Object.fromEntries(url.searchParams),
    };
    calls.push(call);
    const answer = answers[call.key];
    const body = typeof answer === 'function' ? await answer(call) : answer;
    if (!body) return failure(404, 'not_found', `Sem resposta para ${call.key}`);
    return body instanceof Response ? body.clone() : json(body);
  }));
  return { answers, calls, to: (key: string) => calls.filter((call) => call.key === key) };
}

/** An answer that the test gives when it wants to: what to answer with, and how to give it, which
 * waits until the app has asked. */
export function later() {
  let asked: ((answer: object) => void) | undefined;
  async function give(answer: object) {
    await waitFor(() => expect(asked).toBeDefined());
    const reply = asked!;
    asked = undefined; // the next one is for the next time it asks
    await act(async () => reply(answer));
  }
  return [() => new Promise<object>((resolve) => { asked = resolve; }), give] as const;
}

/** jsdom has no modal dialogs. As in browsers, what is inside a closed one loses the focus. */
export function fakeDialogs() {
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute('open');
    if (this.contains(document.activeElement)) (document.activeElement as HTMLElement).blur();
  };
}
