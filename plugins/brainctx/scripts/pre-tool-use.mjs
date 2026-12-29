// PreToolUse: print memories whose trigger tag `when-<t>` covers the tool (see
// matchTool), and notes tagged `when-file` naming a file or folder the call
// touches, from the caches SessionStart wrote. A file note is shown once per
// agent (subagents share the session id, so `shown` is keyed by agent), at most
// three a call; benchmark arms (`bench-` agents) get none.
import { readFileSync, writeFileSync, renameSync } from 'node:fs';
import { join } from 'node:path';
import { readInput, matchTool, callText, workDirs, namesPath, capBytes, emit, failOpen, CAP_BYTES } from './lib.mjs';

// Codex's own names, with the Claude Code names a trigger may carry (as its hook matchers accept them).
const ALSO = { apply_patch: ['Edit', 'Write'], spawn_agent: ['Agent'] };
const FILE_HEADER = 'brainctx notes about files in this call:';

// Either cache may be missing or broken, and neither may cost the other.
const orNone = (fn, none) => {
  try {
    return fn();
  } catch {
    return none;
  }
};

failOpen(() => {
  const input = readInput();
  const dataDir = process.env.CLAUDE_PLUGIN_DATA;
  const { session_id: sid, tool_name: tool } = input;
  if (!dataDir || !tool || !sid || !/^[\w-]+$/.test(sid)) return;
  const read = (name) => JSON.parse(readFileSync(join(dataDir, `${name}-${sid}.json`), 'utf8'));
  const lines = orNone(
    () =>
      Object.entries(read('triggers'))
        .filter(([tag]) => [tool, ...(ALSO[tool] ?? [])].some((name) => matchTool(tag, name)))
        .flatMap(([, ls]) => ls),
    [],
  );
  const toolText = lines.length ? `brainctx memories for ${tool}:\n${lines.join('\n')}` : '';

  const key = (n) => `${input.agent_id ?? 'main'}:${n.slug}`;
  const { cache, picked } = orNone(
    () => {
      if (String(input.agent_type ?? '').startsWith('bench-')) return { picked: [] };
      const cache = read('files');
      const text = callText(tool, input.tool_input);
      const dirs = workDirs(input.cwd, input.tool_input?.command);
      const picked = cache.notes
        .filter((n) => !cache.shown.includes(key(n)) && n.paths.some((p) => namesPath(p, text, dirs)))
        .slice(0, 3);
      return { cache, picked };
    },
    { picked: [] },
  );

  const fileText = picked.length ? `${FILE_HEADER}\n${picked.map((n) => n.line).join('\n')}` : '';
  let out = capBytes([toolText, fileText].filter(Boolean).join('\n'), CAP_BYTES);
  const printed = out.split('\n');
  const at = printed.indexOf(FILE_HEADER);
  const emitted = at < 0 ? [] : picked.filter((n) => printed.indexOf(n.line, at) > at);
  if (!emitted.length) out = toolText; // no header over nothing
  else {
    // Renamed into place: parallel hooks may show a line twice, never break the file.
    orNone(() => {
      const file = join(dataDir, `files-${sid}.json`);
      const tmp = join(dataDir, `files-${sid}.${process.pid}.tmp.json`);
      writeFileSync(tmp, JSON.stringify({ ...cache, shown: [...cache.shown, ...emitted.map(key)] }), { mode: 0o600 });
      renameSync(tmp, file);
    });
  }
  emit('PreToolUse', out, CAP_BYTES);
});
