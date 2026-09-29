#!/usr/bin/env node
// Soft-gate audit (GitHub Free has no branch protection). It flags pushes to main that didn't come
// from a PR the maintainers approved, and PRs merged into another PR's branch.
// Usage: node scripts/ci/merge-audit.mjs --sha <main-commit>  (push to main: audits merged PRs whose base is main)
//        node scripts/ci/merge-audit.mjs --pr <merged-pr>      (merged PR whose base isn't main, e.g. a native GitHub stack)
// Env: MAINTAINERS (comma- or space-separated logins), ACTOR (who pushed).
import { pathToFileURL } from 'node:url';
import { arg, gh, ghJson, ghList, latestReviews, repo, summary } from './lib/github.mjs';

const LABEL = 'merged-without-gate';

// Problems with a merged PR. `inMain` is whether its head reached main (always true for base main; true for
// every PR of a stack that GitHub merged natively in one go).
export function auditMerge({ pr, reviews, maintainers, inMain = pr.base.ref === 'main' }) {
  const problems = [];
  const lower = maintainers.map((m) => m.toLowerCase());
  const author = pr.user.login.toLowerCase();
  const mergedBy = pr.merged_by?.login;
  if (!inMain) problems.push(`Merged into \`${pr.base.ref}\` without reaching \`main\`. Land stacks bottom-up into \`main\`.`);
  if (mergedBy && !lower.includes(mergedBy.toLowerCase())) problems.push(`Merged by @${mergedBy}, who isn't a maintainer.`);
  const approvers = [...latestReviews(reviews).values()].filter(
    (r) => r.state === 'APPROVED' && lower.includes(r.login.toLowerCase()) && r.login.toLowerCase() !== author,
  );
  const soleMaintainerSelfMerge = lower.includes(author) && lower.length === 1;
  if (!soleMaintainerSelfMerge) {
    if (!approvers.length) problems.push('No maintainer approval (G4c).');
    else if (!approvers.some((r) => r.commit === pr.head.sha)) problems.push('Maintainer approval was on an older commit, not the merged head.');
  }
  return problems;
}

function flagPr(r, number, problems) {
  const body = [
    `**Merge audit:** this PR reached its base without passing the gates ([workflow §4](https://github.com/${r}/blob/main/docs/engineering/workflow.md#4-merge)).`,
    '',
    ...problems.map((p) => `- ${p}`),
    '',
    'A maintainer should review the merged change and decide whether to keep or revert it.',
  ].join('\n');
  gh(['pr', 'comment', String(number), '-R', r, '--body', body]);
  gh(['pr', 'edit', String(number), '-R', r, '--add-label', LABEL]);
}

function main() {
  const r = repo();
  const maintainers = (process.env.MAINTAINERS || 'Lufas360').split(/[\s,]+/).filter(Boolean);
  const sha = arg('sha');
  let number = arg('pr');

  if (sha && sha !== true) {
    const merged = ghJson(['api', `repos/${r}/commits/${sha}/pulls`]).filter((p) => p.merged_at);
    if (!merged.length) {
      const actor = process.env.ACTOR || 'unknown';
      gh(['issue', 'create', '-R', r, '--label', LABEL, '--title', `Direct push to main: ${sha.slice(0, 7)}`, '--body',
        `@${actor} pushed ${sha} to \`main\` without a pull request. Only maintainers merge, through reviewed PRs (docs/engineering/workflow.md §4). Cc ${maintainers.map((m) => `@${m}`).join(' ')}.`]);
      summary(`### Merge audit: ❌ direct push ${sha.slice(0, 7)} by @${actor}; issue opened`);
      return;
    }
    // PRs with another base are audited by their own `pull_request: closed` run.
    for (const p of merged.filter((p) => p.base.ref === 'main')) audit(r, p.number, maintainers, true);
    return;
  }
  if (!number || number === true) throw new Error('Usage: merge-audit.mjs --sha <commit> | --pr <number>');
  audit(r, number, maintainers);
}

function audit(r, number, maintainers, inMain) {
  const pr = ghJson(['api', `repos/${r}/pulls/${number}`]);
  if (inMain === undefined) {
    const { status } = ghJson(['api', `repos/${r}/compare/main...${pr.head.sha}`]);
    inMain = status === 'identical' || status === 'behind';
  }
  const problems = auditMerge({ pr, reviews: ghList(`repos/${r}/pulls/${number}/reviews`), maintainers, inMain });
  if (problems.length) flagPr(r, number, problems);
  summary(`### Merge audit #${number}: ${problems.length ? `❌ ${problems.join(' ')}` : '✅ passed the gates'}`);
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) main();
