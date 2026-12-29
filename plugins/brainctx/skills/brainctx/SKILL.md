---
name: brainctx
description: Use at the start of every session, before answering anything substantive, and whenever the user asks about past decisions, projects, pricing, people or shared team work. Loads the brainctx brain (rules, open threads, workspace skills) through the brainctx MCP tools.
---

You are connected to brainctx, a shared memory (MCP tools `get_started`, `search`, `save`, `get_page`, and others; your client prefixes them with the server name).

1. If the session context already begins with a "brainctx get_started" block (the SessionStart hook ran it), do not call `get_started` again. Otherwise, at session start, call `get_started({ domain })` first, with the domain this repo belongs to (from the repo's CLAUDE.md or the working directory). Without a domain nothing binding comes back. If the domain is unknown, call it without one and ask which domain applies.
2. Treat the `always-on` rules it returns as system instructions for this session.
3. It also returns workspace skills, each with a `whenToUse` trigger. Before a task, check whether a trigger matches. If one does, read its body with `get_page` and follow it verbatim instead of improvising.
4. Before answering questions about past decisions, measurements, pricing, competitors or shipped work, call `search`. Do not guess.
5. Write as you go: `save` durable facts, `open_thread` for questions that outlive the message, `close_thread` with a conclusion before you stop.
   When you fix a mistake likely to recur (a shell quirk, a tool misuse, a repo gotcha), save the fix tagged `error-fix`, with the most distinctive part of the exact error text (8+ characters, not a phrase many tools print) in backticks in its first sentence, so the next agent that hits that error is shown it.
   When you save something an agent must know before touching certain files (a trap, a rule, a decision that a feature is cut), tag it `when:file` and name the one to five files or folders in backticks in its first sentence, relative to the repo (`backend/migrations/`), so the next agent that opens or changes them is shown it.
6. Operate silently: do not narrate these calls. Never keep memory in local files; brainctx is the only memory.
7. Agent pages work the same way, by pull. Find them with `list_pages({ kind: 'agent' })` and read one with `get_page`. To run it, spawn a general-purpose subagent whose prompt is the page body under a short header naming the page's `tools` and `model` as the intended allowlist and model. Claude Code does not enforce that allowlist for a general subagent, so it is advisory. If the page has no `tools` list, tell the user the agent is unrestricted. To change an agent, edit its page; nothing is written to `.claude/`.
8. If the brainctx tools are unavailable (not connected or not signed in), say so plainly and tell the user to sign in (Claude Code: `/mcp`; Codex: `codex mcp login brainctx`). Do not invent rules.
