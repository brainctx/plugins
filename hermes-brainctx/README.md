# brainctx memory provider for Hermes Agent

Loads your brainctx binding rules and resume point into every Hermes session through Hermes's own lifecycle, so memory does not depend on the model choosing to call a tool.

## Install

    hermes plugins install brainctx/plugins/hermes-brainctx
    hermes memory setup brainctx

Make an API key in brainctx's Settings (https://brainctx.com). Setup asks for it (stored in `.env` as `BRAINCTX_API_KEY`), a working space (`BRAINCTX_SPACE`; `BRAINCTX_DOMAIN`, its old name, is still read) and the MCP URL (`BRAINCTX_URL`, default `https://mcp.brainctx.com/mcp`). It sets `memory.provider: brainctx`, turns off Hermes's built-in memory (`memory.memory_enabled` and `memory.user_profile_enabled` false), and points `skills.create_dir` at `<hermes_home>/skills-brainctx`. A re-run prompts again with the current values as defaults, then makes one `get_started` call to check them (it waits up to 20 s; if brainctx is too slow or cannot be reached it saves anyway and says the key and space were not checked; a rejected key or unknown space changes nothing).

## Installed under the old name (brainlink)?

Nothing to do. `hermes plugins update brainlink` keeps working: it installs the code in the `hermes` folder under the name `brainlink`, and that install keeps `memory.provider: brainlink`, its own settings `BRAINLINK_API_KEY`, `BRAINLINK_DOMAIN` and `BRAINLINK_URL` (an old address included), `brainlink-skills.json` with its locks, and `skills-brainlink`. It never reads `BRAINCTX_*`, so a `BRAINCTX_*` set for something else changes nothing. What it shows you and the model says brainctx, except the provider and setting names and its calls, which keep the older word for a space.

To move to the new install, install `brainctx/plugins/hermes-brainctx` and run `hermes memory setup brainctx`. Its skill state starts fresh: it uses `skills-brainctx` and `brainctx-skills.json`, a skill deleted locally comes back from its page, and skills only in `skills-brainlink` are not synced until you move them.

## Which key

A full key does everything below. A bot key (new) loads your rules, resume point and the rest of `get_started` into every session, and lets the model save memories and pages through the MCP server. It cannot create or change skill pages, so skills are not uploaded with it. When there is a skill to upload, the sync finds that at the first upload, before downloading anything, says so once and does not retry until the key changes. When there is nothing to upload, it downloads your pages as usual and says nothing. Rules and facts about people also need a full key.

## What it does

- At session start it makes one `get_started` call (20 s timeout, and the chat waits for it; 5 s for the refetch after a compression or an undo) and puts the result in the system prompt: your rules first (labelled binding), then the inbox count and its hint, then the proposed rules awaiting the user's confirmation with their hint and total, then the resume point, threads and the rest. Over 12,000 bytes, whole trailing sections are dropped and named in one closing line.
- A new or resumed session refetches. A failed refetch keeps the previous text, unless the server did not load the space: then the notice below replaces it.
- Cron runs get the same text.
- Failures never raise. The prompt gets one line instead: key rejected, brainctx too slow to answer or could not be reached (call `get_started` yourself, do not treat memory as empty), the error brainctx returned, or that the server did not load the space (one that does not know spaces yet), in which case skills are not synced either. A missing key or space keeps the provider inactive.

brainctx's tools (search, save and the rest) come from its MCP server, which this plugin does not replace. Add it to `mcp_servers` as usual.

## Skill sync

What syncs: every `SKILL.md` under `<hermes_home>/skills-brainctx` (setup points `skills.create_dir` there, so skills Hermes creates land in it) becomes a skill page in your working space. Slug = the skill name, body = the whole file. Pages it creates carry the property `hermesSync`. Only the primary agent syncs (not cron, subagents or flushes), on a background thread after `get_started` and again at session end, within about 10 seconds. It never deletes on either side.

- Changed only here: the page is updated. Changed only in brainctx: the file is rewritten. Changed in both: the file wins and the page history keeps the other edit (one notice).
- A page of yours with the `hermesSync` mark and no local file (a fresh machine) is downloaded to `skills-brainctx/brainctx/<slug>/SKILL.md`. A teammate's page is never downloaded, pulled, updated or adopted, even if marked: the server must say the page is yours (`mine: true`, sent only on your own pages). Skill sync needs a brainctx server that sends `mine` on page reads.
- A local skill whose page already exists and is yours (for example after losing the state file) is adopted: same content, nothing is written; different content, the file wins.
- A file you change while a sync runs is never overwritten, and a file that is already where a download would go is left alone.
- Skill sync needs a brainctx server with page ownership (#891). An older server answers a page create without `updatedAt`, so each session the sync creates at most one page, stops with the notice "this brainctx server is too old for skill sync" and leaves the skills it created as collisions. Nothing is lost: after the server is upgraded, the next sync adopts those pages.
- The slug is brainctx's own normalization of the skill name (a name with no letters or digits falls back to the directory name; if that is empty too, the skill is skipped with a notice).
- A synced skill whose page stops being yours (your page was deleted and a teammate reused the slug) is detached with one notice; nothing is touched.
- A slug held by a page that is not yours, or of another kind, is skipped with one notice, and decided again every run, so it starts syncing once the blocker is gone.
- Uploads run before downloads. A read-only key or a bot key is refused at the first upload: the sync stops there with one notice, downloads nothing that run, and does not retry until the key changes. With nothing to upload it is never refused. A rejected key stops the sync with one notice.
- Renaming a skill is a delete plus a create: the old page detaches and the new name gets a new page.

State is `<hermes_home>/brainctx-skills.json`, one section per brainctx URL and space, so changing the space starts fresh there and leaves the old records alone. Each skill has a mode: `synced`, `detached` or `collision`. Detached means the skill was deleted on one side: it is no longer synced and nothing was deleted anywhere. To re-attach it, delete its entry from the state file. Two processes on one profile (a gateway and a TUI) are safe: the file is locked while read and written (`brainctx-skills.lock`), and only one sync runs at a time (a second one skips and the next start catches up). Notices are kept in the same file and shown at the next prompt build or session start.

## What it does not do

- Subagents get no rules. Hermes runs them without a memory provider, so there is no hook to inject into.
- No per-turn recall, no fact extraction, no OAuth (a static key only).
- Shared skills are not files: they stay in the `get_started` view and are read with `get_page`.

## Tests

    cd hermes && python3 -m unittest discover -s tests
    cd hermes && HERMES_PLUGIN=$PWD/../hermes-brainctx python3 -m unittest discover -s tests

Stdlib only, against an in-process fake server.
