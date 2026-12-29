// PreCompact: ask the summary to list what was not saved to brainctx
// (ugglr/brainlink#228). Plain stdout, not the other hooks' JSON: Claude Code
// takes it as instructions for the summary. Not in Codex. No network, no CLI.
import { readInput, domainState, inCodex, failOpen } from './lib.mjs';

failOpen(() => {
  const input = readInput();
  if (inCodex() || domainState(input.cwd).state !== 'set') return;
  process.stdout.write(
    'End the summary with a section "Not yet in brainctx": the decisions, findings, commits and blockers of this conversation that were not saved to brainctx, one line each, marking what is still in progress. Leave the section out when there is nothing. It is a list to save from at the next natural pause, never ahead of what the user asked for.',
  );
});
