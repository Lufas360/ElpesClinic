// Thin wrapper over the GitHub CLI, so the same scripts run in CI (GH_TOKEN) and locally (`gh auth login`).
import { execFileSync } from 'node:child_process';
import { appendFileSync } from 'node:fs';

export function gh(args, { input } = {}) {
  return execFileSync('gh', args, { encoding: 'utf8', input, stdio: ['pipe', 'pipe', 'pipe'] });
}

export const ghJson = (args) => JSON.parse(gh(args));

// Every element across all pages of a list endpoint.
export function ghList(path) {
  return gh(['api', '--paginate', path, '--jq', '.[]'])
    .split('\n')
    .filter(Boolean)
    .map((line) => JSON.parse(line));
}

export function repo() {
  return process.env.GITHUB_REPOSITORY || gh(['repo', 'view', '--json', 'nameWithOwner', '--jq', '.nameWithOwner']).trim();
}

export function arg(name) {
  const i = process.argv.indexOf(`--${name}`);
  if (i === -1) return undefined;
  const next = process.argv[i + 1];
  return next && !next.startsWith('--') ? next : true;
}

// Latest decisive review per reviewer. A COMMENTED review doesn't replace an approval or a change request.
export function latestReviews(reviews) {
  const latest = new Map();
  for (const r of reviews) {
    if (!['APPROVED', 'CHANGES_REQUESTED', 'DISMISSED'].includes(r.state)) continue;
    latest.set(r.user.login.toLowerCase(), { login: r.user.login, state: r.state, commit: r.commit_id });
  }
  return latest;
}

export function summary(markdown) {
  console.log(markdown);
  if (process.env.GITHUB_STEP_SUMMARY) appendFileSync(process.env.GITHUB_STEP_SUMMARY, `${markdown}\n`);
}
