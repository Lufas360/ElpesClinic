import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { areas, ownersFor, parseCodeowners, toRegex } from './codeowners.mjs';

test('patterns follow gitignore semantics', () => {
  assert.ok(toRegex('*').test('any/file.ts'));
  assert.ok(toRegex('*.css').test('web/src/app.css'));
  assert.ok(toRegex('/docs/engineering/').test('docs/engineering/lessons/x.md'));
  assert.ok(!toRegex('/docs/engineering/').test('other/docs/engineering/x.md'));
  assert.ok(toRegex('AGENTS.md').test('AGENTS.md'));
  assert.ok(toRegex('apps/**/api/').test('apps/web/src/api/client.ts'));
  assert.ok(!toRegex('/scripts/').test('scriptsx/a.mjs'));
  assert.ok(toRegex('docs/*').test('docs/a.md'));
  assert.ok(!toRegex('docs/*').test('docs/build/a.md'));
});

const rules = parseCodeowners(`
# comment
*            @lead
/web/        @front   # inline comment
/web/api/    @front @back
/docs/       @lead
`);

test('last matching rule wins', () => {
  assert.deepEqual(ownersFor(rules, 'README.md'), ['lead']);
  assert.deepEqual(ownersFor(rules, 'web/App.tsx'), ['front']);
  assert.deepEqual(ownersFor(rules, 'web/api/x.ts'), ['front', 'back']);
});

const review = (login, state, commit = 'head') => ({ user: { login }, state, commit_id: commit });

test('areas are pending until a non-author owner approves', () => {
  const paths = ['web/App.tsx', 'web/api/x.ts'];
  const pending = areas(rules, paths, { author: 'front', reviews: [], headSha: 'head' });
  assert.deepEqual(pending.map((a) => a.status), ['author-owned', 'pending']);
  const approved = areas(rules, paths, { author: 'front', reviews: [review('back', 'APPROVED')], headSha: 'head' });
  assert.deepEqual(approved.map((a) => a.status), ['author-owned', 'approved']);
});

test('older approvals and later comments are distinguished', () => {
  const opts = { author: 'x', headSha: 'new' };
  const older = areas(rules, ['web/App.tsx'], { ...opts, reviews: [review('front', 'APPROVED', 'old')] });
  assert.equal(older[0].status, 'approved-earlier-commit');
  const commented = areas(rules, ['web/App.tsx'], { ...opts, reviews: [review('front', 'APPROVED', 'new'), review('front', 'COMMENTED', 'new')] });
  assert.equal(commented[0].status, 'approved');
  const changed = areas(rules, ['web/App.tsx'], { ...opts, reviews: [review('front', 'APPROVED'), review('front', 'CHANGES_REQUESTED')] });
  assert.equal(changed[0].status, 'pending');
});

test('the repository CODEOWNERS parses and owns the process files', () => {
  const repoRules = parseCodeowners(readFileSync(new URL('../../.github/CODEOWNERS', import.meta.url), 'utf8'));
  for (const path of ['AGENTS.md', '.github/workflows/codeowners.yml', 'scripts/ci/merge-audit.mjs', 'docs/engineering/lessons/x.md', '.agents/skills/build-checkpoint/SKILL.md']) {
    assert.deepEqual(ownersFor(repoRules, path), ['Lufas360'], path);
  }
});
