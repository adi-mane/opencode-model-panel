# opencode-model-panel

Send work from Claude Code to other models through
[opencode](https://opencode.ai): one agent for a task, a review panel of
several models in parallel, a blind judge, or best-of-N builders in separate
git worktrees. Claude stays in charge: it merges what comes back and checks it
before telling you.

## What's here

| Path | What it is |
|---|---|
| `skills/model-panel/SKILL.md` | The Claude Code skill: when to dispatch, routing, the four patterns, how to merge and verify a panel. |
| `skills/model-panel/scripts/oc` | `oc`, the dispatcher (Python 3, no dependencies). `oc ask` runs one agent; `oc panel` runs several models and writes each answer to a file; `oc clean` removes a builder panel's worktrees. |
| `agents/` | Four opencode agents: `digger` (traces code, cites `file:line`), `reviewer` (fixed findings format), `judge` (ranks blind candidates), `builder` (edits inside its own worktree). |

```
oc ask digger -d ~/code/app -t 300 -- "Why does login fail when the token is refreshed?"
oc panel reviewer -m azure/gpt-6.1-sol,github-copilot/gemini-4-argon -o /tmp/rev --blind -f design.md -t 600 -- "Review this design"
oc panel builder -m azure/gpt-6.1-sol,github-copilot/grok-4.7 -o /tmp/build --worktree-from ~/code/app -t 600 -- "Fix the failing date test"
```

## What it handles for you

Lessons from running `opencode run` from scripts, built into `oc` and the agents:

- `opencode run` waits for stdin forever. `oc` always gives it `/dev/null`.
- Exit code 0 doesn't mean the model finished. `oc` reads the JSON events and
  marks any run whose last step didn't stop normally as INCOMPLETE.
- In a non-interactive run a permission `ask` ends the run with no answer, so
  the agents use only `allow` and `deny`. The last matching rule wins, and
  agent rules come after global ones.
- opencode v2's shared background service ignores the caller's folder.
  `oc` runs each call with `--standalone` in the target folder.
- Attachments over about 51 KB are cut silently. `oc` warns above 45 KB.
- `oc` fingerprints the work folder before and after a run and warns if a
  read-only agent changed files.
- `--blind` shuffles the models, labels answers A, B, C and keeps the key, with
  each answer's cost, tokens and time, in a separate file until you've judged.
  Model and provider ids are redacted from errors and stderr.

## Install

You need opencode with at least one provider set up, Python 3 and Claude Code.

```
git clone https://github.com/adi-mane/opencode-model-panel
cd opencode-model-panel && ./install.sh
```

This copies the skill to `~/.claude/skills/model-panel`, the agents to
`~/.config/opencode/agent/`, and links `oc` into `~/.local/bin`. Anything
already there is moved to `~/.model-panel-backup/<date>/`.

Then set each agent's `model:` line to a model your providers actually offer
(`opencode models <provider>` lists the catalog, not what your account can
call), and add your own private folders to the `bash` deny list.

## Safety

The agents may run shell commands so they can verify claims. A deny list
blocks the obvious accidents (`git push`, `gh`, `ssh`, `curl`, `sudo`, cloud
CLIs, anything naming `.ssh/` or `auth.json`, git commands that rewrite the
repo's shared config, refs or hooks), and web fetch is off. It's a
guard against accidents, not a sandbox: `python3` can still do anything you
can. Don't point an agent at a folder holding credentials.

## Tests

```
python3 -m pytest tests
```

The tests run `oc` against a fake `opencode` (`tests/bin/opencode`), so they
need no provider or network.

## Licence

MIT
