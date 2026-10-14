#!/usr/bin/env node
// Starts the whole app on macOS, Linux or Windows: Postgres (Docker), the Django API, the task
// worker and the Vite web app. Run it through ./dev.sh (macOS, Linux) or dev (Windows).
//   dev           set up whatever is missing, then run everything (Ctrl+C stops it all)
//   dev setup     set up only: .env, dependencies, database, migrations, seed data
//   dev manage …  run a Django management command, e.g. dev manage createsuperuser
//   dev stop      stop Postgres (Ctrl+C leaves it running so the next start is quick)
//   dev reset     delete the local database volume and start again from empty
import { spawn, spawnSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { existsSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:net';
import { dirname, join } from 'node:path';
import { createInterface } from 'node:readline/promises';
import { fileURLToPath } from 'node:url';
import { fillEnv, spawnSpec } from './lib.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const BACKEND = join(ROOT, 'backend');
const WINDOWS = process.platform === 'win32';
// Override if something else holds these ports; Vite's /api proxy follows DEV_API_PORT.
const API_PORT = Number(process.env.DEV_API_PORT ?? 8000);
const WEB_PORT = Number(process.env.DEV_WEB_PORT ?? 5173);

const env = { ...process.env, PYTHONUNBUFFERED: '1' };
delete env.VIRTUAL_ENV; // an activated venv from another project confuses uv

const say = (text) => console.log(`\x1b[1;35m▸ ${text}\x1b[0m`);
function die(text) {
  console.error(`\x1b[1;31m✗ ${text}\x1b[0m`);
  process.exit(1);
}

function run(command, args, { cwd = ROOT, quiet = false } = {}) {
  const spec = spawnSpec(command, args);
  const result = spawnSync(spec.command, spec.args, { cwd, env, shell: spec.shell, stdio: quiet ? 'ignore' : 'inherit' });
  return result.status === 0;
}

function must(command, args, options) {
  if (!run(command, args, options)) die(`Failed: ${command} ${args.join(' ')}`);
}

function requireTools() {
  const [major, minor] = process.versions.node.split('.').map(Number);
  if (major < 20 || (major === 20 && minor < 19)) die('Node.js 20.19+ is required: https://nodejs.org/');
  if (!run('docker', ['--version'], { quiet: true })) die('Docker is required: https://docs.docker.com/get-docker/');
  if (!run('docker', ['info'], { quiet: true })) die('Docker is installed but not running. Start Docker Desktop and retry.');
  if (!run('uv', ['--version'], { quiet: true })) {
    die(
      WINDOWS
        ? 'uv is required: powershell -c "irm https://astral.sh/uv/install.ps1 | iex"'
        : 'uv is required: brew install uv (or https://docs.astral.sh/uv/)',
    );
  }
}

function ensureEnv() {
  const file = join(ROOT, '.env');
  if (existsSync(file)) return;
  say('Creating .env with fresh random development keys');
  const key = () => randomBytes(32).toString('base64');
  const values = {
    SECRET_KEY: randomBytes(48).toString('base64url'),
    DB_PASSWORD: randomBytes(24).toString('base64url'),
    DB_ENCRYPTION_KEY: key(),
    DB_BLIND_INDEX_KEY: key(),
    DEV_AUTO_LOGIN_USER: 'rececao',
  };
  writeFileSync(file, fillEnv(readFileSync(join(ROOT, '.env.example'), 'utf8'), values));
}

function installDeps() {
  say('Installing backend dependencies (uv)');
  must('uv', ['sync', '--frozen', '--quiet'], { cwd: BACKEND });
  const marker = join(ROOT, 'node_modules', '.package-lock.json');
  if (!existsSync(marker) || statSync(join(ROOT, 'package-lock.json')).mtimeMs > statSync(marker).mtimeMs) {
    say('Installing frontend dependencies (npm)');
    must('npm', ['ci', '--no-audit', '--no-fund', '--loglevel=error']);
  }
}

const packageScripts = () => JSON.parse(readFileSync(join(ROOT, 'package.json'), 'utf8')).scripts ?? {};

const manageArgs = (args) => ['run', '--frozen', 'python', 'manage.py', ...args];
const manage = (args) => run('uv', manageArgs(args), { cwd: BACKEND });

function setup() {
  requireTools();
  ensureEnv();
  say('Starting Postgres');
  must('docker', ['compose', 'up', '-d', 'db', '--wait'], { quiet: true });
  installDeps();
  if (packageScripts()['api:schema']) {
    say('Generating the API contract and its TypeScript types');
    must('npm', ['run', 'api:schema', '--silent']);
  }
  say('Applying migrations');
  if (!manage(['migrate', '--noinput'])) die('Migrations failed.');
  say('Loading fictional development data');
  if (!manage(['seed_dev'])) die('Seeding failed.');
}

function portFree(port) {
  return new Promise((resolve) => {
    const server = createServer()
      .once('error', () => resolve(false))
      .once('listening', () => server.close(() => resolve(true)))
      .listen(port, '127.0.0.1');
  });
}

function prefixed(name, child) {
  for (const stream of [child.stdout, child.stderr]) {
    stream.setEncoding('utf8'); // decodes characters split across chunks (accents in pt-PT logs)
    let partial = '';
    stream.on('data', (chunk) => {
      const lines = (partial + chunk).split(/\r?\n/);
      partial = lines.pop();
      for (const line of lines) console.log(`[${name}] ${line}`);
    });
  }
}

// Each service gets its own process group (POSIX) or tree (Windows) so stopping never touches
// whatever launched this script, and no grandchild (Django's reloader, esbuild) is left behind.
function stopTree(child) {
  // Even if the service's own process already exited, its group may still hold children.
  if (WINDOWS) {
    if (child.exitCode === null) spawnSync('taskkill', ['/pid', String(child.pid), '/T', '/F'], { stdio: 'ignore' });
  } else {
    try {
      process.kill(-child.pid, 'SIGTERM');
    } catch {
      /* already gone */
    }
  }
}

async function start() {
  for (const port of [API_PORT, WEB_PORT]) {
    if (!(await portFree(port))) die(`Port ${port} is in use. Stop whatever is using it and retry.`);
  }
  const services = [
    ['api', 'uv', manageArgs(['runserver', `127.0.0.1:${API_PORT}`]), BACKEND],
    ['worker', 'uv', manageArgs(['db_worker']), BACKEND],
    ['web', 'npm', ['run', 'dev', '--', '--port', String(WEB_PORT), '--strictPort'], ROOT],
  ].map(([name, command, args, cwd]) => {
    const spec = spawnSpec(command, args);
    const child = spawn(spec.command, spec.args, { cwd, env, shell: spec.shell, detached: !WINDOWS });
    prefixed(name, child);
    return { name, child };
  });

  let stopping = false;
  const stopAll = (code) => {
    if (stopping) return;
    stopping = true;
    say('Stopping');
    for (const { child } of services) stopTree(child);
    process.exit(code);
  };
  // Ctrl+C, a kill, or closing the terminal window (SIGHUP) all stop every service.
  for (const signal of ['SIGINT', 'SIGTERM', 'SIGHUP']) process.on(signal, () => stopAll(0));
  process.on('exit', () => {
    for (const { child } of services) stopTree(child);
  });
  for (const { name, child } of services) {
    child.on('exit', (code) => {
      if (!stopping) {
        console.error(`[${name}] stopped (exit ${code}); stopping the rest.`);
        stopAll(code || 1);
      }
    });
  }
  say(`Web app: http://127.0.0.1:${WEB_PORT}   API: http://127.0.0.1:${API_PORT}/api/health   (Ctrl+C stops everything)`);
}

async function reset() {
  const prompt = createInterface({ input: process.stdin, output: process.stdout });
  const answer = await prompt.question("Delete the local development database? Type 'reset' to confirm: ");
  prompt.close();
  if (answer.trim() !== 'reset') die('Cancelled.');
  ensureEnv();
  must('docker', ['compose', 'down', '-v']);
  setup();
}

const [command = 'up', ...rest] = process.argv.slice(2);
switch (command) {
  case 'up':
    setup();
    await start();
    break;
  case 'setup':
    setup();
    break;
  case 'manage':
    process.exit(manage(rest) ? 0 : 1);
    break;
  case 'stop':
    ensureEnv(); // Compose needs DB_PASSWORD even to stop
    must('docker', ['compose', 'stop', 'db']);
    say('Postgres stopped. Your data is kept; run dev again to start.');
    break;
  case 'reset':
    await reset();
    break;
  default:
    die(`Unknown command '${command}'. Use: dev [up|setup|manage …|stop|reset]`);
}
