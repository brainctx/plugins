// PreToolUse: print memories whose trigger tag `when-<t>` covers the tool (see
// matchTool), from the cache SessionStart wrote.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { readInput, emit, matchTool, failOpen, CAP_BYTES } from './lib.mjs';

// Codex's own names, with the Claude Code names a trigger may carry (as its hook matchers accept them).
const ALSO = { apply_patch: ['Edit', 'Write'], spawn_agent: ['Agent'] };

failOpen(() => {
  const input = readInput();
  const dataDir = process.env.CLAUDE_PLUGIN_DATA;
  const { session_id: sid, tool_name: tool } = input;
  if (!dataDir || !tool || !sid || !/^[\w-]+$/.test(sid)) return;
  const triggers = JSON.parse(readFileSync(join(dataDir, `triggers-${sid}.json`), 'utf8'));
  const lines = Object.entries(triggers)
    .filter(([tag]) => [tool, ...(ALSO[tool] ?? [])].some((name) => matchTool(tag, name)))
    .flatMap(([, ls]) => ls);
  if (lines.length) emit('PreToolUse', `brainctx memories for ${tool}:\n${lines.join('\n')}`, CAP_BYTES);
});
