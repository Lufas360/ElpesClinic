import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { chmodSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import {
  nextSlot,
  parseEnvFile,
  renderUpstreamConfig,
  validateStagingEnv,
  verifyCdWorkflowPolicy,
  verifyComposeIsolation,
  verifyNginxEdgePolicy,
  verifySlotWebPolicy,
} from './blue-green.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const POSIX = process.platform !== 'win32';
const POSIX_SKIP = POSIX ? false : 'POSIX shell stub execution runs on Linux CI / macOS';

const KEY_A = Buffer.alloc(32, 0x41).toString('base64');
const KEY_B = Buffer.alloc(32, 0x42).toString('base64');

function validEnvVars(overrides = {}) {
  return {
    APP_ENV: 'production',
    DEBUG: 'false',
    SECRET_KEY: 'fictional-random-secret-key-at-least-32-chars-long',
    ALLOWED_HOSTS: 'staging.elpes.example.invalid',
    CSRF_TRUSTED_ORIGINS: 'https://staging.elpes.example.invalid',
    NUM_PROXIES: '1',
    DB_NAME: 'elpes_staging',
    DB_USER: 'elpes_staging',
    DB_PASSWORD: 'fictional-db-password-strong',
    DB_HOST: 'db',
    DB_PORT: '5432',
    DB_ENCRYPTION_KEY: KEY_A,
    DB_BLIND_INDEX_KEY: KEY_B,
    INTEGRATIONS: 'live',
    DEV_AUTO_LOGIN_USER: '',
    ELPES_SERVER_NAME: 'staging.elpes.example.invalid',
    ...overrides,
  };
}

function serializeEnv(vars) {
  return `${Object.entries(vars)
    .map(([k, v]) => `${k}=${v}`)
    .join('\n')}\n`;
}

test('nextSlot alternates blue and green and defaults initial deploy to blue', () => {
  assert.equal(nextSlot(''), 'blue');
  assert.equal(nextSlot(undefined), 'blue');
  assert.equal(nextSlot('blue'), 'green');
  assert.equal(nextSlot('green'), 'blue');
  assert.throws(() => nextSlot('yellow'), /Invalid active slot/);
});

test('renderUpstreamConfig substitutes valid slots and rejects invalid names', () => {
  const template = readFileSync(join(ROOT, 'deploy/nginx/upstream.conf.template'), 'utf8');
  assert.match(renderUpstreamConfig(template, 'blue'), /http:\/\/web-blue:8080;/);
  assert.match(renderUpstreamConfig(template, 'green'), /http:\/\/web-green:8080;/);
  assert.throws(() => renderUpstreamConfig(template, 'blue; evil'), /Invalid slot name/);
});

test('validateStagingEnv accepts valid production-parity config and rejects every misconfiguration without leaking secrets', () => {
  assert.deepEqual(validateStagingEnv(validEnvVars()), []);

  const badCases = [
    [{ APP_ENV: 'staging' }, /APP_ENV must be 'production'/],
    [{ APP_ENV: 'development' }, /APP_ENV must be 'production'/],
    [{ DEBUG: 'true' }, /DEBUG must be 'false'/],
    [{ INTEGRATIONS: 'fake' }, /INTEGRATIONS must be 'live'/],
    [{ DEV_AUTO_LOGIN_USER: 'rececao' }, /DEV_AUTO_LOGIN_USER must be empty/],
    [{ SECRET_KEY: 'changeme-not-a-real-secret-key-at-all' }, /SECRET_KEY/],
    [{ DB_PASSWORD: 'short' }, /DB_PASSWORD/],
    [{ DB_ENCRYPTION_KEY: 'not-base64!' }, /DB_ENCRYPTION_KEY/],
    [{ DB_ENCRYPTION_KEY: KEY_A, DB_BLIND_INDEX_KEY: KEY_A }, /must differ/],
    [{ NUM_PROXIES: '0' }, /NUM_PROXIES/],
    [{ ALLOWED_HOSTS: '*' }, /wildcard/],
    [{ ALLOWED_HOSTS: 'other.example.invalid' }, /ELPES_SERVER_NAME must be included/],
    [{ ELPES_SERVER_NAME: 'bad;host' }, /hostname characters/],
    [{ CSRF_TRUSTED_ORIGINS: 'http://staging.elpes.example.invalid' }, /https:\/\//],
  ];

  for (const [override, pattern] of badCases) {
    const vars = validEnvVars(override);
    const errors = validateStagingEnv(vars);
    assert.ok(errors.some((e) => pattern.test(e)), `Expected ${pattern} for ${JSON.stringify(override)}, got ${errors}`);
    const joined = errors.join('\n');
    assert.ok(!joined.includes(vars.SECRET_KEY), 'SECRET_KEY must never leak in validation errors');
    assert.ok(!joined.includes(vars.DB_PASSWORD), 'DB_PASSWORD must never leak in validation errors');
  }

  assert.deepEqual(
    validateStagingEnv(
      validEnvVars({ CSRF_TRUSTED_ORIGINS: 'http://staging.elpes.example.invalid:18088' }),
      { allowLocalHttp: true },
    ),
    [],
  );
});

test('parseEnvFile parses quotes, comments, and rejects malformed lines', () => {
  const parsed = parseEnvFile('# comment\n\nKEY_A="hello"\nKEY_B=\'world\'\nKEY_C=plain\n');
  assert.deepEqual(parsed, { KEY_A: 'hello', KEY_B: 'world', KEY_C: 'plain' });
  assert.throws(() => parseEnvFile('NOT AN ASSIGNMENT'), /Malformed assignment on line 1/);
});

test('repository Nginx templates satisfy TLS 1.3, HSTS, anti-spoofing and RGPD log rules', () => {
  const edge = readFileSync(join(ROOT, 'deploy/nginx/edge.conf.template'), 'utf8');
  const slot = readFileSync(join(ROOT, 'deploy/nginx/slot-web.conf.template'), 'utf8');
  assert.deepEqual(verifyNginxEdgePolicy(edge), []);
  assert.deepEqual(verifySlotWebPolicy(slot), []);

  // Verify the policy checks themselves catch regressions off the happy path.
  assert.ok(verifyNginxEdgePolicy(edge.replaceAll('TLSv1.3;', 'TLSv1.2 TLSv1.3;')).length > 0);
  assert.ok(verifyNginxEdgePolicy(edge.replaceAll('$uri', '$request')).length > 0);
  assert.ok(verifySlotWebPolicy(slot.replaceAll('$uri', '$args')).length > 0);
});

test('repository Dockerfiles, compose topology, .dockerignore, staging env example, and CD workflow satisfy security policies', () => {
  const infra = readFileSync(join(ROOT, 'deploy/compose.infra.yml'), 'utf8');
  const slot = readFileSync(join(ROOT, 'deploy/compose.slot.yml'), 'utf8');
  const cd = readFileSync(join(ROOT, '.github/workflows/cd-staging.yml'), 'utf8');
  const opsVerify = readFileSync(join(ROOT, '.github/workflows/ops-verify.yml'), 'utf8');
  const apiDocker = readFileSync(join(ROOT, 'deploy/docker/api.Dockerfile'), 'utf8');
  const apiDockerActive = apiDocker
    .split(/\r?\n/)
    .filter((line) => !/^\s*#/.test(line))
    .join('\n');
  const webDocker = readFileSync(join(ROOT, 'deploy/docker/web.Dockerfile'), 'utf8');
  const dockerignore = readFileSync(join(ROOT, '.dockerignore'), 'utf8');
  const envExample = parseEnvFile(readFileSync(join(ROOT, 'deploy/staging.env.example'), 'utf8'));

  assert.deepEqual(verifyComposeIsolation(infra, slot), []);
  assert.deepEqual(verifyCdWorkflowPolicy(cd), []);
  assert.ok(verifyCdWorkflowPolicy(cd.replace('StrictHostKeyChecking=yes', 'StrictHostKeyChecking=no')).length > 0);
  assert.ok(verifyComposeIsolation(infra.replace('db:', 'db:\n    ports: ["5432:5432"]'), slot).length > 0);
  assert.match(opsVerify, /smoke-blue-green-local\.sh/);
  assert.match(apiDockerActive, /USER elpes/);
  assert.match(apiDockerActive, /%\(U\)s/);
  assert.ok(!apiDockerActive.includes('%(q)s'), 'Gunicorn access log must omit query strings');
  assert.match(webDocker, /nginx-unprivileged/);
  assert.match(webDocker, /openapi-typescript/);
  for (const excluded of ['.env', '.git', '.gates', 'node_modules', 'backend/.venv']) {
    assert.ok(dockerignore.includes(excluded), `.dockerignore must exclude ${excluded}`);
  }
  for (const secretKey of ['SECRET_KEY', 'DB_PASSWORD', 'DB_ENCRYPTION_KEY', 'DB_BLIND_INDEX_KEY', 'META_APP_SECRET']) {
    assert.equal(envExample[secretKey], '', `deploy/staging.env.example must keep ${secretKey} empty`);
  }
});

test('deploy shell scripts keep LF line endings and strict bash mode', () => {
  for (const name of ['validate-env.sh', 'deploy-blue-green.sh', 'rollback.sh', 'bootstrap-host.sh', 'smoke-blue-green-local.sh']) {
    const content = readFileSync(join(ROOT, 'deploy/scripts', name), 'utf8');
    assert.ok(!content.includes('\r'), `${name} must use LF line endings`);
    assert.match(content, /^#!\/usr\/bin\/env bash\n/);
    assert.match(content, /set -euo pipefail/);
  }
});

function createStubHarness(extraEnv = {}) {
  const dir = mkdtempSync(join(tmpdir(), 'elpes-bg-'));
  const binDir = join(dir, 'bin');
  const stateDir = join(dir, 'state');
  const logFile = join(dir, 'calls.log');
  const envFile = join(dir, 'staging.env');
  spawnSync('mkdir', ['-p', binDir, stateDir]);
  writeFileSync(envFile, serializeEnv(validEnvVars()), { mode: 0o600 });

  const dockerStub = `#!/usr/bin/env bash
set -euo pipefail
echo "docker $*" >> "${logFile}"
case "$*" in
  *"ps -q --status running proxy"*)
    if [[ -f "${stateDir}/proxy-running" ]]; then echo "proxy-id"; fi
    exit 0
    ;;
  *"up -d proxy"*)
    touch "${stateDir}/proxy-running"
    exit 0
    ;;
  *"exec -T -e HEALTH_HOST="*web*api/health*)
    if [[ "\${FAIL_SLOT_HEALTH:-0}" == "1" ]]; then exit 1; fi
    echo '{"status": "ok", "database": "ok"}'
    exit 0
    ;;
  *"exec -T -e HEALTH_HOST="*web*8080/*)
    echo "X-Elpes-Slot: \${ELPES_SLOT:-blue}"
    exit 0
    ;;
  *"exec -T proxy nginx -t"*)
    if [[ "\${FAIL_NGINX_TEST:-0}" == "1" ]]; then exit 1; fi
    exit 0
    ;;
  *"exec -T proxy nginx -s reload"*)
    cp -f "${stateDir}/upstreams/active.conf" "${stateDir}/loaded-upstream.conf"
    exit 0
    ;;
esac
exit 0
`;
  const curlStub = `#!/usr/bin/env bash
set -euo pipefail
echo "curl $*" >> "${logFile}"
headers=""
body=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    -D) headers="$2"; shift 2 ;;
    -o) body="$2"; shift 2 ;;
    *) shift ;;
  esac
done
if [[ "\${FAIL_EDGE_HEALTH:-0}" == "1" ]]; then
  printf 'HTTP/1.1 502 Bad Gateway\\r\\n' > "$headers"
  printf '{}' > "$body"
  printf '502'
  exit 0
fi
slot="blue"
if [[ -f "${stateDir}/upstreams/active.conf" ]] && grep -q "web-green" "${stateDir}/upstreams/active.conf"; then
  slot="green"
fi
printf 'HTTP/1.1 200 OK\\r\\nX-Elpes-Slot: %s\\r\\n' "$slot" > "$headers"
printf '{"status": "ok", "database": "ok"}' > "$body"
printf '200'
`;
  writeFileSync(join(binDir, 'docker'), dockerStub);
  writeFileSync(join(binDir, 'curl'), curlStub);
  chmodSync(join(binDir, 'docker'), 0o755);
  chmodSync(join(binDir, 'curl'), 0o755);

  const env = {
    ...process.env,
    PATH: `${binDir}:${process.env.PATH}`,
    ELPES_HEALTH_TIMEOUT: '2',
    ...extraEnv,
  };
  return {
    dir,
    stateDir,
    envFile,
    logFile,
    env,
    cleanup: () => rmSync(dir, { recursive: true, force: true }),
    run: (script, args = [], overrideEnv = {}) =>
      spawnSync('bash', [join(ROOT, 'deploy/scripts', script), ...args], {
        env: { ...env, ...overrideEnv },
        encoding: 'utf8',
      }),
  };
}

test('validate-env.sh enforces production parity and rejects invalid envs on POSIX', { skip: POSIX_SKIP }, () => {
  const h = createStubHarness();
  try {
    assert.equal(h.run('validate-env.sh', [h.envFile]).status, 0);

    const badFile = join(h.dir, 'bad.env');
    writeFileSync(badFile, serializeEnv(validEnvVars({ APP_ENV: 'staging', DEBUG: 'true', DB_BLIND_INDEX_KEY: KEY_A })));
    const res = h.run('validate-env.sh', [badFile]);
    assert.notEqual(res.status, 0);
    assert.match(res.stderr, /APP_ENV must be 'production'/);
    assert.match(res.stderr, /DEBUG must be 'false'/);
    assert.match(res.stderr, /must differ/);
    assert.ok(!res.stderr.includes(KEY_A));
  } finally {
    h.cleanup();
  }
});

test('deploy-blue-green.sh executes blue -> green cutover and rollback.sh switches back cleanly', { skip: POSIX_SKIP }, () => {
  const h = createStubHarness();
  try {
    const first = h.run('deploy-blue-green.sh', [
      '--env-file', h.envFile,
      '--state-dir', h.stateDir,
      '--api-image', 'ghcr.io/o/r-api:1111111',
      '--web-image', 'ghcr.io/o/r-web:1111111',
      '--skip-pull',
    ]);
    assert.equal(first.status, 0, first.stderr);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-blue:8080/);
    const rel1 = parseEnvFile(readFileSync(join(h.stateDir, 'release.env'), 'utf8'));
    assert.equal(rel1.ACTIVE_SLOT, 'blue');
    assert.equal(rel1.PREVIOUS_SLOT, '');

    // Second deploy moves to green and hands off single worker.
    writeFileSync(join(h.stateDir, 'proxy-running'), '1');
    const second = h.run('deploy-blue-green.sh', [
      '--env-file', h.envFile,
      '--state-dir', h.stateDir,
      '--api-image', 'ghcr.io/o/r-api:2222222',
      '--web-image', 'ghcr.io/o/r-web:2222222',
      '--skip-pull',
    ]);
    assert.equal(second.status, 0, second.stderr);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-green:8080/);
    const rel2 = parseEnvFile(readFileSync(join(h.stateDir, 'release.env'), 'utf8'));
    assert.equal(rel2.ACTIVE_SLOT, 'green');
    assert.equal(rel2.PREVIOUS_SLOT, 'blue');
    const calls = readFileSync(h.logFile, 'utf8');
    assert.match(calls, /migrate --noinput/);
    assert.match(calls, /-p elpes-staging-blue --profile worker stop worker/);
    assert.match(calls, /-p elpes-staging-green --profile worker up -d --force-recreate worker/);

    // Explicit rollback switches back to blue.
    const rb = h.run('rollback.sh', ['--env-file', h.envFile, '--state-dir', h.stateDir]);
    assert.equal(rb.status, 0, rb.stderr);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-blue:8080/);
    const rel3 = parseEnvFile(readFileSync(join(h.stateDir, 'release.env'), 'utf8'));
    assert.equal(rel3.ACTIVE_SLOT, 'blue');
    assert.equal(rel3.PREVIOUS_SLOT, 'green');
  } finally {
    h.cleanup();
  }
});

test('deploy-blue-green.sh aborts on slot failure before cutover and auto-rolls back on edge failure', { skip: POSIX_SKIP }, () => {
  const h = createStubHarness();
  try {
    // Seed active blue deployment.
    assert.equal(
      h.run('deploy-blue-green.sh', [
        '--env-file', h.envFile,
        '--state-dir', h.stateDir,
        '--api-image', 'ghcr.io/o/r-api:1111111',
        '--web-image', 'ghcr.io/o/r-web:1111111',
        '--skip-pull',
      ]).status,
      0,
    );
    writeFileSync(join(h.stateDir, 'proxy-running'), '1');

    // Rollback without previous release must fail closed.
    assert.notEqual(h.run('rollback.sh', ['--env-file', h.envFile, '--state-dir', h.stateDir]).status, 0);

    // Unhealthy inactive slot aborts before touching upstream.
    const badSlot = h.run(
      'deploy-blue-green.sh',
      [
        '--env-file', h.envFile,
        '--state-dir', h.stateDir,
        '--api-image', 'ghcr.io/o/r-api:3333333',
        '--web-image', 'ghcr.io/o/r-web:3333333',
        '--skip-pull',
      ],
      { FAIL_SLOT_HEALTH: '1' },
    );
    assert.notEqual(badSlot.status, 0);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-blue:8080/);

    // Post-cutover edge failure automatically restores blue upstream.
    const badEdge = h.run(
      'deploy-blue-green.sh',
      [
        '--env-file', h.envFile,
        '--state-dir', h.stateDir,
        '--api-image', 'ghcr.io/o/r-api:4444444',
        '--web-image', 'ghcr.io/o/r-web:4444444',
        '--skip-pull',
      ],
      { FAIL_EDGE_HEALTH: '1' },
    );
    assert.notEqual(badEdge.status, 0);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-blue:8080/);
    assert.equal(parseEnvFile(readFileSync(join(h.stateDir, 'release.env'), 'utf8')).ACTIVE_SLOT, 'blue');
  } finally {
    h.cleanup();
  }
});
