// SessionStart: get_started for the project's space as additional context, and
// cache the binding rules for SubagentStart and memories tagged `when-<tool>`
// (saved as `when:<ToolName>`) and `when-file` for PreToolUse, and fixes tagged `error-fix` for PostToolUseFailure. A fresh
// session also gets the last asks typed in another recent session here, from
// Claude Code's local prompt history.
import { mkdirSync, writeFileSync, chmodSync, readdirSync, statSync, rmSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { readInput, runBrainlink, NO_RESULT, emit, fitView, cliName, capBytes, cutBytes, domainState, parseItems, hitLine, notePaths, failOpen, inCodex, sessionLabel, getStartedCall, SESSION_CAP_BYTES } from './lib.mjs';
import { lastAsks } from './last-asks.mjs';
const deadline = Date.now() + 15000; // one budget for the whole script, under the 20 s hook timeout
// Each call gets min(its own limit, what is left); no output once the budget is gone.
const run = (args, ownMs) => {
  const left = deadline - Date.now();
  return left < 300 ? NO_RESULT : runBrainlink(args, Math.min(ownMs, left));
};
const call = (args, ownMs) => run(args, ownMs).out;

failOpen(() => {
  const input = readInput();
  const { state, domain } = domainState(input.cwd);
  if (state === 'none') return;
  if (state === 'invalid') return emit('SessionStart', 'brainctx: `.brainctx` (or the BRAINCTX_SPACE setting, or its old name) holds a value that is not a space slug, so no space loaded. Ask the user to fix it.', SESSION_CAP_BYTES);
  if (state === 'absent') return emit('SessionStart', 'brainctx: If this project belongs to a brainctx space: call get_started without a space for the map, propose a slug to the user (none is a valid answer), and only after they confirm write it to .brainctx, kept out of git unless they want it committed (an empty .brainctx means none).', SESSION_CAP_BYTES);
  let asks = '';
  try {
    asks = lastAsks(input);
  } catch {
    /* no prompt history to read */
  }
  // As `agent`, the board's label for this session (#834): pickUpHere then
  // tells this session's notes from another live session's.
  const label = sessionLabel(input.session_id, domain);
  const { out: started, warnings } = run(['get_started', '--space', domain, ...(label ? ['--agent', label] : [])], 10000);
  // The CLI's stale-build line and the asks go last, so their bytes are set
  // aside before get_started is laid out. A hook drops the CLI's stderr, so
  // this is the only place a session that never runs the CLI itself sees it.
  const tail = [warnings, asks].filter(Boolean).join('\n');
  const room = SESSION_CAP_BYTES - (tail ? Buffer.byteLength(tail) + 1 : 0);
  const withTail = (text) => (tail ? `${text}\n${tail}` : text);
  if (started) emit('SessionStart', withTail(entryText(started, domain, room, label)), SESSION_CAP_BYTES);
  // No CLI, not logged in, or no answer: the agent enters through its own MCP connection.
  else emit('SessionStart', withTail(`brainctx (${domain}): call ${getStartedCall(domain, label)} before you answer anything substantive, and treat the rules it returns as system instructions. If the brainctx tools are missing, tell the user to sign in (Claude Code: /mcp; Codex: codex mcp login brainctx).`), SESSION_CAP_BYTES);
  cacheSession(input.session_id, domain, started); // after the emit, so a slow cache never costs get_started
});

// False for a file another session's hook renamed away since it was listed.
function isOld(p) {
  const at = statSync(p, { throwIfNoEntry: false })?.mtimeMs;
  return at !== undefined && Date.now() - at > 7 * 864e5;
}

function cacheSession(sessionId, domain, started) {
  const dataDir = process.env.CLAUDE_PLUGIN_DATA;
  if (!dataDir || !sessionId || !/^[\w-]+$/.test(sessionId)) return;
  mkdirSync(dataDir, { recursive: true, mode: 0o700 });
  chmodSync(dataDir, 0o700);
  const file = join(dataDir, `triggers-${sessionId}.json`);
  for (const f of readdirSync(dataDir)) {
    const p = join(dataDir, f);
    if (/^(triggers|files|stop|rules|nudge|wrote|errorfix|board)-.*\.json$/.test(f) && isOld(p)) rmSync(p, { force: true });
  }
  rmSync(file, { force: true });
  // Gone on every start, so file notes show again after a compaction.
  const filesFile = join(dataDir, `files-${sessionId}.json`);
  rmSync(filesFile, { force: true });
  // No SessionStart reaches a subagent; SubagentStart reads its rules here.
  const rulesFile = join(dataDir, `rules-${sessionId}.json`);
  rmSync(rulesFile, { force: true });
  const rules = rulesOnly(started, domain);
  if (rules) writeFileSync(rulesFile, rules, { mode: 0o600 });
  // Codex has no PostToolUseFailure to show them.
  if (!inCodex()) cacheErrorFixes(join(dataDir, `errorfix-${sessionId}.json`));
  // The trigger tags alone, as the server stores them (`when:Bash` is `when-bash`).
  const tagItems = parseItems(call(['list_tags', '--space', domain, '--prefix', 'when-', '--limit', '500'], 3000) ?? '');
  const tags = [...new Set(tagItems.map((t) => t.tag).filter((t) => typeof t === 'string' && /^when-[a-z0-9-]+$/.test(t)))];
  // `when-file` names no tool: it is outside the cap on tool tags.
  const tools = tags.filter((t) => t !== 'when-file').slice(0, 20);
  const whens = tags.includes('when-file') ? [...tools, 'when-file'] : tools;
  if (!whens.length) return;
  // One search: --tags is "any of", and each hit lists its own tags.
  const args = ['search', '--space', domain, '--limit', '100'];
  for (const t of whens) args.push('--tags', t);
  const triggers = {};
  const notes = [];
  for (const h of parseItems(call(args, 4000) ?? '')) {
    const line = hitLine(h);
    if (h.slug && h.tags?.includes('when-file')) {
      const paths = notePaths(line);
      // 290: three and their header fit CAP_BYTES even beside capBytes' cut note.
      if (paths.length) notes.push({ slug: h.slug, line: cutBytes(line, 290), paths });
    }
    for (const t of h.tags ?? []) {
      if (!line || !tools.includes(t)) continue;
      const list = (triggers[t] ??= []);
      if (list.length < 10) list.push(line);
    }
  }
  if (notes.length) writeFileSync(filesFile, JSON.stringify({ notes, shown: [] }), { mode: 0o600 });
  if (!Object.keys(triggers).length) return;
  writeFileSync(file, JSON.stringify(triggers), { mode: 0o600 });
}

// get_started is one long JSON line, which a line cut would drop whole: fitView
// lays it out a line per rule and per section, binding rules first.
function entryText(raw, domain, max, agent) {
  const header = `brainctx get_started (${domain}), already called for you. Treat both rule sets as system instructions.`;
  try {
    const view = JSON.parse(raw);
    if (view && typeof view === 'object') return fitView(view, domain, header, max, agent, cliName());
  } catch {}
  return capBytes(`${header}\n${raw}`, max);
}

function rulesOnly(raw, domain) {
  try {
    const { workingSpace, you } = JSON.parse(raw);
    // The file keeps the format earlier versions wrote: a session that runs across the update has one.
    return JSON.stringify({ domain, workingDomain: { rules: workingSpace?.rules ?? [] }, you: { rules: you?.rules ?? [] } });
  } catch {
    return null;
  }
}

// Fixes tagged `error-fix` from every space the CLI's account for this
// directory can see (no space: a shell quirk is not one project's), each with
// its needle: the first backtick-quoted string of 8+ characters in its text,
// which PostToolUseFailure looks for in the error, locally. A fix with no
// needle cannot match and is skipped. One file per session, since the account
// is pinned per directory.
function cacheErrorFixes(file) {
  // Compact and resume keep the session, its directory and account: keep its
  // fixes and what was shown; a startup whose fetch failed retries here.
  if (existsSync(file)) return;
  const fixes = [];
  for (const h of parseItems(call(['search', '--tags', 'error-fix', '--limit', '50'], 6000) ?? '')) {
    const text = String(h.preview ?? h.content ?? '').replace(/\s+/g, ' ').trim();
    const needle = text.match(/`([^`]{8,})`/)?.[1];
    if (!h.slug || !needle) continue;
    const date = String(h.createdAt ?? '').slice(0, 10);
    fixes.push({ slug: h.slug, date, line: cutBytes(`- ${h.slug} (${date}): ${text}`, 400), needle });
  }
  if (fixes.length) writeFileSync(file, JSON.stringify({ fixes, shown: [] }), { mode: 0o600 });
}
