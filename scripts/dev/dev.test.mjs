import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { createServer } from 'node:net';
import { join } from 'node:path';
import { test } from 'node:test';
import { setTimeout as sleep } from 'node:timers/promises';
import { stubProject } from './stubs.mjs';

const posixOnly = { skip: process.platform === 'win32' && 'stub executables are POSIX shell scripts' };

function project() {
  return stubProject(
    {
      '.env.example': 'APP_ENV=development\nSECRET_KEY=\nDB_PASSWORD=\nDB_ENCRYPTION_KEY=\nDB_BLIND_INDEX_KEY=\nDEV_AUTO_LOGIN_USER=\n',
      'package.json': '{"scripts": {"dev": "vite"}}',
      'package-lock.json': '{}',
      'node_modules/.package-lock.json': '{}',
      'backend/manage.py': '',
    },
    ['dev.mjs'],
  );
}

test('setup creates .env, starts Postgres, installs, migrates and seeds', posixOnly, () => {
  const app = project();

  const result = app.run('dev.mjs', ['setup']);

  assert.equal(result.status, 0, result.stderr);
  const env = app.read('.env');
  for (const key of ['SECRET_KEY', 'DB_PASSWORD', 'DB_ENCRYPTION_KEY', 'DB_BLIND_INDEX_KEY']) {
    assert.match(env, new RegExp(`^${key}=\\S{16,}$`, 'm'));
  }
  assert.match(env, /^DEV_AUTO_LOGIN_USER=rececao$/m);
  assert.ok(Buffer.from(env.match(/^DB_ENCRYPTION_KEY=(.*)$/m)[1], 'base64').length === 32);
  const steps = result.calls.filter((call) => !/--version|^docker info/.test(call));
  assert.deepEqual(steps, [
    'docker compose up -d db --wait',
    'uv sync --frozen --quiet',
    'uv run --frozen python manage.py migrate --noinput',
    'uv run --frozen python manage.py seed_dev',
  ]);
});

test('a second setup keeps the existing .env', posixOnly, () => {
  const app = project();
  app.run('dev.mjs', ['setup']);
  const first = app.read('.env');

  app.run('dev.mjs', ['setup']);

  assert.equal(app.read('.env'), first);
});

test('a failing step stops setup with a non-zero exit', posixOnly, () => {
  const result = project().run('dev.mjs', ['setup'], { fail: 'migrate' });

  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /Migrations failed/);
  assert.ok(!result.calls.some((call) => call.includes('seed_dev')));
});

test('missing Docker is reported before anything runs', posixOnly, () => {
  const result = project().run('dev.mjs', ['setup'], { fail: 'info' });

  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /Docker is installed but not running/);
});

test('stop only stops the database container', posixOnly, () => {
  const result = project().run('dev.mjs', ['stop']);

  assert.equal(result.status, 0);
  assert.deepEqual(result.calls, ['docker compose stop db']);
});

test('reset asks first and does nothing unless confirmed', posixOnly, () => {
  const result = project().run('dev.mjs', ['reset'], { input: 'no\n' });

  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /Cancelled/);
  assert.deepEqual(result.calls, []);
});

test('stop works before the first setup, creating .env first', posixOnly, () => {
  const app = project();

  assert.equal(app.run('dev.mjs', ['stop']).status, 0);
  assert.match(app.read('.env'), /^DB_PASSWORD=\S+$/m);
});

test('unknown commands are refused', posixOnly, () => {
  assert.match(project().run('dev.mjs', ['deploy']).stderr, /Unknown command 'deploy'/);
});


const freePort = () =>
  new Promise((resolve) => {
    const server = createServer().listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });

const alive = (pid) => {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
};

async function startUp(app, extraEnv = {}) {
  app.run('dev.mjs', ['setup']);
  app.resetLog();
  const env = {
    ...process.env,
    PATH: `${join(app.root, '.bin')}:${process.env.PATH}`,
    STUB_LOG: join(app.root, 'calls.log'),
    DEV_API_PORT: String(await freePort()),
    DEV_WEB_PORT: String(await freePort()),
    ...extraEnv,
  };
  const dev = spawn(process.execPath, [join(app.root, 'scripts', 'dev', 'dev.mjs')], { cwd: app.root, env });
  let running = true;
  const exited = new Promise((resolve) => dev.once('exit', resolve)).finally(() => (running = false));
  let stderr = '';
  dev.stderr.on('data', (chunk) => (stderr += chunk));
  const pidsFile = join(app.root, 'calls.log.pids');
  for (let i = 0; i < 100 && running && !(existsSync(pidsFile) && readFileSync(pidsFile, 'utf8').trim().split('\n').length === 3); i++) {
    await sleep(100);
  }
  const pids = existsSync(pidsFile) ? readFileSync(pidsFile, 'utf8').trim().split(/\s+/).map(Number) : [];
  return { dev, pids, exited, stderr: () => stderr };
}

test('a service that dies takes the others down too, children included', posixOnly, async () => {
  const app = project();
  const { pids, exited, stderr } = await startUp(app, { STUB_CRASH: 'db_worker' });

  const code = await exited;
  await sleep(300);

  try {
    assert.notEqual(code, 0);
    assert.match(stderr(), /\[worker\] stopped \(exit 7\); stopping the rest/);
    assert.ok(pids.length >= 2, 'at least the crashed worker and its child started');
    assert.deepEqual(pids.filter(alive), [], 'every started service and child is gone');
  } finally {
    for (const pid of pids.filter(alive)) process.kill(pid, 'SIGKILL');
  }
});

for (const signal of ['SIGINT', 'SIGHUP']) {
  test(`up runs the API, worker and web, and ${signal} stops them all but not Postgres`, posixOnly, async () => {
    const app = project();
    const { dev, pids, exited } = await startUp(app);
    try {
      assert.equal(pids.length, 6, 'three services, each with a child process');
      assert.ok(pids.every(alive));

      dev.kill(signal);
      await exited;
      await sleep(300);

      assert.deepEqual(pids.filter(alive), [], 'no service or child survives');
      const calls = readFileSync(join(app.root, 'calls.log'), 'utf8');
      assert.match(calls, /runserver 127\.0\.0\.1:\d+/);
      assert.match(calls, /db_worker/);
      assert.match(calls, /npm run dev -- --port \d+ --strictPort/);
      assert.doesNotMatch(calls, /compose stop/);
    } finally {
      for (const pid of pids.filter(alive)) process.kill(pid, 'SIGKILL');
    }
  });
}
