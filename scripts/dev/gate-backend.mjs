#!/usr/bin/env node
// Backend half of `npm run gate` (G1), on any OS: lint, format, Django checks, migration drift,
// tests and the generated API contract. Locally it starts the Docker Postgres; CI provides its own.
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSpec } from './lib.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const BACKEND = join(ROOT, 'backend');
const env = { ...process.env };
delete env.VIRTUAL_ENV;

function step(command, args, cwd = BACKEND) {
  const spec = spawnSpec(command, args);
  const result = spawnSync(spec.command, spec.args, { cwd, env, shell: spec.shell, stdio: 'inherit' });
  if (result.status !== 0) process.exit(result.status ?? 1);
}

if (!process.env.CI) {
  if (!existsSync(join(ROOT, '.env'))) {
    console.error('No .env yet: run ./dev.sh setup (Windows: dev setup) first.');
    process.exit(1);
  }
  step('docker', ['compose', 'up', '-d', 'db', '--wait'], ROOT);
}

const manage = (...args) => ['run', '--frozen', 'python', 'manage.py', ...args];
step('uv', ['sync', '--frozen', '--quiet']);
step('uv', ['run', '--frozen', 'ruff', 'check', '.']);
step('uv', ['run', '--frozen', 'ruff', 'format', '--check', '.']);
step('uv', manage('check', '--fail-level', 'WARNING'));
step('uv', manage('makemigrations', '--check', '--dry-run'));
step('uv', ['run', '--frozen', 'python', '-m', 'pytest', '-q']);

// Regenerate and validate the API contract (warnings fail) when the project has one (R-ARCH-API).
const scripts = JSON.parse(readFileSync(join(ROOT, 'package.json'), 'utf8')).scripts ?? {};
if (scripts['api:schema']) step('npm', ['run', 'api:schema'], ROOT);
