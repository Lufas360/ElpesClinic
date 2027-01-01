// Cross-platform helpers and policy verifiers for Blue/Green staging deployment (TEE-36 / OPS-02).

const VALID_SLOTS = new Set(['blue', 'green']);
const PLACEHOLDER_RE = /(changeme|change-me|placeholder|replace-me)/i;
const HOSTNAME_RE = /^[A-Za-z0-9.-]+$/;

export function nextSlot(activeSlot) {
  if (!activeSlot) return 'blue';
  if (activeSlot === 'blue') return 'green';
  if (activeSlot === 'green') return 'blue';
  throw new Error(`Invalid active slot: ${activeSlot}`);
}

export function renderUpstreamConfig(template, slot) {
  if (!VALID_SLOTS.has(slot)) {
    throw new Error(`Invalid slot name: ${slot}`);
  }
  if (!template.includes('__SLOT__')) {
    throw new Error('Upstream template must contain __SLOT__ placeholder.');
  }
  return template.replaceAll('__SLOT__', slot);
}

export function parseEnvFile(text) {
  const vars = {};
  const lines = text.split(/\r?\n/);
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (!line.trim() || /^\s*#/.test(line)) continue;
    const match = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$/);
    if (!match) {
      throw new Error(`Malformed assignment on line ${i + 1}`);
    }
    let value = match[2];
    if (
      (value.startsWith('"') && value.endsWith('"') && value.length >= 2) ||
      (value.startsWith("'") && value.endsWith("'") && value.length >= 2)
    ) {
      value = value.slice(1, -1);
    }
    vars[match[1]] = value;
  }
  return vars;
}

function isValidBase64Key32(value) {
  if (!value || !/^[A-Za-z0-9+/]+={0,2}$/.test(value) || value.length % 4 !== 0) {
    return false;
  }
  const decoded = Buffer.from(value, 'base64');
  return decoded.length === 32 && decoded.toString('base64') === value;
}

export function validateStagingEnv(vars, { allowLocalHttp = false } = {}) {
  const errors = [];
  if (vars.APP_ENV !== 'production') {
    errors.push("APP_ENV must be 'production' for staging/production parity.");
  }
  if (vars.DEBUG !== 'false') {
    errors.push("DEBUG must be 'false' outside development.");
  }
  if (vars.INTEGRATIONS !== 'live') {
    errors.push("INTEGRATIONS must be 'live' when APP_ENV=production.");
  }
  if (vars.DEV_AUTO_LOGIN_USER) {
    errors.push('DEV_AUTO_LOGIN_USER must be empty outside development.');
  }

  const secretKey = vars.SECRET_KEY || '';
  if (!secretKey || PLACEHOLDER_RE.test(secretKey) || secretKey.length < 32) {
    errors.push('SECRET_KEY must be set to a random value of at least 32 characters.');
  }

  for (const key of ['DB_NAME', 'DB_USER', 'ELPES_SERVER_NAME', 'ALLOWED_HOSTS', 'CSRF_TRUSTED_ORIGINS']) {
    if (!vars[key]) errors.push(`${key} must be set.`);
  }

  const dbPassword = vars.DB_PASSWORD || '';
  if (!dbPassword || PLACEHOLDER_RE.test(dbPassword) || dbPassword.length < 16) {
    errors.push('DB_PASSWORD must be set to a non-placeholder value of at least 16 characters.');
  }

  if (!isValidBase64Key32(vars.DB_ENCRYPTION_KEY || '')) {
    errors.push('DB_ENCRYPTION_KEY must be valid base64 decoding to exactly 32 bytes.');
  }
  if (!isValidBase64Key32(vars.DB_BLIND_INDEX_KEY || '')) {
    errors.push('DB_BLIND_INDEX_KEY must be valid base64 decoding to exactly 32 bytes.');
  }
  if (vars.DB_ENCRYPTION_KEY && vars.DB_ENCRYPTION_KEY === vars.DB_BLIND_INDEX_KEY) {
    errors.push('DB_ENCRYPTION_KEY and DB_BLIND_INDEX_KEY must differ.');
  }

  const numProxies = vars.NUM_PROXIES ?? '';
  if (!/^\d+$/.test(numProxies) || Number(numProxies) < 1) {
    errors.push('NUM_PROXIES must be an integer >= 1 behind the edge Nginx reverse proxy.');
  }

  const serverName = vars.ELPES_SERVER_NAME || '';
  if (serverName && !HOSTNAME_RE.test(serverName)) {
    errors.push('ELPES_SERVER_NAME must contain only hostname characters.');
  }

  const hosts = (vars.ALLOWED_HOSTS || '').split(',').map((h) => h.trim());
  if (vars.ALLOWED_HOSTS) {
    if (hosts.some((h) => !h || h === '*')) {
      errors.push('ALLOWED_HOSTS must not contain empty or wildcard (*) entries.');
    }
    if (serverName && !hosts.includes(serverName)) {
      errors.push('ELPES_SERVER_NAME must be included in ALLOWED_HOSTS.');
    }
  }

  if (vars.CSRF_TRUSTED_ORIGINS) {
    const origins = vars.CSRF_TRUSTED_ORIGINS.split(',').map((o) => o.trim());
    const originRe = allowLocalHttp ? /^https?:\/\/\S+$/ : /^https:\/\/\S+$/;
    if (origins.some((o) => !originRe.test(o))) {
      errors.push(
        allowLocalHttp
          ? 'CSRF_TRUSTED_ORIGINS entries must be valid http(s) origins.'
          : 'CSRF_TRUSTED_ORIGINS entries must use https://.',
      );
    }
  }

  return errors;
}

function stripComments(text) {
  return text
    .split(/\r?\n/)
    .filter((line) => !/^\s*#/.test(line))
    .join('\n');
}

export function verifyNginxEdgePolicy(edgeConf) {
  const errors = [];
  const activeLines = stripComments(edgeConf);
  if (!/ssl_protocols\s+TLSv1\.3\s*;/.test(activeLines)) {
    errors.push('Edge Nginx must enforce TLSv1.3 only (rgpd-tecnico.md §1.1).');
  }
  if (/ssl_protocols\s+[^;]*\bTLSv1(?:\.[012]|(?![.\d]))/.test(activeLines)) {
    errors.push('Edge Nginx must not enable legacy TLS protocols.');
  }
  if (!/Strict-Transport-Security\s+"max-age=63072000;\s*includeSubDomains;\s*preload"/.test(activeLines)) {
    errors.push('Edge Nginx must set the required 2-year HSTS preload header.');
  }
  if (!/TLS_AES_256_GCM_SHA384/.test(activeLines) || !/TLS_CHACHA20_POLY1305_SHA256/.test(activeLines)) {
    errors.push('Edge Nginx must pin AEAD GCM/Poly1305 TLS 1.3 cipher suites.');
  }
  if (/return\s+301\s+https:\/\/\$host\b/.test(activeLines)) {
    errors.push('Edge Nginx must not redirect using unvalidated $host header (open redirect).');
  }
  if (!/return\s+301\s+https:\/\/\$\{ELPES_SERVER_NAME\}\$request_uri;/.test(activeLines)) {
    errors.push('Edge Nginx must redirect HTTP traffic to canonical https://${ELPES_SERVER_NAME}$request_uri.');
  }
  if (!/listen\s+80\s+default_server;/.test(activeLines) || !/return\s+444;/.test(activeLines)) {
    errors.push('Edge Nginx must drop unmatched HTTP Host headers with a default_server returning 444.');
  }
  if (!/listen\s+443\s+ssl\s+default_server;/.test(activeLines) || !/ssl_reject_handshake\s+on;/.test(activeLines)) {
    errors.push('Edge Nginx must reject unmatched HTTPS SNI/Host handshakes with ssl_reject_handshake on.');
  }
  if (!/set\s+\$elpes_upstream\s+"-";/.test(activeLines)) {
    errors.push('Edge Nginx must initialize $elpes_upstream before logging port-80/default requests.');
  }
  if (!/\.well-known\/acme-challenge\//.test(activeLines)) {
    errors.push('Edge Nginx must expose ACME HTTP-01 challenge path for TLS certificate renewal.');
  }
  if (!/proxy_set_header\s+X-Forwarded-For\s+\$remote_addr;/.test(activeLines)) {
    errors.push('Edge Nginx must overwrite X-Forwarded-For with $remote_addr to prevent IP spoofing.');
  }
  if (!/proxy_set_header\s+X-Forwarded-Proto\s+https;/.test(activeLines)) {
    errors.push('Edge Nginx must forward X-Forwarded-Proto https to Django.');
  }
  if (!/include\s+\/etc\/nginx\/upstreams\/active\.conf;/.test(activeLines)) {
    errors.push('Edge Nginx must include the atomic Blue/Green upstream file.');
  }
  if (!/server_tokens\s+off;/.test(activeLines)) {
    errors.push('Edge Nginx must disable server_tokens.');
  }
  const logFormatBlock = activeLines.match(/log_format[\s\S]*?;/)?.[0] || '';
  if (!logFormatBlock.includes('$uri') || /\$request\b|\$args\b|\$query_string\b/.test(logFormatBlock)) {
    errors.push('Edge Nginx log_format must log $uri without query strings (R-PII / RGPD §4.1).');
  }
  return errors;
}

export function verifySlotWebPolicy(slotConf) {
  const errors = [];
  const activeLines = stripComments(slotConf);
  for (const required of ['location /api/', 'location /admin/', 'location = /healthz', 'X-Elpes-Slot', 'server_tokens off;']) {
    if (!activeLines.includes(required)) {
      errors.push(`Slot Nginx config missing required directive: ${required}`);
    }
  }
  const logFormatBlock = activeLines.match(/log_format[\s\S]*?;/)?.[0] || '';
  if (!logFormatBlock.includes('$uri') || /\$request\b|\$args\b|\$query_string\b/.test(logFormatBlock)) {
    errors.push('Slot Nginx log_format must log $uri without query strings (R-PII / RGPD §4.1).');
  }
  return errors;
}

export function verifyCdWorkflowPolicy(workflowText) {
  const errors = [];
  if (!/^permissions:\s*\n {2}contents:\s*read\b/m.test(workflowText) || /write-all/.test(workflowText)) {
    errors.push('CD workflow must declare least-privilege top-level permissions (contents: read).');
  }
  if (!/cancel-in-progress:\s*false/.test(workflowText)) {
    errors.push('CD workflow must set concurrency cancel-in-progress: false to protect active cutovers.');
  }
  if (!/StrictHostKeyChecking=yes/.test(workflowText) || /StrictHostKeyChecking=no/.test(workflowText)) {
    errors.push('CD workflow must enforce StrictHostKeyChecking=yes with pinned known_hosts.');
  }
  if (!/name:\s*staging/.test(workflowText)) {
    errors.push('CD workflow must target the isolated GitHub Environment "staging".');
  }
  if (/environment:\s*\n(?: {6}.*\n)*? {6}url:\s*\$\{\{\s*secrets\./m.test(workflowText)) {
    errors.push('CD workflow must not reference secrets.* inside jobs.<id>.environment.url (use vars.*).');
  }
  const buildJob = workflowText.match(/^ {2}build-and-push:[\s\S]*?(?=^ {2}deploy-staging:)/m)?.[0] || '';
  if (!/needs:\s*gate\b/.test(buildJob)) {
    errors.push('build-and-push job must declare needs: gate.');
  }
  const ociSourceMatches = buildJob.match(/org\.opencontainers\.image\.source=/g) || [];
  if (ociSourceMatches.length < 2) {
    errors.push('build-and-push must attach org.opencontainers.image.source OCI label to both api and web images.');
  }
  const deployJob = workflowText.match(/^ {2}deploy-staging:[\s\S]*?(?=^ {2}rollback-staging:)/m)?.[0] || '';
  if (!/needs:\s*\[\s*gate\s*,\s*build-and-push\s*\]/.test(deployJob)) {
    errors.push('deploy-staging job must declare needs: [gate, build-and-push].');
  }
  if (!/if:\s*\$\{\{\s*always\(\)\s*&&\s*!cancelled\(\)\s*&&/.test(deployJob)) {
    errors.push('deploy-staging if condition must include always() && !cancelled() so SHA redeploys run when build-and-push is skipped.');
  }
  if (!/bash -c 'set -euo pipefail;/.test(deployJob)) {
    errors.push('deploy-staging remote sync must wrap set -euo pipefail inside bash -c.');
  }
  if (!/npm run gate/.test(workflowText)) {
    errors.push('CD workflow must execute npm run gate before building or deploying.');
  }
  if (!/rollback-staging:/.test(workflowText) || !/rollback\.sh/.test(workflowText)) {
    errors.push('CD workflow must include a rollback job invoking rollback.sh.');
  }
  if (!/--password-stdin/.test(workflowText)) {
    errors.push('CD workflow must pass registry tokens via --password-stdin.');
  }
  if (!/\^\[a-f0-9\]\{7,40\}\$/.test(workflowText)) {
    errors.push('CD workflow must validate immutable commit SHA image tags.');
  }
  return errors;
}

export function verifyOpsWorkflowPolicy(opsText) {
  const errors = [];
  if (!/^permissions:\s*\n {2}contents:\s*read\b/m.test(opsText) || /write-all/.test(opsText)) {
    errors.push('ops-verify workflow must declare least-privilege permissions (contents: read).');
  }
  if (!/bash -n deploy\/scripts\/\*\.sh/.test(opsText)) {
    errors.push('ops-verify workflow must syntax-check deploy shell scripts.');
  }
  if (!/node --test scripts\/deploy\/blue-green\.test\.mjs/.test(opsText)) {
    errors.push('ops-verify workflow must run scripts/deploy/blue-green.test.mjs.');
  }
  if (!/smoke-blue-green-local\.sh/.test(opsText)) {
    errors.push('ops-verify workflow must run live Docker smoke-blue-green-local.sh.');
  }
  return errors;
}

export function verifyDockerignorePolicy(dockerignoreText) {
  const errors = [];
  const entries = new Set(
    stripComments(dockerignoreText)
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean),
  );
  for (const required of ['**/.env', '**/.env.*', '**/*.env', '.git', '.gates', 'node_modules', 'backend/.venv']) {
    if (!entries.has(required)) {
      errors.push(`.dockerignore must exclude ${required} to prevent secrets or local artifacts entering build contexts.`);
    }
  }
  return errors;
}

export function verifyComposeIsolation(infraYaml, slotYaml) {
  const errors = [];
  const dbSection = infraYaml.match(/db:[\s\S]*?(?=\n {2}proxy:)/)?.[0] || '';
  if (/ports:/.test(dbSection)) {
    errors.push('Staging Postgres db service must not publish public host ports.');
  }
  if (/env_file:/.test(dbSection)) {
    errors.push('Staging Postgres db service must not receive full app env_file secrets.');
  }
  if (!/driver:\s*json-file/.test(infraYaml) || !/max-size:/.test(infraYaml)) {
    errors.push('Infra compose must enable bounded log rotation.');
  }
  if (!/profiles:\s*\["worker"\]/.test(slotYaml)) {
    errors.push('Slot worker must use Compose profile ["worker"] so only the active slot runs jobs.');
  }
  if (!/internal:\s*true/.test(slotYaml)) {
    errors.push('Slot internal network must be internal: true to isolate web->api per slot.');
  }
  if (!/read_only:\s*true/.test(slotYaml) || !/no-new-privileges:true/.test(slotYaml) || !/cap_drop:/.test(slotYaml)) {
    errors.push('Slot services must harden containers with read_only, no-new-privileges, and cap_drop ALL.');
  }
  const workerSection = slotYaml.match(/worker:[\s\S]*?(?=\nnetworks:)/)?.[0] || '';
  if (!/healthcheck:/.test(workerSection)) {
    errors.push('Slot worker must override API HTTP healthcheck with a db_worker liveness check.');
  }
  return errors;
}
