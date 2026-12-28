@AGENTS.md

## Claude Code specifics

- Skills load from `.claude/skills`, a symlink to `.agents/skills`. Invoke them by name: `/plan-checkpoints`, `/build-checkpoint`, `/review-gates`, `/maintainer-review`, `/gitbutler`.
- `.claude/settings.json` registers a hook that blocks raw git writes, `gh pr create`, `gh pr merge` and `but land`. The denial message names the `but` command to use instead. Don't work around it. Maintainers merge by typing the printed `! gh pr merge …` command themselves.
- For an optional AI review, use subagents with fresh context. Give them only the diff, the spec, the reference and the rules, never your reasoning.
