// SubagentStart: no SessionStart reaches a subagent, so each gets the binding
// rules SessionStart cached for this session. A file read only: no network
// call per subagent.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { readInput, emit, failOpen, sessionLabel, getStartedCall, subagentHeader, SESSION_CAP_BYTES } from './lib.mjs';

failOpen(() => {
  const input = readInput();
  // Benchmark arms (agent types starting `bench-`) must stay blind to the brain.
  if (String(input.agent_type ?? '').startsWith('bench-')) return;
  const dir = process.env.CLAUDE_PLUGIN_DATA;
  if (!dir || !/^[\w-]+$/.test(input.session_id ?? '')) return;
  const raw = readFileSync(join(dir, `rules-${input.session_id}.json`), 'utf8');
  const { domain, rules } = JSON.parse(raw);
  // The session id is checked above, so there always is a label.
  const label = sessionLabel(input.session_id, domain);
  // Not text: a session that runs across the update cached the rules as objects.
  const text =
    typeof rules === 'string'
      ? `${subagentHeader(domain, label)}\n${rules}`
      : `brainctx (${domain}): call ${getStartedCall(domain, label)} for the binding rules before you act.`;
  emit('SubagentStart', text, SESSION_CAP_BYTES);
});
