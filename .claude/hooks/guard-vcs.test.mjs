import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { check, segments } from './guard-vcs.mjs';

const denied = [
  'git commit -m "x"',
  'git push origin main',
  'git checkout -b feature',
  'git add .',
  'git reset --hard HEAD~1',
  'git -C ../other commit -m x',
  'git -c user.name=x rebase main',
  'cd src && git stash',
  'npm test; git push',
  'rtk git commit -m "x"',
  'FOO=1 git merge main',
  'bash -c "git push --force"',
  'bash -lc "git push origin main"',
  'sh -e -c "cd x && git commit -m y"',
  'env -i git push origin main',
  '/usr/bin/env git commit -m x',
  'sudo -E git reset --hard',
  'git branch -D old',
  'git branch new-feature',
  'git config user.email a@b.c',
  'git tag v1',
  'git remote add up url',
  'git clean -fd',
  'git revert HEAD',
  'but land my-branch',
  'but -C . land my-branch',
  'but --json land x',
  'rtk proxy git push',
  'git branch -D old --merged main',
  'but --current-dir . land x',
  "bash <<'EOF'\ngit push origin main\nEOF",
  'cat <<EOF | bash\ngit commit -m x\nEOF',
  'sh -s <<EOF\ngit push\nEOF',
  'but teardown',
  'gh pr create --title x',
  'gh pr merge 12 --merge',
  'gh api -X PUT repos/o/r/pulls/12/merge',
];

const allowed = [
  'git status',
  'git log --oneline -5',
  'git diff origin/main...HEAD',
  'git -C ../repo log',
  'git show HEAD:README.md',
  'git fetch origin',
  'git branch --show-current',
  'git branch -a',
  'git stash list',
  'git remote -v',
  'git config --get user.email',
  'git worktree list',
  'git diff a b | git patch-id --stable',
  'rtk git status',
  'but commit -b tee-1/1-x -m "fix; then git push later"',
  'but pr new tee-5/4-pr-gates --draft -t',
  'but push tee-5/4-pr-gates',
  'gh pr view 3 --json body',
  'gh pr checks 3',
  'echo "git commit"',
  'grep -r "git push" docs',
  'node --test scripts/ci',
  'bash scripts/setup.sh',
  'env -i PATH=/bin node --version',
  'git branch --merged main',
  'git branch --contains HEAD',
  "cat > notes.md <<'EOF'\ngit push origin main\nEOF",
  'cat <<EOF | wc -l\ngit commit -m x\nEOF',
];

for (const cmd of denied) test(`denies: ${cmd}`, () => assert.ok(check(cmd), cmd));
for (const cmd of allowed) test(`allows: ${cmd}`, () => assert.equal(check(cmd), null, cmd));

test('segments honour quotes and operators', () => {
  assert.deepEqual(segments('a "b; c" && d | e'), [['a', 'b; c'], ['d'], ['e']]);
});

test('hook prints a deny decision for Bash and nothing otherwise', () => {
  const script = fileURLToPath(new URL('./guard-vcs.mjs', import.meta.url));
  const run = (payload) => execFileSync('node', [script], { input: JSON.stringify(payload) }).toString();
  const out = JSON.parse(run({ tool_name: 'Bash', tool_input: { command: 'git push' } }));
  assert.equal(out.hookSpecificOutput.permissionDecision, 'deny');
  assert.equal(run({ tool_name: 'Bash', tool_input: { command: 'git status' } }), '');
  assert.equal(run({ tool_name: 'Read', tool_input: { file_path: 'x' } }), '');
});
