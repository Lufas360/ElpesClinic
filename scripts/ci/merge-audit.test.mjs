import { test } from 'node:test';
import assert from 'node:assert/strict';
import { auditMerge } from './merge-audit.mjs';

const pr = (over = {}) => ({ user: { login: 'dev' }, merged_by: { login: 'Lufas360' }, base: { ref: 'main' }, head: { sha: 'h2' }, ...over });
const review = (login, state, commit = 'h2') => ({ user: { login }, state, commit_id: commit });

test('maintainer approval on the merged head passes', () => {
  assert.deepEqual(auditMerge({ pr: pr(), reviews: [review('Lufas360', 'APPROVED')], maintainers: ['Lufas360'] }), []);
});

test('no maintainer approval is flagged', () => {
  const problems = auditMerge({ pr: pr(), reviews: [review('peer', 'APPROVED')], maintainers: ['Lufas360'] });
  assert.deepEqual(problems, ['No maintainer approval (G4c).']);
});

test('stale approval is flagged', () => {
  const problems = auditMerge({ pr: pr(), reviews: [review('Lufas360', 'APPROVED', 'h1')], maintainers: ['Lufas360'] });
  assert.deepEqual(problems, ['Maintainer approval was on an older commit, not the merged head.']);
});

test('a native stack merge that reached main is not flagged for its base', () => {
  const upper = pr({ base: { ref: 'tee-1/1-x' } });
  assert.deepEqual(auditMerge({ pr: upper, reviews: [review('Lufas360', 'APPROVED')], maintainers: ['Lufas360'], inMain: true }), []);
});

test('merged by a non-maintainer and into a stack branch are flagged', () => {
  const problems = auditMerge({
    pr: pr({ merged_by: { login: 'dev' }, base: { ref: 'tee-1/1-x' } }),
    reviews: [review('Lufas360', 'APPROVED')],
    maintainers: ['Lufas360'],
  });
  assert.equal(problems.length, 2);
});

test('a sole maintainer may merge their own PR; with a delegate, the other maintainer must approve', () => {
  const own = pr({ user: { login: 'Lufas360' } });
  assert.deepEqual(auditMerge({ pr: own, reviews: [], maintainers: ['Lufas360'] }), []);
  assert.deepEqual(auditMerge({ pr: own, reviews: [], maintainers: ['Lufas360', 'delegate'] }), ['No maintainer approval (G4c).']);
  assert.deepEqual(auditMerge({ pr: own, reviews: [review('delegate', 'APPROVED')], maintainers: ['Lufas360', 'delegate'] }), []);
});
