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
  verifyDockerignorePolicy,
  verifyNginxEdgePolicy,
  verifyOpsWorkflowPolicy,
  verifySlotWebPolicy,
} from './blue-green.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const POSIX = process.platform !== 'win32';
const POSIX_SKIP = POSIX ? false : 'POSIX shell stub execution runs on Linux CI / macOS';

const KEY_A = Buffer.alloc(32, 0x41).toString('base64');
const KEY_B = Buffer.alloc(32, 0x42).toString('base64');
const KEY_SHORT = Buffer.alloc(16, 0x43).toString('base64');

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

const INVALID_ENV_MATRIX = [
  [{ APP_ENV: 'staging' }, /APP_ENV must be 'production'/],
  [{ APP_ENV: 'development' }, /APP_ENV must be 'production'/],
  [{ DEBUG: 'true' }, /DEBUG must be 'false'/],
  [{ INTEGRATIONS: 'fake' }, /INTEGRATIONS must be 'live'/],
  [{ DEV_AUTO_LOGIN_USER: 'rececao' }, /DEV_AUTO_LOGIN_USER must be empty/],
  [{ SECRET_KEY: 'changeme-not-a-real-secret-key-at-all' }, /SECRET_KEY/],
  [{ DB_PASSWORD: 'short' }, /DB_PASSWORD/],
  [{ DB_ENCRYPTION_KEY: 'not-base64!' }, /DB_ENCRYPTION_KEY/],
  [{ DB_ENCRYPTION_KEY: KEY_SHORT }, /DB_ENCRYPTION_KEY/],
  [{ DB_ENCRYPTION_KEY: KEY_A, DB_BLIND_INDEX_KEY: KEY_A }, /must differ/],
  [{ NUM_PROXIES: '0' }, /NUM_PROXIES/],
  [{ ALLOWED_HOSTS: '*' }, /wildcard/],
  [{ ALLOWED_HOSTS: 'other.example.invalid' }, /ELPES_SERVER_NAME must be included/],
  [{ ELPES_SERVER_NAME: 'bad;host' }, /hostname characters/],
  [{ CSRF_TRUSTED_ORIGINS: 'http://staging.elpes.example.invalid' }, /https:\/\//],
];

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

  for (const [override, pattern] of INVALID_ENV_MATRIX) {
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

test('repository Nginx templates satisfy TLS 1.3, HSTS, anti-open-redirect, anti-spoofing and RGPD log rules', () => {
  const edge = readFileSync(join(ROOT, 'deploy/nginx/edge.conf.template'), 'utf8');
  const slot = readFileSync(join(ROOT, 'deploy/nginx/slot-web.conf.template'), 'utf8');
  assert.deepEqual(verifyNginxEdgePolicy(edge), []);
  assert.deepEqual(verifySlotWebPolicy(slot), []);

  // Verify the policy checks catch regressions off the happy path.
  assert.ok(verifyNginxEdgePolicy(edge.replaceAll('TLSv1.3;', 'TLSv1.2 TLSv1.3;')).length > 0);
  assert.ok(verifyNginxEdgePolicy(edge.replaceAll('$uri', '$request')).length > 0);
  assert.ok(verifyNginxEdgePolicy(edge.replace('https://${ELPES_SERVER_NAME}$request_uri;', 'https://$host$request_uri;')).length > 0);
  assert.ok(verifyNginxEdgePolicy(edge.replace('ssl_reject_handshake on;', '')).length > 0);
  assert.ok(verifySlotWebPolicy(slot.replaceAll('$uri', '$args')).length > 0);
});

test('repository Dockerfiles, compose topology, .dockerignore, staging env example, and workflows satisfy security policies', () => {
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
  assert.deepEqual(verifyOpsWorkflowPolicy(opsVerify), []);
  assert.deepEqual(verifyDockerignorePolicy(dockerignore), []);

  // Regression tests proving policy checks catch misconfigurations.
  assert.ok(verifyCdWorkflowPolicy(cd.replace('StrictHostKeyChecking=yes', 'StrictHostKeyChecking=no')).length > 0);
  assert.ok(verifyCdWorkflowPolicy(cd.replace('url: ${{ vars.STAGING_PUBLIC_URL }}', 'url: ${{ secrets.STAGING_PUBLIC_URL }}')).length > 0);
  assert.ok(verifyCdWorkflowPolicy(cd.replace('always() && !cancelled() && ', '')).length > 0);
  assert.ok(verifyCdWorkflowPolicy(cd.replaceAll('org.opencontainers.image.source=', 'org.example.other=')).length > 0);
  assert.ok(verifyCdWorkflowPolicy(cd.replace('contents: read', 'write-all')).length > 0);
  assert.ok(verifyOpsWorkflowPolicy(opsVerify.replace('contents: read', 'write-all')).length > 0);
  assert.ok(verifyDockerignorePolicy('.env\n.env.*\n.git\n.gates\nnode_modules\nbackend/.venv\n').length > 0);
  assert.ok(verifyComposeIsolation(infra.replace('db:', 'db:\n    ports: ["5432:5432"]'), slot).length > 0);

  assert.match(apiDockerActive, /USER elpes/);
  assert.match(apiDockerActive, /%\(U\)s/);
  assert.ok(!apiDockerActive.includes('%(q)s'), 'Gunicorn access log must omit query strings');
  assert.match(webDocker, /nginx-unprivileged/);
  assert.match(webDocker, /openapi-typescript/);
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
    cp -f "${stateDir}/upstreams/active.conf" "${stateDir}/loaded-upstream.conf"
    exit 0
    ;;
  *"up -d --force-recreate --remove-orphans api web"*)
    if [[ "\${FAIL_SLOT_UP:-0}" == "1" ]]; then exit 1; fi
    exit 0
    ;;
  *"up -d --wait --wait-timeout 60 --force-recreate worker"*)
    if [[ "\${FAIL_WORKER_UP:-}" == "\${ELPES_SLOT:-}" ]]; then exit 1; fi
    exit 0
    ;;
  *"up -d --wait --wait-timeout 60 worker"*)
    if [[ "\${FAIL_WORKER_UP:-}" == "\${ELPES_SLOT:-}" ]]; then exit 1; fi
    exit 0
    ;;
  *"exec -T -e HEALTH_HOST="*web*api/health*)
    if [[ "\${FAIL_SLOT_HEALTH:-0}" == "1" ]]; then exit 1; fi
    printf '  HTTP/1.1 200 OK\\n  Content-Type: application/json\\n{"status": "ok", "database": "ok"}\\n'
    exit 0
    ;;
  *"exec -T -e HEALTH_HOST="*web*8080/*)
    if [[ "\${FAIL_SLOT_SPA_500:-0}" == "1" ]]; then
      printf '  HTTP/1.1 500 Internal Server Error\\n  X-Elpes-Slot: %s\\n' "\${ELPES_SLOT:-blue}"
      exit 1
    fi
    if [[ "\${FAIL_SLOT_SPA_STATUS_ONLY:-0}" == "1" ]]; then
      printf '  HTTP/1.1 404 Not Found\\n  X-Elpes-Slot: %s\\n' "\${ELPES_SLOT:-blue}"
      exit 0
    fi
    printf '  HTTP/1.1 200 OK\\n  X-Elpes-Slot: %s\\n' "\${ELPES_SLOT:-blue}"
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
url=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    -D) headers="$2"; shift 2 ;;
    -o) body="$2"; shift 2 ;;
    -w|-m|-H) shift 2 ;;
    http://*|https://*) url="$1"; shift ;;
    *) shift ;;
  esac
done
slot="unknown"
if [[ -f "${stateDir}/loaded-upstream.conf" ]]; then
  if grep -q "web-green" "${stateDir}/loaded-upstream.conf"; then
    slot="green"
  elif grep -q "web-blue" "${stateDir}/loaded-upstream.conf"; then
    slot="blue"
  fi
fi
if [[ "$url" == */api/health ]]; then
  if [[ "\${FAIL_EDGE_HEALTH:-0}" == "1" ]]; then
    printf 'HTTP/1.1 502 Bad Gateway\\r\\n' > "$headers"
    printf '{}' > "$body"
    printf '502'
    exit 0
  fi
  printf 'HTTP/1.1 200 OK\\r\\nX-Elpes-Slot: %s\\r\\n' "$slot" > "$headers"
  printf '{"status": "ok", "database": "ok"}' > "$body"
  printf '200'
  exit 0
fi
if [[ "\${FAIL_EDGE_SPA:-0}" == "1" ]]; then
  printf 'HTTP/1.1 500 Internal Server Error\\r\\nX-Elpes-Slot: %s\\r\\n' "$slot" > "$headers"
  printf '500'
  exit 0
fi
printf 'HTTP/1.1 200 OK\\r\\nX-Elpes-Slot: %s\\r\\n' "$slot" > "$headers"
printf '200'
`;
  writeFileSync(join(binDir, 'docker'), dockerStub);
  writeFileSync(join(binDir, 'curl'), curlStub);
  chmodSync(join(binDir, 'docker'), 0o755);
  chmodSync(join(binDir, 'curl'), 0o755);

  const env = {
    ...process.env,
    PATH: `${binDir}:${process.env.PATH}`,
    ELPES_HEALTH_TIMEOUT: '1',
    ELPES_EDGE_HEALTH_TIMEOUT: '1',
    ...extraEnv,
  };
  return {
    dir,
    stateDir,
    envFile,
    logFile,
    env,
    clearLog: () => writeFileSync(logFile, ''),
    readLog: () => readFileSync(logFile, 'utf8'),
    cleanup: () => rmSync(dir, { recursive: true, force: true }),
    run: (script, args = [], overrideEnv = {}) =>
      spawnSync('bash', [join(ROOT, 'deploy/scripts', script), ...args], {
        env: { ...env, ...overrideEnv },
        encoding: 'utf8',
      }),
  };
}

test('validate-env.sh enforces file permissions, full production-parity matrix, and never leaks secrets on POSIX', { skip: POSIX_SKIP }, () => {
  const h = createStubHarness();
  try {
    assert.equal(h.run('validate-env.sh', [h.envFile]).status, 0);

    // Mode 0400 is also accepted.
    chmodSync(h.envFile, 0o400);
    assert.equal(h.run('validate-env.sh', [h.envFile]).status, 0);
    chmodSync(h.envFile, 0o600);

    // Group/world-readable file must fail closed.
    const looseFile = join(h.dir, 'loose.env');
    writeFileSync(looseFile, serializeEnv(validEnvVars()), { mode: 0o644 });
    chmodSync(looseFile, 0o644);
    const looseRes = h.run('validate-env.sh', [looseFile]);
    assert.notEqual(looseRes.status, 0);
    assert.match(looseRes.stderr, /mode 0600 or 0400/);

    // Execute full invalid-env matrix directly against validate-env.sh.
    for (let i = 0; i < INVALID_ENV_MATRIX.length; i += 1) {
      const [override, pattern] = INVALID_ENV_MATRIX[i];
      const vars = validEnvVars(override);
      const badFile = join(h.dir, `bad-${i}.env`);
      writeFileSync(badFile, serializeEnv(vars), { mode: 0o600 });
      chmodSync(badFile, 0o600);
      const res = h.run('validate-env.sh', [badFile]);
      assert.notEqual(res.status, 0, `validate-env.sh should reject ${JSON.stringify(override)}`);
      assert.match(res.stderr, pattern, `Expected ${pattern} for ${JSON.stringify(override)}, got ${res.stderr}`);
      const output = `${res.stdout}\n${res.stderr}`;
      assert.ok(!output.includes(vars.SECRET_KEY), 'SECRET_KEY must never leak in validate-env.sh output');
      assert.ok(!output.includes(vars.DB_PASSWORD), 'DB_PASSWORD must never leak in validate-env.sh output');
      assert.ok(!output.includes(KEY_A), 'DB_ENCRYPTION_KEY must never leak in validate-env.sh output');
    }

    // Local HTTP override allows http:// CSRF origin when file mode is still 0600.
    const localHttpFile = join(h.dir, 'local-http.env');
    writeFileSync(
      localHttpFile,
      serializeEnv(validEnvVars({ CSRF_TRUSTED_ORIGINS: 'http://staging.elpes.example.invalid:18088' })),
      { mode: 0o600 },
    );
    chmodSync(localHttpFile, 0o600);
    assert.equal(h.run('validate-env.sh', [localHttpFile], { ELPES_ALLOW_LOCAL_HTTP: '1' }).status, 0);
  } finally {
    h.cleanup();
  }
});

test('deploy-blue-green.sh executes blue -> green cutover with reload verification and rollback.sh switches back cleanly', { skip: POSIX_SKIP }, () => {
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
    assert.match(readFileSync(join(h.stateDir, 'loaded-upstream.conf'), 'utf8'), /web-blue:8080/);
    const rel1 = parseEnvFile(readFileSync(join(h.stateDir, 'release.env'), 'utf8'));
    assert.equal(rel1.ACTIVE_SLOT, 'blue');
    assert.equal(rel1.PREVIOUS_SLOT, '');

    // Second deploy moves to green, reloads nginx, and hands off single worker.
    h.clearLog();
    const second = h.run('deploy-blue-green.sh', [
      '--env-file', h.envFile,
      '--state-dir', h.stateDir,
      '--api-image', 'ghcr.io/o/r-api:2222222',
      '--web-image', 'ghcr.io/o/r-web:2222222',
      '--skip-pull',
    ]);
    assert.equal(second.status, 0, second.stderr);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-green:8080/);
    assert.match(readFileSync(join(h.stateDir, 'loaded-upstream.conf'), 'utf8'), /web-green:8080/);
    const rel2 = parseEnvFile(readFileSync(join(h.stateDir, 'release.env'), 'utf8'));
    assert.equal(rel2.ACTIVE_SLOT, 'green');
    assert.equal(rel2.PREVIOUS_SLOT, 'blue');
    const calls = h.readLog();
    assert.match(calls, /migrate --noinput/);
    assert.match(calls, /exec -T proxy nginx -t/);
    assert.match(calls, /exec -T proxy nginx -s reload/);
    assert.match(calls, /-p elpes-staging-blue --profile worker stop --timeout 30 worker/);
    assert.match(calls, /-p elpes-staging-green --profile worker up -d --wait --wait-timeout 60 --force-recreate worker/);

    // Explicit rollback switches back to blue, reloads nginx, and hands off worker.
    h.clearLog();
    const rb = h.run('rollback.sh', ['--env-file', h.envFile, '--state-dir', h.stateDir]);
    assert.equal(rb.status, 0, rb.stderr);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-blue:8080/);
    assert.match(readFileSync(join(h.stateDir, 'loaded-upstream.conf'), 'utf8'), /web-blue:8080/);
    const rel3 = parseEnvFile(readFileSync(join(h.stateDir, 'release.env'), 'utf8'));
    assert.equal(rel3.ACTIVE_SLOT, 'blue');
    assert.equal(rel3.PREVIOUS_SLOT, 'green');
    const rbCalls = h.readLog();
    assert.match(rbCalls, /exec -T proxy nginx -s reload/);
    assert.match(rbCalls, /-p elpes-staging-green --profile worker stop --timeout 30 worker/);
    assert.match(rbCalls, /-p elpes-staging-blue --profile worker up -d --wait --wait-timeout 60 --force-recreate worker/);
  } finally {
    h.cleanup();
  }
});

test('deploy-blue-green.sh stops failed slots, enforces SPA HTTP 200, guards nginx -t, and auto-rolls back edge failures', { skip: POSIX_SKIP }, () => {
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

    const deployArgs = [
      '--env-file', h.envFile,
      '--state-dir', h.stateDir,
      '--api-image', 'ghcr.io/o/r-api:3333333',
      '--web-image', 'ghcr.io/o/r-web:3333333',
      '--skip-pull',
    ];

    // Rollback without previous release must fail closed.
    assert.notEqual(h.run('rollback.sh', ['--env-file', h.envFile, '--state-dir', h.stateDir]).status, 0);

    // 1. Failed container startup (unhealthy api dependency) must stop failed slot without cutover.
    h.clearLog();
    const badUp = h.run('deploy-blue-green.sh', deployArgs, { FAIL_SLOT_UP: '1' });
    assert.notEqual(badUp.status, 0);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-blue:8080/);
    assert.match(readFileSync(join(h.stateDir, 'loaded-upstream.conf'), 'utf8'), /web-blue:8080/);
    assert.match(h.readLog(), /-p elpes-staging-green stop api web/);
    assert.doesNotMatch(h.readLog(), /nginx -s reload/);
    assert.doesNotMatch(h.readLog(), /-p elpes-staging-blue --profile worker stop --timeout 30 worker/);

    // 2. Unhealthy inactive slot /api/health aborts, stops green, leaves blue & worker untouched.
    h.clearLog();
    const badSlot = h.run('deploy-blue-green.sh', deployArgs, { FAIL_SLOT_HEALTH: '1' });
    assert.notEqual(badSlot.status, 0);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-blue:8080/);
    assert.match(readFileSync(join(h.stateDir, 'loaded-upstream.conf'), 'utf8'), /web-blue:8080/);
    assert.match(h.readLog(), /-p elpes-staging-green stop api web/);
    assert.doesNotMatch(h.readLog(), /nginx -s reload/);
    assert.doesNotMatch(h.readLog(), /-p elpes-staging-blue --profile worker stop --timeout 30 worker/);

    // 3. Broken SPA (500 or 404 WITH X-Elpes-Slot: green) must fail readiness and never cut over.
    for (const flag of [{ FAIL_SLOT_SPA_500: '1' }, { FAIL_SLOT_SPA_STATUS_ONLY: '1' }]) {
      h.clearLog();
      const badSpa = h.run('deploy-blue-green.sh', deployArgs, flag);
      assert.notEqual(badSpa.status, 0);
      assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-blue:8080/);
      assert.match(readFileSync(join(h.stateDir, 'loaded-upstream.conf'), 'utf8'), /web-blue:8080/);
      assert.match(h.readLog(), /-p elpes-staging-green stop api web/);
      assert.doesNotMatch(h.readLog(), /nginx -s reload/);
    }

    // 4. Failed nginx -t must restore active.conf, skip reload, stop green, and keep worker-blue running.
    h.clearLog();
    const badNginx = h.run('deploy-blue-green.sh', deployArgs, { FAIL_NGINX_TEST: '1' });
    assert.notEqual(badNginx.status, 0);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-blue:8080/);
    assert.match(readFileSync(join(h.stateDir, 'loaded-upstream.conf'), 'utf8'), /web-blue:8080/);
    assert.match(h.readLog(), /-p elpes-staging-green stop api web/);
    assert.doesNotMatch(h.readLog(), /nginx -s reload/);
    assert.doesNotMatch(h.readLog(), /-p elpes-staging-blue --profile worker stop --timeout 30 worker/);

    // 5. Post-cutover edge failure (/api/health 502 OR SPA / 500) restores AND reloads blue, stops green, preserves worker-blue.
    for (const flag of [{ FAIL_EDGE_HEALTH: '1' }, { FAIL_EDGE_SPA: '1' }]) {
      h.clearLog();
      const badEdge = h.run('deploy-blue-green.sh', deployArgs, flag);
      assert.notEqual(badEdge.status, 0);
      assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-blue:8080/);
      assert.match(readFileSync(join(h.stateDir, 'loaded-upstream.conf'), 'utf8'), /web-blue:8080/);
      assert.equal(parseEnvFile(readFileSync(join(h.stateDir, 'release.env'), 'utf8')).ACTIVE_SLOT, 'blue');
      assert.match(h.readLog(), /-p elpes-staging-green stop api web/);
      assert.doesNotMatch(h.readLog(), /-p elpes-staging-blue --profile worker stop --timeout 30 worker/);
    }

    h.clearLog();
    const badWorker = h.run('deploy-blue-green.sh', deployArgs, { FAIL_WORKER_UP: 'green' });
    assert.notEqual(badWorker.status, 0);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-blue:8080/);
    assert.match(readFileSync(join(h.stateDir, 'loaded-upstream.conf'), 'utf8'), /web-blue:8080/);
    assert.equal(parseEnvFile(readFileSync(join(h.stateDir, 'release.env'), 'utf8')).ACTIVE_SLOT, 'blue');
    assert.match(h.readLog(), /-p elpes-staging-green --profile worker stop --timeout 30 worker/);
    assert.match(h.readLog(), /-p elpes-staging-blue --profile worker up -d --wait --wait-timeout 60 worker/);
  } finally {
    h.cleanup();
  }
});

test('rollback.sh fails closed on unhealthy previous slot, nginx -t error, and edge failure without corrupting active slot', { skip: POSIX_SKIP }, () => {
  const h = createStubHarness();
  try {
    // Establish blue -> green state so green is active and blue is previous.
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
    assert.equal(
      h.run('deploy-blue-green.sh', [
        '--env-file', h.envFile,
        '--state-dir', h.stateDir,
        '--api-image', 'ghcr.io/o/r-api:2222222',
        '--web-image', 'ghcr.io/o/r-web:2222222',
        '--skip-pull',
      ]).status,
      0,
    );

    const rbArgs = ['--env-file', h.envFile, '--state-dir', h.stateDir];

    // 1. Unhealthy previous slot aborts before touching nginx or worker-green.
    h.clearLog();
    assert.notEqual(h.run('rollback.sh', rbArgs, { FAIL_SLOT_HEALTH: '1' }).status, 0);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-green:8080/);
    assert.match(readFileSync(join(h.stateDir, 'loaded-upstream.conf'), 'utf8'), /web-green:8080/);
    assert.equal(parseEnvFile(readFileSync(join(h.stateDir, 'release.env'), 'utf8')).ACTIVE_SLOT, 'green');
    assert.doesNotMatch(h.readLog(), /nginx -s reload/);
    assert.doesNotMatch(h.readLog(), /-p elpes-staging-green --profile worker stop/);

    // 2. Failed nginx -t during rollback restores active.conf to green without reloading.
    h.clearLog();
    assert.notEqual(h.run('rollback.sh', rbArgs, { FAIL_NGINX_TEST: '1' }).status, 0);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-green:8080/);
    assert.match(readFileSync(join(h.stateDir, 'loaded-upstream.conf'), 'utf8'), /web-green:8080/);
    assert.equal(parseEnvFile(readFileSync(join(h.stateDir, 'release.env'), 'utf8')).ACTIVE_SLOT, 'green');
    assert.doesNotMatch(h.readLog(), /nginx -s reload/);
    assert.doesNotMatch(h.readLog(), /-p elpes-staging-green --profile worker stop/);

    // 3. Edge health failure after rollback reload restores AND reloads green, preserving release.env and worker-green.
    h.clearLog();
    assert.notEqual(h.run('rollback.sh', rbArgs, { FAIL_EDGE_HEALTH: '1' }).status, 0);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-green:8080/);
    assert.match(readFileSync(join(h.stateDir, 'loaded-upstream.conf'), 'utf8'), /web-green:8080/);
    assert.equal(parseEnvFile(readFileSync(join(h.stateDir, 'release.env'), 'utf8')).ACTIVE_SLOT, 'green');
    assert.doesNotMatch(h.readLog(), /-p elpes-staging-green --profile worker stop --timeout 30 worker/);

    h.clearLog();
    const badWorker = h.run('rollback.sh', rbArgs, { FAIL_WORKER_UP: 'blue' });
    assert.notEqual(badWorker.status, 0);
    assert.match(readFileSync(join(h.stateDir, 'upstreams/active.conf'), 'utf8'), /web-green:8080/);
    assert.match(readFileSync(join(h.stateDir, 'loaded-upstream.conf'), 'utf8'), /web-green:8080/);
    assert.equal(parseEnvFile(readFileSync(join(h.stateDir, 'release.env'), 'utf8')).ACTIVE_SLOT, 'green');
    assert.match(h.readLog(), /-p elpes-staging-blue --profile worker stop --timeout 30 worker/);
    assert.match(h.readLog(), /-p elpes-staging-green --profile worker up -d --wait --wait-timeout 60 worker/);
  } finally {
    h.cleanup();
  }
});
