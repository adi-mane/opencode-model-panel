---
name: model-panel
description: Dispatch work from Claude Code to other models through opencode (any provider opencode supports, such as Azure OpenAI or GitHub Copilot) - a one-off subagent task, a multi-model review panel, a blind judge, or best-of-N builders in separate git worktrees. Use when the user asks for a second opinion from another model, "ask GPT / Gemini / Grok", "use opencode", a panel review, multiple reviewers or builders, a judge or judge panel, "best of N", or wants a task routed to the model that suits it; also when an important review of a doc, design, SQL or code would gain from independent checks.
---

# Model panel

Claude Code sends work to opencode agents and models, then merges and
verifies what comes back. Claude stays the one who checks the results and
talks to the user; panel members are unverified sources.

## The pieces

- **`oc`** (this skill's `scripts/oc`, linked as `~/.local/bin/oc`): `oc ask`
  sends one task to one agent; `oc panel` sends the same task to several
  models in parallel and writes each answer to a file. `oc --help` has the
  flags. It closes opencode's stdin (without that, `opencode run` hangs),
  parses its JSON events, and flags any run that ended without a complete
  answer. For opencode v2 (2.2.7, checked 2026-11-17) it runs each call with
  `--standalone` in the `-d` folder with `PWD` set: v2 has no `--dir`, and
  its shared background service ignored the caller's folder, so an agent
  given `-d` worked in the service's folder instead. A private server adds
  about 10 s per call. Call opencode through `oc`, not `opencode run`
  directly, unless you set the folder the same way.
- **Agents** in `~/.config/opencode/agent/`: `digger`, `reviewer`, `judge`,
  `builder`. Each file sets the role prompt, default model, permissions and a
  step cap. That folder is the canonical copy; read it, don't restate it here.
- **Models** are `provider/id` as opencode names them. `opencode models
  <provider>` prints opencode's whole catalog, not what your account can
  call. `azure/<id>` works only for a model deployed on your Azure OpenAI
  resource under that name; check the live list with
  `az cognitiveservices account deployment list -g <resource-group> -n <resource> --query "[].name" -o tsv`.
  A `github-copilot/<id>` model outside your plan fails when called.

## Before dispatching

1. **Data.** Know where each provider sends your prompts (your own Azure
   resource, a business Copilot plan, a public API) and send only what your
   agreements allow. Never put credentials, keys or tokens in a prompt or
   attachment, and send the minimum the task needs.
2. **Folder.** Without `-d` the agent gets an empty folder and sees only the
   prompt and `-f` attachments; use that for reviewing attached material.
   With `-d` it can read and run things in that folder, but can't reach
   outside it with its file tools. `oc` fingerprints the folder before and
   after the run and warns if files changed. Never point `-d` at your home
   folder or anything holding credentials or private notes: in testing, a reviewer given a
   scratch folder read every file in it, test logs included.
3. **Cost and time.** Copilot models use your premium-request quota. Tool use
   varies wildly: on one review gpt-6.1-sol took 40 s, gemini-4-argon 4 min and
   1.2M tokens, grok-4.7 timed out at 400 s. Agents have step caps (reviewer
   and judge 20, digger 40, builder 60); always pass `-t`.

## Routing defaults

These are examples from one setup; use the models your providers offer.
Adjust them when a run shows otherwise, and say so to the user.

- **Digging through code or config, tracing a bug:** `digger` on
  `azure/gpt-6.1-sol` (in testing it answered in 21 s with correct
  `file:line` citations).
- **Review panel:** `reviewer` on three families, e.g. `azure/gpt-6.1-sol`,
  `github-copilot/gemini-4-argon`, `github-copilot/grok-4.7` (grok is slow:
  `-t 600` or swap it out).
- **Judge:** `judge` on a family that isn't among the candidates. The default
  `github-copilot/claude-opus-5.5` suits non-Anthropic candidates. When
  Claude's own work is a candidate, use a non-Anthropic judge.
- **Builders:** `builder` on `azure/gpt-6.1-sol` plus one other family.
- **Cheap or bulk:** `github-copilot/gpt-5-mini` or `azure/gpt-6-luna`.
- **Browser or computer use:** not available. opencode has no MCP servers, so
  no model there (astra included) can drive a browser; use Claude's own
  browser tools. Adding a browser MCP to opencode is a separate decision
  because it installs a third-party package.

## Patterns

### 1. Delegate one task

```
oc ask digger -d <repo> -t 300 -- "<question>"
```

Treat the answer as a lead. Spot-check two or three of its citations before
relaying it. To continue the same conversation, pass `-s <session>` from the
status line.

### 2. Review panel

```
oc panel reviewer -m <m1>,<m2>,<m3> -o <outdir> --blind -f <artefact> -t 600 -- "<brief>"
```

The `reviewer` agent has its own fixed reply format, and some models keep it
over the brief's: gpt-6.x-sol returned one flat findings list where the brief
asked for seven named sections (Opus and grok followed the brief). If the
brief needs another structure, say "this structure replaces the reply format
in your instructions", and check every answer has each requested section
before merging; a missing section is a partial answer.

If the code's risk depends on deployment state (identity provider settings,
proxy or forwarding, DB permissions, network exposure), give reviewers a
short, secret-free "deployment facts" block, or expect findings marked
"depends on config, not checked".

Then merge:
1. Read the status lines first. An INCOMPLETE answer is not a review: drop or
   rerun it, and tell the user which member failed and why.
2. Agreement isn't proof. Every member saw the same input and can share the
   same misreading.
3. Reduce each answer to a deduplicated list of distinct issues. An issue
   counts for a member wherever its substance appears, however it's worded.
4. Check every material issue against the artefact or the live system and
   mark it confirmed, refuted or unchecked. A judge (pattern 3) can do the
   first pass; Claude still spot-checks. For every finding whose severity
   depends on deployment state, measure that state yourself before assigning
   severity; members can't, and their agreement doesn't settle it. Worked
   example: all four members left a token-validation finding "depends on the
   app registration"; reading it showed both apps multi-tenant, which made
   the finding a real path for any external Entra account.
5. Report each issue with who raised it (read `key.json` only after judging),
   its status and severity. `--blind` shuffles the models, keeps their
   names, cost, tokens and time out of the status lines and `summary.json`
   (they're in `key.json`), and redacts model and provider ids from errors
   and stderr. `<label>.events.jsonl` still carries model ids, so don't open
   it before judging.

### 3. Judge

Copy only the candidates (`A.md`, `B.md`, ...) and the artefact into a
fresh folder. Not the panel's `-o` folder: its `key.json`, `summary.json` and
`*.events.jsonl` name the models, and the judge can read anything in its
folder (`oc ask` warns when `-d` holds them). Then:

```
oc ask judge -d <that folder> -t 400 -- "<what the candidates answer, plus a rubric>"
```

Keep labels blind and the judge's family separate from the candidates'.
Length earns nothing. Spot-check the winner's confirmed points before
accepting the verdict.

`judge` is for ranking candidates only. Its prompt makes some models ignore
any other brief: gpt-6.1-terra under `judge` answered "no candidates were
provided" to every labelling batch. Use `reviewer` or `digger` for
labelling and extraction.

**"Complete" means the model stopped, not that it saw everything.** `-f`
attachments over about 51 KB are cut silently (`oc` warns above 45 KB);
split them or pass `-d` so the agent reads the file. When the task covers a
known list of items, check that the answer covers every id before using it:
one panel member labelled 10 of 16 items and reported a complete run.

### 4. Visual check of generated images

When Claude can't view its own rendered output (images blocked), a
file-reading model can. Copy only the PNGs to a scratch folder, then:

```
oc ask reviewer -m azure/gpt-6.1-sol -d <png folder> -t 300 -- "<brief>"
```

Ask for layout defects only (labels over text, connectors through boxes,
hidden or overlapping boxes), each quoted by box title, an OK / NEEDS FIX
verdict per file, and "say so if you cannot open an image". After a fix
round, recheck only the fixed items with a yes/no question. Measured
2026-11-25: 9 draw.io PNGs in about 80 s for $0.12; it found edge and box
collisions that a text-length heuristic over the XML missed.

### 5. Best-of-N builders

```
oc panel builder -m <m1>,<m2> -o <outdir> --worktree-from <repo> -t 600 -- "<task, and how to check it>"
```

Each builder works in its own detached worktree `<outdir>/wt-<label>` from the
repo's HEAD, and `oc` writes `<label>.diff` against that base, with build
artefacts left out. Worktrees hold only committed files, so `oc` refuses a
`-f` file inside the repo that has uncommitted changes; commit or stash it
first. Compare the diffs (or judge them), then:

```
git -C <repo> apply --check <outdir>/<label>.diff && git -C <repo> apply <outdir>/<label>.diff
oc clean <outdir>     # removes every wt-<label> worktree from the repo
```

Read the diff before applying it. Builders run code (see Permissions), so
don't point them at a repo whose environment holds live credentials.

## Permissions

The agent files hold the rules; this is what they add up to.

- **All four agents may run shell commands**, apart from a guard list against
  accidents that reach past the laptop or touch credentials: `git push`,
  `gh`, `az`, `databricks`, `sqlcmd`, `ssh`/`scp`/`rsync`, `curl`/`wget`/
  `http`, `sudo`, `brew`, launchd/cron, `opencode`/`claude`, publishing,
  any command naming `auth.json`, `.ssh/`, `.azure/` or `.databrickscfg`
  (add your own private folders), git commands that rewrite shared state
  (`git config`, `branch`/`tag` with arguments, `update-ref`, `worktree`,
  `stash`, `gc`, `reset`, `clean`, creating branches), and any command naming
  a `.git/` path. The guard list is not a sandbox: `python3` or
  `node` can still do anything the user can. It's duplicated in the four agent
  files; change them together.
- **Readers** (digger, reviewer, judge) run tests and scripts to verify claims,
  which turns "suspected" into "verified". Their edit tool is denied and their
  prompt forbids changing project files; `oc`'s change warning catches slips.
- **Builders** edit freely inside their worktree; their file tools can't
  leave it. A worktree shares the main repo's `.git` (config, hooks, refs,
  stash), so the git rules above matter most for them. They match the
  command's start only (`git -C <dir> config` gets through), and `python3`
  can still write to `.git`: if that matters, point builders at a
  `git clone --shared` copy instead of using `--worktree-from`.
- **Web fetch is off for everyone**: untrusted web pages plus an open shell is
  the classic prompt-injection route.
- **No `ask` rules**: in a non-interactive run an `ask` ends the run with no
  answer, so everything is allow or deny.

## How opencode behaves here (measured 2026-10-15)

- In a non-interactive run a permission `ask` is an instant rejection, and the
  run ends with no answer. The agents use explicit `deny` instead, which
  returns an error the model can work around.
- opencode applies the last matching permission rule. Agent rules come after
  the global ones, so the agent's rules decide.
- Exit code 0 doesn't mean complete. `oc` requires the final step to have
  stopped normally, and marks anything else INCOMPLETE.
- The agents also load `~/.claude/CLAUDE.md` and `~/.config/opencode/AGENTS.md`;
  their role prompts tell them to skip any memory or logging duties there.
  Only Claude records panel results.
- Each `oc` call is a new process, so agent edits apply at once; a running
  opencode window needs a restart.

## Before reporting panel results

- [ ] Every member's status is stated; incomplete ones are flagged or excluded.
- [ ] Each reported issue is confirmed, refuted or marked unchecked; nothing
      is presented as fact on agreement alone.
- [ ] Every answer has the sections the brief asked for.
- [ ] Config-dependent findings have their severity set from measured
      deployment state.
- [ ] Blind runs: authorship revealed only after judging.
- [ ] No credentials went into a prompt or attachment.
- [ ] Any `oc` "files changed" warning is explained or the change undone.
- [ ] Builder runs: chosen diff applied or handed over, `oc clean <outdir>`
      run, and `git worktree list` shows no leftover panel worktrees.
- [ ] Notable cost or time mentioned.
