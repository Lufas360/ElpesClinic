#!/usr/bin/env node
// CODEOWNERS for GitHub Free private repos, where GitHub neither requests nor enforces code owners.
// Report:  node scripts/ci/codeowners.mjs --pr <n>            (each owned area and whether an owner approved)
// Request: node scripts/ci/codeowners.mjs --pr <n> --request  (ask owners who haven't approved for a review)
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { arg, gh, ghJson, ghList, latestReviews, repo, summary } from './lib/github.mjs';

export function parseCodeowners(text) {
  return text
    .split('\n')
    .map((l) => l.replace(/(^|\s)#.*$/, '').trim())
    .filter(Boolean)
    .map((l) => {
      const [pattern, ...owners] = l.split(/\s+/);
      return { pattern, re: toRegex(pattern), owners: owners.map((o) => o.replace(/^@/, '')) };
    });
}

// Gitignore-style CODEOWNERS pattern → RegExp.
export function toRegex(pattern) {
  let p = pattern;
  const anchored = p.startsWith('/') || p.replace(/\/$/, '').includes('/');
  p = p.replace(/^\//, '').replace(/\/$/, '');
  let re = '';
  for (let i = 0; i < p.length; i++) {
    const c = p[i];
    if (c === '*' && p[i + 1] === '*') {
      if (p[i + 2] === '/') { re += '(?:.*/)?'; i += 2; } else { re += '.*'; i += 1; }
    } else if (c === '*') re += '[^/]*';
    else if (c === '?') re += '[^/]';
    else re += c.replace(/[.+^${}()|[\]\\]/g, '\\$&');
  }
  // As on GitHub, `docs/*` owns files directly in docs/, not nested ones; other patterns also own everything below them.
  const below = /(^|\/)\*$/.test(p) ? '' : '(?:/.*)?';
  return new RegExp(`${anchored ? '^' : '^(?:.*/)?'}${re}${below}$`);
}

// Last matching rule wins, as on GitHub. Returns [] for unowned paths.
export function ownersFor(rules, path) {
  let owners = [];
  for (const r of rules) if (r.re.test(path)) owners = r.owners;
  return owners;
}

// Groups changed files by owner set and decides whether each area is approved.
export function areas(rules, paths, { author, reviews, headSha }) {
  const latest = latestReviews(reviews);
  const byOwners = new Map();
  for (const path of paths) {
    const owners = ownersFor(rules, path);
    if (!owners.length) continue;
    const key = owners.join(' ');
    if (!byOwners.has(key)) byOwners.set(key, { owners, files: [] });
    byOwners.get(key).files.push(path);
  }
  return [...byOwners.values()].map((a) => {
    const others = a.owners.filter((o) => o.toLowerCase() !== author.toLowerCase());
    const approvals = others.map((o) => latest.get(o.toLowerCase())).filter((r) => r?.state === 'APPROVED');
    const status = !others.length
      ? 'author-owned'
      : approvals.length
        ? approvals.some((r) => r.commit === headSha) ? 'approved' : 'approved-earlier-commit'
        : 'pending';
    return { ...a, others, status, approvedBy: approvals.map((r) => r.login) };
  });
}

function main() {
  const pr = arg('pr');
  if (!pr || pr === true) throw new Error('Usage: codeowners.mjs --pr <number> [--request]');
  const r = repo();
  const rules = parseCodeowners(readFileSync('.github/CODEOWNERS', 'utf8'));
  const info = ghJson(['pr', 'view', String(pr), '-R', r, '--json', 'author,headRefOid']);
  const paths = ghList(`repos/${r}/pulls/${pr}/files`).map((f) => f.filename);
  const reviews = ghList(`repos/${r}/pulls/${pr}/reviews`);
  const result = areas(rules, paths, { author: info.author.login, reviews, headSha: info.headRefOid });

  const icon = { approved: '✅', 'approved-earlier-commit': '✅', 'author-owned': '➖', pending: '⏳' };
  const lines = [`### Codeowners #${pr}`, '', '| Area owners | Status | Files |', '| --- | --- | --- |'];
  for (const a of result) {
    const status = a.status === 'author-owned' ? 'author owns it; maintainer review covers it' : a.status.replaceAll('-', ' ');
    lines.push(`| ${a.owners.map((o) => `@${o}`).join(' ')} | ${icon[a.status]} ${status}${a.approvedBy.length ? ` (${a.approvedBy.join(', ')})` : ''} | ${a.files.length} |`);
  }
  if (!result.length) lines.push('| none | no owned paths changed | |');
  summary(lines.join('\n'));

  if (arg('request')) {
    const requested = new Set(ghJson(['api', `repos/${r}/pulls/${pr}/requested_reviewers`]).users.map((u) => u.login.toLowerCase()));
    const toRequest = [...new Set(result.filter((a) => a.status === 'pending').flatMap((a) => a.others))]
      .filter((o) => !o.includes('/') && !requested.has(o.toLowerCase()));
    for (const login of toRequest) {
      try {
        gh(['api', '-X', 'POST', `repos/${r}/pulls/${pr}/requested_reviewers`, '-f', `reviewers[]=${login}`]);
        console.log(`Requested review from @${login}`);
      } catch (e) {
        console.log(`::warning::Could not request review from @${login}: ${String(e.stderr || e.message).trim()}`);
      }
    }
  }
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) main();
