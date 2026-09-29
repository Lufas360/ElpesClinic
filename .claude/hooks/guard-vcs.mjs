#!/usr/bin/env node
// PreToolUse(Bash) guard: GitButler owns version-control writes, and only maintainers merge,
// by hand. See docs/engineering/workflow.md §4 and §8.
import { pathToFileURL } from 'node:url';

const GIT_READ_ONLY = new Set([
  'status', 'log', 'diff', 'show', 'blame', 'fetch', 'rev-parse', 'rev-list', 'ls-files', 'ls-tree',
  'ls-remote', 'grep', 'describe', 'shortlog', 'cat-file', 'merge-base', 'for-each-ref', 'name-rev',
  'show-ref', 'range-diff', 'patch-id', 'whatchanged', 'count-objects', 'check-ignore', 'check-attr',
  'diff-tree', 'diff-files', 'diff-index', 'format-patch', 'var', 'help', 'version', 'verify-commit',
]);
// Subcommands that are read-only only with some arguments.
const GIT_CONDITIONAL = {
  branch: (args) =>
    !args.some((a) => /^-[dDmMcCfu]$|^--(delete|move|copy|force|set-upstream|unset-upstream|edit-description)/.test(a)) &&
    (args.every((a) => a.startsWith('-')) || args.some((a) => /^(-l|--list|--(no-)?merged|--(no-)?contains|--points-at)$/.test(a))),
  stash: (args) => ['list', 'show'].includes(args[0]),
  remote: (args) => args.length === 0 || ['-v', '--verbose', 'show', 'get-url'].includes(args[0]),
  config: (args) => args.some((a) => /^(--get|--get-all|--get-regexp|--list|-l)$/.test(a)),
  tag: (args) => args.length === 0 || args.some((a) => a === '-l' || a === '--list'),
  worktree: (args) => args[0] === 'list',
  reflog: (args) => args.length === 0 || args[0] === 'show',
  submodule: (args) => args[0] === 'status',
};
const GIT_GLOBAL_WITH_VALUE = new Set(['-C', '-c', '--git-dir', '--work-tree', '--namespace']);
const WRAPPERS = new Set(['rtk', 'env', 'command', 'time', 'sudo', 'nohup', 'exec']);
const SHELLS = new Set(['bash', 'sh', 'zsh']);

const MERGE_REASON =
  'Merging is maintainer-only and done by hand. The maintainer types `! gh pr merge <n> --merge --match-head-commit <sha>` (see the maintainer-review skill).';

// Splits a shell command into segments of plain tokens, honouring quotes and separating on ; & | && || ( ) and newlines.
export function segments(command) {
  const out = [[]];
  let cur = '';
  let has = false;
  let quote = null;
  const push = () => {
    if (has) out[out.length - 1].push(cur);
    cur = '';
    has = false;
  };
  for (let i = 0; i < command.length; i++) {
    const c = command[i];
    if (quote) {
      if (c === quote) quote = null;
      else if (c === '\\' && quote === '"' && i + 1 < command.length) cur += command[++i];
      else cur += c;
      continue;
    }
    if (c === "'" || c === '"') { quote = c; has = true; continue; }
    if (c === '\\' && i + 1 < command.length) { cur += command[++i]; has = true; continue; }
    if (c === ' ' || c === '\t') { push(); continue; }
    if (';&|()\n'.includes(c)) {
      push();
      if (command[i + 1] === c && (c === '&' || c === '|')) i++;
      out.push([]);
      continue;
    }
    cur += c;
    has = true;
  }
  push();
  return out.filter((s) => s.length > 0);
}

function checkGit(args) {
  let i = 0;
  while (i < args.length && args[i].startsWith('-')) i += GIT_GLOBAL_WITH_VALUE.has(args[i]) ? 2 : 1;
  const sub = args[i];
  const rest = args.slice(i + 1);
  if (!sub || sub === '--version' || GIT_READ_ONLY.has(sub)) return null;
  if (GIT_CONDITIONAL[sub]?.(rest)) return null;
  return `Raw \`git ${sub}\` is blocked here: GitButler owns version-control writes. Use \`but\` instead (see the gitbutler skill), e.g. \`but commit -b <branch> -m "…" <ids>\`, \`but amend\`, \`but push <top-branch>\`, \`but pull\`, \`but discard <id>\`.`;
}

const HEREDOC = /<<-?\s*(['"]?)(\w+)\1([^\n]*)\n([\s\S]*?)\n\s*\2[ \t]*(?=\n|$)/g;

// Returns a denial reason, or null if the command is allowed.
export function check(command) {
  // Heredoc bodies are data, unless a shell in the command reads them from stdin (`bash <<EOF`, `cat <<EOF | sh`).
  const bodies = [];
  const stripped = command.replace(HEREDOC, (_, _q, _tag, rest, body) => { bodies.push(body); return rest; });
  let shellReadsStdin = false;
  for (const seg of segments(stripped)) {
    let t = seg;
    // Drop env assignments, wrappers and the wrappers' own flags (`env -i`, `sudo -E`, `time -p`).
    while (t.length && (/^[A-Za-z_][A-Za-z0-9_]*=/.test(t[0]) || WRAPPERS.has(t[0].split('/').pop()))) {
      const wrapper = t[0];
      t = t.slice(1);
      if (wrapper === 'rtk' && t[0] === 'proxy') t = t.slice(1);
      while (t.length && t[0].startsWith('-')) t = t.slice(1);
    }
    if (!t.length) continue;
    const bin = t[0].split('/').pop();
    if (SHELLS.has(bin)) {
      // `bash -c "…"`, `bash -lc "…"`, `sh -e -c "…"`: the command string follows the flags.
      const flags = t.slice(1).findIndex((a) => !a.startsWith('-'));
      const opts = t.slice(1, flags === -1 ? undefined : flags + 1);
      if (opts.some((a) => /^-[a-zA-Z]*c[a-zA-Z]*$/.test(a)) && flags !== -1) {
        const nested = check(t[flags + 1]);
        if (nested) return nested;
      } else if (flags === -1) shellReadsStdin = true;
      continue;
    }
    if (bin === 'git') {
      const reason = checkGit(t.slice(1));
      if (reason) return reason;
    } else if (bin === 'but') {
      let i = 1;
      while (i < t.length && t[i].startsWith('-')) i += t[i] === '-C' || t[i] === '--current-dir' ? 2 : 1;
      if (t[i] === 'land') return `\`but land\` bypasses review. ${MERGE_REASON}`;
      if (t[i] === 'teardown') return '`but teardown` leaves GitButler mode. Ask the human to do it.';
    } else if (bin === 'gh') {
      if (t[1] === 'pr' && t[2] === 'create') return 'Use `but pr new <top-branch> --draft -t`: only GitButler sets stack bases correctly.';
      if (t[1] === 'pr' && t[2] === 'merge') return MERGE_REASON;
      if (t[1] === 'api' && t.some((a) => /pulls\/\d+\/merge\b/.test(a))) return MERGE_REASON;
    }
  }
  if (shellReadsStdin) for (const body of bodies) {
    const nested = check(body);
    if (nested) return nested;
  }
  return null;
}

async function main() {
  let input = '';
  for await (const chunk of process.stdin) input += chunk;
  let command;
  try {
    const data = JSON.parse(input);
    if (data.tool_name !== 'Bash') return;
    command = String(data.tool_input?.command ?? '');
  } catch {
    return; // Fail open: this guard is a convenience, CI and humans are the real gates.
  }
  const reason = check(command);
  if (reason) {
    process.stdout.write(JSON.stringify({
      hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny', permissionDecisionReason: reason },
    }));
  }
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) main();
