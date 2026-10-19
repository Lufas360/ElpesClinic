import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { createServer as createViteServer } from 'vite';

test('development proxy preserves the browser host and Origin for Django CSRF', async () => {
  const backend = createServer((request, response) => {
    response.setHeader('Content-Type', 'application/json');
    response.end(JSON.stringify({ host: request.headers.host, origin: request.headers.origin }));
  });
  await new Promise((done) => backend.listen(0, '127.0.0.1', done));
  const previousPort = process.env.DEV_API_PORT;
  process.env.DEV_API_PORT = String(backend.address().port);
  let vite;
  try {
    vite = await createViteServer({ server: { host: '127.0.0.1', port: 0 }, logLevel: 'silent' });
    await vite.listen();
    const origin = `http://127.0.0.1:${vite.httpServer.address().port}`;
    const response = await fetch(`${origin}/api/v1/appointments`, {
      method: 'POST', headers: { Origin: origin }, body: '{}',
    });
    assert.deepEqual(await response.json(), { host: new URL(origin).host, origin });
    const foreign = 'https://untrusted.example';
    const rejected = await fetch(`${origin}/api/v1/appointments`, {
      method: 'POST', headers: { Origin: foreign }, body: '{}',
    });
    assert.equal((await rejected.json()).origin, foreign, 'do not disguise cross-origin requests');
  } finally {
    await vite?.close();
    await new Promise((done) => backend.close(done));
    if (previousPort === undefined) delete process.env.DEV_API_PORT;
    else process.env.DEV_API_PORT = previousPort;
  }
});
