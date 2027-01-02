# brainctx plugin for Claude Code and Codex

brainctx is one shared memory for your AI clients and teammates. This plugin connects Claude Code and Codex to it.

| | Claude Code | Codex | Grok Build |
|---|---|---|---|
| brainctx MCP tools | yes (a `brainctx setup` key, else OAuth) | yes (a `brainctx setup` key in Codex's own config, else OAuth) | yes |
| `brainctx` skill: call `get_started` first, follow workspace skills | yes | yes | not checked |
| Hook: nudge to save after shipped work | yes | yes, once you trust the hooks | not checked |
| Hooks: rules at session start, subagent rules, tool triggers | with the `brainctx` CLI; without it, one line asking the agent to call `get_started` | the same, once you trust the hooks | rules at session start: not in a headless run in an untrusted folder; the rest not checked |
| Hook: the space board (which sessions work in this space, on any machine, and the messages they leave each other) | with the `brainctx` CLI | the same, once you trust the hooks | not checked |
| Hooks: saved fixes shown when a tool fails, the last asks of your previous session, the cost of waking an idle subagent | yes | no (they read what only Claude Code has) | not checked |
| Lean `worker` subagent (shell, file, web and brainctx tools only) | yes | no (Claude Code agent definition) | not checked |

Grok Build loads the plugin from the Claude Code marketplace list. Checked with the plugin under its old name, brainlink: Grok Build 1.0.92, and 2.0.9, where `grok inspect` lists its hooks.

## Install

Claude Code:

```bash
claude plugin marketplace add brainctx/plugins && claude plugin install brainctx@brainctx
```

Without a key from `brainctx setup` (see [How it signs in](#how-it-signs-in)), run `/mcp`, select `plugin:brainctx:brainctx` and sign in to brainctx in the browser.

Codex:

```bash
codex plugin marketplace add brainctx/plugins && codex plugin add brainctx@brainctx
codex mcp login brainctx
```

Then start Codex, run `/hooks` and trust the brainctx hooks: Codex skips a plugin's hooks until you do. It asks again after each update, because the trust covers the plugin's files as they were.

To update: `codex plugin marketplace upgrade brainctx`, then `/hooks` in a new session.

Already connected to brainctx another way (the claude.ai connector in Claude Code, the ChatGPT connector in Codex)? The plugin's server is `https://mcp.brainctx.com/mcp/oauth`. In the Claude Code terminal it takes the place of a claude.ai connector with that same URL, so sign in to it once with `/mcp`. There, a connector still on the old address (`brainlink-synapse-z5zix.ondigitalocean.app`) keeps working but shows up as a second brainctx: on claude.ai, replace it with one on the new URL. Only removing it would also disconnect claude.ai and Claude Desktop. To keep your connector instead of the plugin's server, drop just the plugin's server and keep its hooks and skill:

- Claude Code, in `~/.claude/settings.json`: `"deniedMcpServers": [{ "serverName": "plugin:brainctx:brainctx" }]` (by name: a `serverUrl` entry would block the connector too).
- Codex, in `~/.codex/config.toml`: a `[mcp_servers.brainctx]` table with the same `url` and `enabled = false`.

No key is stored in the plugin. Tell it which space a project belongs to with a `.brainctx` file holding the space slug at the repo root, or `BRAINCTX_SPACE`. To set it, run `echo your-space > .brainctx` in the repo root.

The CLI installs from npm and holds the login the hooks use: `npm install -g brainctx`, then `brainctx login`. Without it, `SessionStart` adds one line asking the agent to call `get_started` itself, and the two hooks that read what the CLI fetched (`SubagentStart` rules, `PreToolUse` triggers) do nothing. Where `npm install -g` does not work, `brainctx setup` puts the command in `~/.config/brainctx/cli` (under `XDG_CONFIG_HOME` when that is set), and the hooks look there when it is not on your `PATH`. The hooks also find a CLI still installed as `brainlink`; `brainctx` is preferred.

The old names still work as fallbacks: `BRAINCTX_DOMAIN`, then `BRAINLINK_DOMAIN` (both after `BRAINCTX_SPACE`), a `.brainlink` file (after `.brainctx`) and `BRAINLINK_HOOK_TIMEOUT_MS` (after `BRAINCTX_HOOK_TIMEOUT_MS`).

## How it signs in

In Claude Code, with a key `brainctx setup` made for Claude Code if there is one: `.mcp.json`'s `headersHelper` runs `scripts/mcp-headers.mjs`, which asks the `brainctx` command for the header (`brainctx mcp-headers claude-code`). Else, with no key, no command, an older command or any failure, with Claude Code's own sign-in (`/mcp`). Codex does not use the helper: `brainctx setup` writes the key it makes for Codex into Codex's own config, as an `[mcp_servers.brainctx]` entry in `~/.codex/config.toml` that takes the place of the plugin's server. Without one, Codex signs in with `codex mcp login brainctx`.

## Switching from the brainlink plugin

The plugin used to be called brainlink. On a new machine, follow Install above. Claude Code, switching from brainlink:

```bash
claude plugin marketplace add brainctx/plugins && claude plugin install brainctx@brainctx && claude plugin uninstall brainlink@brainlink && claude plugin marketplace remove brainlink
```

Then restart Claude Code and sign in to `plugin:brainctx:brainctx` with `/mcp` (a new server name, so the old sign-in does not carry over). If your settings list `plugin:brainlink:brainlink` in `deniedMcpServers`, move that entry to `plugin:brainctx:brainctx`.

Codex, switching (`codex plugin marketplace upgrade` refuses a marketplace whose name changed, so add the new one and remove the old):

```bash
codex plugin marketplace add brainctx/plugins && codex plugin add brainctx@brainctx && codex plugin remove brainlink@brainlink && codex plugin marketplace remove brainlink && codex mcp login brainctx
```

If `~/.codex/config.toml` has an `[mcp_servers.brainlink]` table with `enabled = false`, move it to `[mcp_servers.brainctx]`. A Codex machine that does not switch keeps its cached 0.3.18 server working but never updates, and its hooks run only if you trusted them, so the notice may never reach it.

The last brainlink release (0.3.19) tells Claude Code users this at session start, and goes quiet once brainctx is installed for the user and enabled.

## What it ships

- `.mcp.json`: remote HTTP MCP server at the hosted brainctx `/mcp/oauth` endpoint, with `scripts/mcp-headers.mjs` as Claude Code's `headersHelper`.
- `skills/brainctx/SKILL.md`: tells Claude to call `get_started({ space })` first and follow workspace skills (`/brainctx:brainctx`).
- `agents/worker.md` (Claude Code only): a lean worker subagent (`brainctx:worker`) with shell, file, web and brainctx tools only. Without the installed skills, sub-agents and other MCP servers, its first call measured 6.7k tokens against 31.3k for `general-purpose` on a machine with many plugins (empty directory, trivial brief), about 24.5k fewer tokens re-read on every call; in a real repo both carry the same extra CLAUDE.md and git context. It reports any tool a task needed that it lacked.
- `hooks/hooks.json` and `scripts/`: hooks that deliver memory through the local `brainctx` CLI when it is installed and logged in. The CLI holds the login; nothing secret is stored in the plugin. Every hook fails open (exit 0) when the CLI is missing, not logged in, slow or failing, so it never blocks a session or a tool call.
  - `SessionStart`: runs `get_started` for the project's space and adds it as context, passing this session's board label (host/first 8 of the session id, or its last 8 in Codex, whose ids start with the time; at most 80 characters) as `agent`, so `pickUpHere` tells this session's notes from another live session's; without a working CLI it adds one line asking the agent to call `get_started` itself, with that label. The space is `BRAINCTX_SPACE` (else `BRAINCTX_DOMAIN`, else `BRAINLINK_DOMAIN`), else the first line of the nearest `.brainctx` file at or above the working directory, up to the repo root or your home folder; with neither, it adds one conditional line: call `get_started` without a space for the map, propose a slug, and write it to `.brainctx` only after the user confirms. An empty `.brainctx` means no space and silences it; a non-slug one gets a one-line warning. When the CLI says on stderr that its build is older than its source, a one-line warning is added after the entry, since a hook drops stderr otherwise; the line is the hook's own, with the rebuild command for the checkout the CLI sits in when that is a plain path, and no stderr text is passed on. Over the 9,500-byte hook limit it keeps whole items in priority order: the space's rules, then yours, then the inbox count and its hint (`inbox`, `inboxHint`, which carries the key-notice security alert), then the proposed rules the user has yet to confirm (`proposedRulesHint`, `proposedRules`, `proposedRulesTotal`, kept or cut together: listing them marks them shown, so cutting them would leave the user never asked), then the resume point (`pickUpHere`), open threads, projects, the people map, checkpoints, skills, `fromSubagents` (what subagents saved under a `brief` handoff), the last write, the guidance and the rest. Each rule is a plain line: its text, then a `basis` mark when the user did not say it, its `scope` and when it expires, if set. No slug, which saved 518 to 1,166 bytes a session across nine spaces measured on 2026-12-03; `search({ tags: ['always-on'] })` names the rules when one needs editing. A rule or section that does not fit is left out whole, never cut; checkpoints and skills first fall back to their slugs, and the people map to its `howToKeep` instruction and subject names, and a last line names the sections left out (and, if rules were left out, says how many and to call `get_started` now). A cloned repo's `.brainctx` chooses which space loads, so treat that file like any other repo config. On `startup` (not `resume`, `compact`, `clear`, or an SDK run) with a space set, it also reads the tail of Claude Code's local prompt history (`history.jsonl`) and appends the last 3 asks you typed in your last other session in this directory (within 48 hours), as context, so a new session does not lose unfinished work; this reads a file already on your machine, sends nothing anywhere and writes nothing. Once per session it also fetches the fixes tagged `error-fix` from every space the CLI's account for this directory can see (so a pinned work or personal account keeps its own fixes) and caches them for `PostToolUseFailure` in `${CLAUDE_PLUGIN_DATA}/errorfix-<session>.json` (mode 0600, deleted after 7 days).
  - `SubagentStart`: SessionStart does not reach subagents, so each one gets the binding rules SessionStart cached for the session (`${CLAUDE_PLUGIN_DATA}/rules-<session>.json`, mode 0600, deleted after 7 days), less any whose expiry has passed since, plus a line asking it to save durable findings, or report them when it has no brainctx tools, and one naming the parent session's board label to pass as `agent`, so the parent's live `pickUpHere` reads as the subagent's own work (#872). It only reads that file: no network call. Agents whose type starts with `bench-` get nothing, so benchmark arms stay blind.
  - `PreToolUse`: prints memories tagged `when:<ToolName>` (stored as `when-<tool>`) before a matching tool call, capped at 1 KB.
  - `PreToolUse` also shows notes tagged `when:file` when a call touches a file or folder they name (see "Tool triggers").
  - `PreCompact` (Claude Code only, in a project with a space): asks the compaction summary to end with what was not yet saved to brainctx. No network call.
  - `PreToolUse` on `SendMessage`: a receipt, not a warning. SendMessage resumes the subagent inside the call, so this context arrives after the wake; the hook runs first only to read how long the subagent sat idle. When the message woke a finished subagent (by its raw agent id) idle past its prompt cache lifetime (5 minutes, or 1 hour when its transcript shows 1-hour cache writes) with 100k+ tokens of context, it adds one line with the idle time, the tokens the wake rewrote and their rough API price, and advice for the next round: a fresh agent briefed with the findings (naming its worktree when that still exists), or for a reviewer, a fresh re-review given the prior verdict and the commit. It only reads the subagent's local transcript and meta file: no network call, no state, never a block; `bench-` agents get nothing.
  - In Codex, `when:Edit` and `when:Write` cover its `apply_patch`, and `when:Agent` its `spawn_agent`.
  - `PostToolUse`: a nudge, never a block. Codex also runs it after a failed command and does not say that it failed, so there the hook looks for an error in the output (`fatal:`, `error:`, a rejected push, an API error) and stays quiet; a failure that prints none of these can still get the nudge. Right after something durable may have happened (a commit, push, merge, or PR or issue write; an MCP call whose name's first verb writes, such as `create`, `schedule`, `apps-update` or `update-many`, while `get_post` reads; the user answering an `AskUserQuestion`, or `request_user_input` in Codex), it adds one line asking Claude to save what the next session needs; whether anything is worth saving is Claude's call. It nudges only when 30 minutes have passed since the last nudge and 15 minutes since your last brainctx write (an MCP write tool or a `brainctx save`-style CLI command, which itself says nothing), so a session that is writing is left alone and a merge is no exception (state in `${CLAUDE_PLUGIN_DATA}/nudge-<session>.json`). brainctx's own tools and subagents never get one. It runs for `Bash`, `AskUserQuestion` and MCP tools only, and makes no network call.
  - `PostToolUseFailure`: when a tool call fails, in the main session or a subagent (not `bench-` agents, interrupts or brainctx's own tools), it adds up to two cached `error-fix` memories whose quoted error text (the first backtick-quoted string of 8+ characters) occurs in the error, capped at 1 KB, each shown once per agent (the main session and each subagent). It makes no network call: it matches locally against the fixes cached at session start, so no error text leaves the machine.

### Tool triggers: the `when:` tag convention

No schema change: tag a memory `when:Bash` and it is shown before every `Bash` call. The server stores tags normalized (lowercase, `_` and spaces to `-`, anything outside `[a-z0-9-]` dropped, a leading `when:` kept as `when-`), so `when:Bash` is stored as `when-bash` and `when:mcp__mattermost__create_post` as `when-mcp-mattermost-create-post`; tagging the stored form directly works the same. A trigger tag `when-<t>` matches a tool when the tool's name, normalized the same way, equals `<t>` or starts with `<t>-`. There is no wildcard: a shorter tag is a prefix, so `when:mcp__github` (stored `when-mcp-github`) covers every `mcp__github__*` tool (and also `mcp__github_enterprise__*`, since `_` and `-` normalize alike), and `when-bash` matches `Bash` but not `BashOutput`. `SessionStart` fetches these memories once per session into `${CLAUDE_PLUGIN_DATA}/triggers-<session>.json` (up to 20 distinct trigger tags from `list_tags --prefix when-`, then one `search` for the 100 newest of those memories; 10 per tag; file mode 0600, files older than 7 days are deleted; no trigger tags, no search and no file), and `PreToolUse` only reads that file, so it makes no network call. A memory saved mid-session appears from the next session. Argument matching is not supported, only the tool name, except for files:

`when:file` (stored `when-file`) is a note about files or folders, named in backticks relative to the repo (`backend/migrations/`, `src/a.ts`; at least two segments, no spaces, a `:42` line number ignored, up to 5 per note), in its first sentence, or later when that names none. When a call's `file_path`, `notebook_path`, `path`, `command` or `apply_patch` file headers name one, or the call is made inside a named folder, the agent sees the note: as an absolute path or in a worktree too, and relative to a folder of the path that the call runs in (`cwd` or a `cd`; a bare folder name then needs a `/` after it). Content an edit tool writes does not count, but a shell command counts whole, a heredoc's text too. Missed: a chained `cd a && cd b`, a path built from variables, backslash paths inside a shell command. At most 3 notes a call, before the tool notes, each once per agent and again after a compaction; `bench-` agents get none. `SessionStart` caches them from the same search (the 100 newest trigger memories in all) in `${CLAUDE_PLUGIN_DATA}/files-<session>.json`.

Hook contract: [hooks reference](https://code.claude.com/docs/en/hooks) (`hookSpecificOutput.additionalContext`), [plugin hooks and `CLAUDE_PLUGIN_DATA`](https://code.claude.com/docs/en/plugins-reference). Tests: `node --test test/hooks.test.mjs` from the plugin folder (stub `brainctx` on PATH).

Prefer a key instead of OAuth? Drop the plugin's server as above, make a key in brainctx's Settings, and add it yourself: `claude mcp add --scope user --transport http brainctx https://mcp.brainctx.com/mcp --header 'Authorization: Bearer YOUR_KEY'`.

License: MIT.

Validate locally: `claude plugin validate ./plugins/brainctx` and `claude plugin validate .`
