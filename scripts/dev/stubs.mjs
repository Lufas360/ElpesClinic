// Test helper: a throwaway project with stub docker/uv/npm executables that log every call.
import { chmodSync, copyFileSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
// Long-running commands (servers) start a child and record both pids, like Django's reloader.
const STUB = `#!/bin/sh
echo "$(basename "$0") $*" >> "$STUB_LOG"
if [ -n "$STUB_FAIL" ]; then case "$*" in *"$STUB_FAIL"*) exit 3;; esac; fi
if [ -n "$STUB_CRASH" ]; then case "$*" in *"$STUB_CRASH"*)
  sleep 600 &
  echo "$$ $!" >> "$STUB_LOG.pids"
  exit 7;; esac; fi
case "$*" in
  *runserver*|*db_worker*|"run dev"*)
    sleep 600 &
    echo "$$ $!" >> "$STUB_LOG.pids"
    wait;;
esac
exit 0
`;

/** Creates the project; `files` maps relative paths to contents. Returns helpers. */
export function stubProject(files, scripts) {
  const root = mkdtempSync(join(tmpdir(), 'elpes-stub-'));
  const bin = join(root, '.bin');
  mkdirSync(bin);
  for (const tool of ['docker', 'uv', 'npm']) {
    writeFileSync(join(bin, tool), STUB);
    chmodSync(join(bin, tool), 0o755);
  }
  mkdirSync(join(root, 'scripts', 'dev'), { recursive: true });
  for (const script of ['lib.mjs', ...scripts]) copyFileSync(join(HERE, script), join(root, 'scripts', 'dev', script));
  for (const [path, content] of Object.entries(files)) {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), content);
  }
  const log = join(root, 'calls.log');
  writeFileSync(log, '');
  return {
    root,
    run(script, args = [], { fail = '', input = '', env = {} } = {}) {
      const result = spawnSync(process.execPath, [join(root, 'scripts', 'dev', script), ...args], {
        cwd: root,
        input,
        encoding: 'utf8',
        env: { ...process.env, CI: '', ...env, PATH: `${bin}:${process.env.PATH}`, STUB_LOG: log, STUB_FAIL: fail },
      });
      return { ...result, calls: readFileSync(log, 'utf8').trim().split('\n').filter(Boolean) };
    },
    read: (path) => readFileSync(join(root, path), 'utf8'),
    resetLog: () => writeFileSync(log, ''),
  };
}
