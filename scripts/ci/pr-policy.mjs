#!/usr/bin/env node
// Checks a PR against docs/engineering/workflow.md: title, Linear ID and gate evidence (errors);
// size and stack base (warnings). Usage: node scripts/ci/pr-policy.mjs --pr <number>
import { pathToFileURL } from 'node:url';
import { arg, ghJson, ghList, repo, summary } from './lib/github.mjs';

export const SIZE_WARN = 400;
const TITLE = /^(feat|fix|refactor|test|docs|chore|ci|perf|build|revert)(\([\w./ -]+\))?!?: \S.* \(TEE-\d+\)$/;
// Template placeholders like <commit>; code spans (`.agents/skills/<name>/`) and autolinks don't count.
const hasPlaceholder = (text) => /<(?!!--|https?:\/\/|mailto:)[^<>\n]+>/.test(text.replace(/`[^`\n]*`/g, ''));
const NOT_COUNTED = [
  /(^|\/)(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|bun\.lockb?|uv\.lock)$/,
  // Generated: Django migrations, the OpenAPI schema and the types made from it.
  /(^|\/)migrations\/\d{4}_\w+\.py$/,
  /^backend\/openapi\.json$/,
  /^src\/api\/schema\.d\.ts$/,
  /\.snap$/,
  /(^|\/)__snapshots__\//,
  /\.min\.(js|css)$/,
  /^\.agents\/skills\/gitbutler\//,
];

export const isUiFile = (path) =>
  !/(^|\/)(tests?|e2e|__tests__)\/|\.(test|spec)\./.test(path) &&
  (/\.(tsx|jsx|css|scss|html|svg)$/.test(path) || path.startsWith('frontend-preview/'));

// Executable code that G1 must cover. Docs, config, templates, schemas and workflow YAML are not.
export const isCodeFile = (path) => /\.(c|m)?[jt]sx?$|\.(css|scss|html|sql|py|sh)$|(^|\/)package\.json$/.test(path);

export const countedLines = (files) =>
  files.filter((f) => !NOT_COUNTED.some((re) => re.test(f.path))).reduce((n, f) => n + f.additions + f.deletions, 0);

// Verdict words, ignoring code spans and paths (a test named `failure.test.ts` isn't a failure).
const failing = (text) => {
  const words = text.replace(/`[^`]*`/g, '').replace(/\S*[/.]\S*/g, '');
  return /\b(CHANGES|INVALID)\b/.test(words) || /\bfail(s|ed|ing)?\b/i.test(words);
};

function section(body, heading) {
  const m = body.match(new RegExp(`^## ${heading}\\s*$([\\s\\S]*?)(?=^## |(?![\\s\\S]))`, 'm'));
  return m ? m[1].replace(/<!--[\s\S]*?-->/g, '') : null;
}

export function evaluate({ title, body, headRefName, baseRefName, files, openHeads }) {
  const errors = [];
  const warnings = [];
  body = body || '';

  if (!TITLE.test(title)) errors.push('Title must be `type(scope): summary (TEE-<n>)`, e.g. `feat(web): add app shell (TEE-40)`.');
  if (!/TEE-\d+/i.test(`${title} ${headRefName}`)) errors.push('No Linear ID (TEE-<n>) in the title or branch name.');

  const checkpoint = section(body, 'Checkpoint');
  if (checkpoint === null) errors.push('Missing `## Checkpoint` section (use .github/pull_request_template.md).');
  else if (!/TEE-\d+/.test(checkpoint) || hasPlaceholder(checkpoint.split('\n').find((l) => /Linear:/.test(l)) || '<missing>'))
    errors.push('`## Checkpoint` must name the Linear issue and the checkpoint position (no `<…>` placeholders).');

  const evidence = section(body, 'Gate evidence');
  if (evidence === null) {
    errors.push('Missing `## Gate evidence` section (use .github/pull_request_template.md).');
  } else {
    // A gate may be N/A only when it doesn't apply: G1 for docs-only changes, G2 when no UI files changed.
    const mayBeNA = { G1: !files.some((f) => isCodeFile(f.path)), G2: !files.some((f) => isUiFile(f.path)) };
    for (const gate of ['G1', 'G2', 'G3', 'G4a']) {
      const line = evidence.split('\n').find((l) => new RegExp(`^\\s*[-*] \\[[ xX]\\] ${gate}\\b`).test(l));
      if (!line) { errors.push(`Gate evidence has no ${gate} line.`); continue; }
      if (hasPlaceholder(line)) { errors.push(`${gate} evidence still contains a \`<…>\` placeholder.`); continue; }
      const result = line.replace(/^\s*[-*] \[[ xX]\] G\w+[^:]*:\s*/, '');
      if (result.startsWith('N/A')) {
        const why = { G1: 'this PR changes executable code', G2: 'this PR changes UI files' }[gate];
        if (!mayBeNA[gate]) errors.push(why ? `${gate} can't be N/A: ${why}.` : `${gate} can't be N/A.`);
        continue;
      }
      if (!/\[[xX]\]/.test(line)) { errors.push(`${gate} is not checked.`); continue; }
      if (gate === 'G4a') continue;
      // The current verdict leads the first clause; earlier rounds (in parentheses) and details after `;` are ignored.
      const current = result.replace(/\([^)]*\)/g, '').split(';')[0];
      if (!/^PASS\b/.test(current)) errors.push(`${gate} must start with its current verdict, \`PASS\`.`);
      else if (failing(current)) errors.push(`${gate} reports a failing result outside parentheses.`);
      else if (gate === 'G3' && (current.match(/\bAPPROVE\b/g) || []).length < 2) errors.push('G3 needs `APPROVE` from both reviewers.');
    }
  }

  const lines = countedLines(files);
  if (lines > SIZE_WARN) warnings.push(`${lines} changed lines (> ${SIZE_WARN}). Could this checkpoint be split so it reviews in minutes?`);
  if (baseRefName !== 'main' && !openHeads.includes(baseRefName))
    warnings.push(`Base \`${baseRefName}\` is neither \`main\` nor the head of an open PR. Is the stack orphaned? Run \`but pull\`.`);
  return { errors, warnings };
}

function main() {
  const pr = arg('pr');
  if (!pr || pr === true) throw new Error('Usage: pr-policy.mjs --pr <number>');
  const r = repo();
  const data = ghJson(['pr', 'view', String(pr), '-R', r, '--json', 'title,body,headRefName,baseRefName']);
  const files = ghList(`repos/${r}/pulls/${pr}/files`).map((f) => ({ path: f.filename, additions: f.additions, deletions: f.deletions }));
  const openHeads = ghJson(['pr', 'list', '-R', r, '--state', 'open', '--limit', '200', '--json', 'headRefName']).map((p) => p.headRefName);
  const { errors, warnings } = evaluate({ ...data, files, openHeads });

  const lines = [`### pr-policy #${pr}: ${errors.length ? 'failed' : 'passed'}`];
  for (const e of errors) lines.push(`- ❌ ${e}`);
  for (const w of warnings) lines.push(`- ⚠️ ${w}`);
  summary(lines.join('\n'));
  if (process.env.GITHUB_ACTIONS) for (const w of warnings) console.log(`::warning::${w}`);
  process.exitCode = errors.length ? 1 : 0;
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) main();
