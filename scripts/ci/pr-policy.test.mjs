import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { countedLines, evaluate, isCodeFile, isUiFile } from './pr-policy.mjs';

const template = readFileSync(new URL('../../.github/pull_request_template.md', import.meta.url), 'utf8');

const filled = `## Checkpoint

Linear: TEE-40 · Checkpoint 2 of 4 · Spec: specs/features/TEE-40-app-shell.md

Adds the sidebar.

## Changes

- Sidebar

## Gate evidence

- [x] G1 Behavior: PASS: \`npm run gate\` on abc1234; tests: src/nav.test.tsx
- [x] G2 UI: PASS: 4 state pairs, desktop + mobile (2 rounds)
- [x] G3 Reviews: PASS: A opus APPROVE (round 2) · B gpt-5.5 APPROVE (round 2); rebuttals: none
- [x] G4a Author: I ran it and compared it with the reference

## Review notes

Stack footer added by GitButler below.

---
This is part of a stack managed by GitButler.
`;

const base = {
  title: 'feat(web): add sidebar navigation (TEE-40)',
  body: filled,
  headRefName: 'tee-40/2-sidebar-nav',
  baseRefName: 'tee-40/1-app-skeleton',
  files: [{ path: 'src/nav/Sidebar.tsx', additions: 120, deletions: 4 }],
  openHeads: ['tee-40/1-app-skeleton'],
};

test('a filled-in PR passes', () => {
  assert.deepEqual(evaluate(base), { errors: [], warnings: [] });
});

test('the untouched template fails on every gate', () => {
  const { errors } = evaluate({ ...base, body: template });
  assert.ok(errors.some((e) => e.includes('Checkpoint')));
  for (const gate of ['G1', 'G2', 'G3']) assert.ok(errors.some((e) => e.startsWith(`${gate} evidence still contains`)), gate);
  assert.ok(errors.includes('G4a is not checked.'));
});

test('title needs a conventional type and a TEE suffix', () => {
  assert.equal(evaluate({ ...base, title: 'Add sidebar' }).errors.length, 1);
  assert.equal(evaluate({ ...base, title: 'feat: add sidebar' }).errors.length, 1);
  assert.equal(evaluate({ ...base, title: 'fix(api/calendar): handle 409 (TEE-12)' }).errors.length, 0);
});

test('missing Linear ID in both title and branch is its own error', () => {
  const { errors } = evaluate({ ...base, title: 'feat: x', headRefName: 'my-branch' });
  assert.ok(errors.some((e) => e.startsWith('No Linear ID')));
});

test('checked gate with a leftover placeholder fails', () => {
  const body = filled.replace('on abc1234', 'on <commit>');
  assert.deepEqual(evaluate({ ...base, body }).errors, ['G1 evidence still contains a `<…>` placeholder.']);
});

test('G2 may be N/A only when no UI files changed', () => {
  const logic = [{ path: 'server/calendar.ts', additions: 10, deletions: 0 }];
  for (const box of [' ', 'x']) {
    const body = filled.replace(/- \[x\] G2.*$/m, `- [${box}] G2 UI: N/A: logic-only`);
    assert.deepEqual(evaluate({ ...base, body, files: logic }).errors, []);
    assert.deepEqual(evaluate({ ...base, body }).errors, ["G2 can't be N/A: this PR changes UI files."]);
  }
});

test('passing lines may mention N/A details, earlier rounds and links', () => {
  const body = filled
    .replace('tests: src/nav.test.tsx', 'tests: N/A: refactor only')
    .replace('(2 rounds)', '(3 rounds; round 1 INVALID) see <https://example.com/run>')
    .replace('rebuttals: none', 'rebuttals: none (round 1 CHANGES resolved)');
  assert.deepEqual(evaluate({ ...base, body }).errors, []);
});

test('G1 may be N/A only without executable code', () => {
  const body = filled.replace(/- \[x\] G1.*$/m, '- [ ] G1 Behavior: N/A: no executable code').replace(/- \[x\] G2.*$/m, '- [ ] G2 UI: N/A: logic-only');
  const nonCode = ['docs/x.md', '.gitignore', '.github/CODEOWNERS', '.agents/skills/x/schema.json', '.github/workflows/a.yml'];
  assert.deepEqual(evaluate({ ...base, body, files: nonCode.map((path) => ({ path, additions: 1, deletions: 0 })) }).errors, []);
  assert.deepEqual(evaluate({ ...base, body, files: [{ path: 'scripts/x.mjs', additions: 10, deletions: 0 }] }).errors, ["G1 can't be N/A: this PR changes executable code."]);
  assert.ok(isCodeFile('package.json') && isCodeFile('src/a.tsx') && !isCodeFile('tsconfig.json'));
});

test('checked gates must lead with a current PASS', () => {
  const errs = (from, to) => evaluate({ ...base, body: filled.replace(from, to) }).errors;
  assert.deepEqual(errs('PASS: `npm run gate` on abc1234', 'node --test failed on abc1234 (1 failing test)'), ['G1 must start with its current verdict, `PASS`.']);
  assert.deepEqual(errs('PASS: `npm run gate` on abc1234', 'PASS: node --test failed on abc1234'), ['G1 reports a failing result outside parentheses.']);
  assert.deepEqual(errs('PASS: 4 state pairs', 'CHANGES (round 2; round 1 PASS)'), ['G2 must start with its current verdict, `PASS`.']);
  assert.deepEqual(errs('A opus APPROVE (round 2)', 'A opus CHANGES (round 2; round 1 APPROVE)'), ['G3 reports a failing result outside parentheses.']);
  assert.deepEqual(errs('A opus APPROVE (round 2) · ', ''), ['G3 needs `APPROVE` from both reviewers.']);
  assert.deepEqual(errs('tests: src/nav.test.tsx', 'tests: src/failure.test.ts, `failing-login` case'), []);
  assert.deepEqual(errs('desktop + mobile', 'no visual changes'), []);
  assert.deepEqual(errs('tests: src/nav.test.tsx', 'tests: failed Google write shows retry'), []);
  assert.deepEqual(errs('rebuttals: none', 'rebuttals: links resolve from `.agents/skills/<name>/`'), []);
  assert.deepEqual(errs('- [x] G4a Author: I ran it', '- [x] G4a Author: N/A'), ["G4a can't be N/A."]);
});

test('size and orphaned base are warnings, not errors', () => {
  const r = evaluate({ ...base, baseRefName: 'gone', files: [{ path: 'src/a.ts', additions: 500, deletions: 0 }] });
  assert.equal(r.errors.length, 0);
  assert.equal(r.warnings.length, 2);
});

test('lockfiles, snapshots and vendored skills are not counted', () => {
  assert.equal(countedLines([
    { path: 'package-lock.json', additions: 5000, deletions: 0 },
    { path: 'src/__snapshots__/a.snap', additions: 300, deletions: 0 },
    { path: '.agents/skills/gitbutler/SKILL.md', additions: 900, deletions: 0 },
    { path: 'src/a.ts', additions: 10, deletions: 2 },
  ]), 12);
});

test('backend lockfile, migrations and generated API files are not counted', () => {
  assert.equal(countedLines([
    { path: 'backend/uv.lock', additions: 900, deletions: 0 },
    { path: 'backend/apps/contacts/migrations/0001_initial.py', additions: 400, deletions: 0 },
    { path: 'backend/openapi.json', additions: 700, deletions: 0 },
    { path: 'src/api/schema.d.ts', additions: 600, deletions: 0 },
    { path: 'backend/apps/contacts/models.py', additions: 7, deletions: 1 },
    { path: 'backend/apps/contacts/migrations/__init__.py', additions: 1, deletions: 0 },
  ]), 9);
});

test('UI file detection ignores tests', () => {
  assert.ok(isUiFile('src/App.tsx'));
  assert.ok(isUiFile('frontend-preview/app.js'));
  assert.ok(!isUiFile('src/App.test.tsx'));
  assert.ok(!isUiFile('e2e/board.spec.ts'));
  assert.ok(!isUiFile('server/api.ts'));
});
