import assert from 'node:assert/strict';
import { test } from 'node:test';
import { fillEnv, quoteForCmd, spawnSpec } from './lib.mjs';

test('plain arguments are not quoted for cmd', () => {
  assert.equal(quoteForCmd('runserver'), 'runserver');
  assert.equal(quoteForCmd('127.0.0.1:8000'), '127.0.0.1:8000');
  assert.equal(quoteForCmd('C:\\Users\\ana\\openapi.json'), 'C:\\Users\\ana\\openapi.json');
});

test('arguments with spaces or metacharacters stay one argument for cmd', () => {
  assert.equal(quoteForCmd('C:\\Users\\Ana Maria\\x.json'), '"C:\\Users\\Ana Maria\\x.json"');
  assert.equal(quoteForCmd('a&b'), '"a&b"');
  assert.equal(quoteForCmd('say "hi"'), '"say \\"hi\\""');
  assert.equal(quoteForCmd('ends\\'), 'ends\\');
  assert.equal(quoteForCmd('dir with space\\'), '"dir with space\\\\"');
});

test('executables never go through a shell', () => {
  for (const platform of ['win32', 'darwin', 'linux']) {
    assert.deepEqual(spawnSpec('uv', ['run', 'a b'], platform), { command: 'uv', args: ['run', 'a b'], shell: false });
  }
  assert.deepEqual(spawnSpec('npm', ['ci'], 'darwin'), { command: 'npm', args: ['ci'], shell: false });
});

test('npm and npx shims on Windows get a quoted command line', () => {
  const spec = spawnSpec('npx', ['openapi-typescript', 'C:\\Temp Dir\\o.json', '-o', 'x.d.ts'], 'win32');
  assert.equal(spec.shell, true);
  assert.deepEqual(spec.args, []);
  assert.equal(spec.command, 'npx openapi-typescript "C:\\Temp Dir\\o.json" -o x.d.ts');
});

test('fillEnv fills only empty known keys and normalizes line endings', () => {
  const template = 'APP_ENV=development\r\nSECRET_KEY=\r\nDB_PASSWORD=\r\n# DEV_AUTO_LOGIN_USER=\r\nOTHER=\r\n';
  const filled = fillEnv(template, { SECRET_KEY: 's', DB_PASSWORD: 'p' });
  assert.equal(filled, 'APP_ENV=development\nSECRET_KEY=s\nDB_PASSWORD=p\n# DEV_AUTO_LOGIN_USER=\nOTHER=\n');
});
