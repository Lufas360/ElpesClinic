import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { stubProject } from './stubs.mjs';

const posixOnly = { skip: process.platform === 'win32' && 'stub executables are POSIX shell scripts' };

function project({ apiSchema = false } = {}) {
  const scripts = apiSchema ? { 'api:schema': 'generate' } : {};
  return stubProject({ '.env': 'X=1\n', 'package.json': JSON.stringify({ scripts }), 'backend/manage.py': '' }, [
    'gate-backend.mjs',
  ]);
}

const CHECKS = [
  'uv sync --frozen --quiet',
  'uv run --frozen ruff check .',
  'uv run --frozen ruff format --check .',
  'uv run --frozen python manage.py check --fail-level WARNING',
  'uv run --frozen python manage.py makemigrations --check --dry-run',
  'uv run --frozen python -m pytest -q',
];

test('runs every backend check in order against the local database', posixOnly, () => {
  const result = project().run('gate-backend.mjs');

  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(result.calls, ['docker compose up -d db --wait', ...CHECKS]);
});

test('regenerates and validates the API contract when the project has one', posixOnly, () => {
  const result = project({ apiSchema: true }).run('gate-backend.mjs');

  assert.equal(result.calls.at(-1), 'npm run api:schema');
});

test('in CI it uses the provided database instead of Docker', posixOnly, () => {
  const result = project().run('gate-backend.mjs', [], { env: { CI: 'true' } });

  assert.deepEqual(result.calls, CHECKS);
});

for (const failing of ['ruff check', 'makemigrations', 'pytest']) {
  test(`a failing ${failing} fails the gate and stops it`, posixOnly, () => {
    const result = project({ apiSchema: true }).run('gate-backend.mjs', [], { fail: failing });

    assert.notEqual(result.status, 0);
    assert.ok(result.calls.at(-1).includes(failing));
    assert.ok(!result.calls.includes('npm run api:schema'));
  });
}

test('without .env it explains how to set up', posixOnly, () => {
  const app = stubProject({ 'package.json': '{}', 'backend/manage.py': '' }, ['gate-backend.mjs']);

  const result = app.run('gate-backend.mjs');

  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /run \.\/dev\.sh setup/);
  assert.deepEqual(result.calls, []);
});

test('npm run gate runs the web checks, the script tests and this backend gate', () => {
  const { scripts } = JSON.parse(readFileSync(new URL('../../package.json', import.meta.url), 'utf8'));

  assert.equal(scripts.gate, 'npm run gate:web && npm run gate:api');
  assert.match(scripts['gate:web'], /npm run test:scripts/);
  assert.equal(scripts['gate:api'], 'node scripts/dev/gate-backend.mjs');
});
