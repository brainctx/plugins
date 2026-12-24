#!/usr/bin/env node
// .mcp.json's headersHelper: the headers Claude Code connects to brainctx with,
// from `brainctx mcp-headers claude-code` (it reads CLAUDE_CODE_MCP_SERVER_URL).
// No command, an older one or any failure: `{}`, so Claude Code offers its own
// sign-in (ugglr/brainlink#1156).
import { brainlink, failOpen } from './lib.mjs';

// Claude Code gives the helper 10 seconds.
const TIMEOUT_MS = 6000;

// The headers as one JSON object of strings, else `{}`: nothing else the
// command said is passed on.
function headers() {
  try {
    const h = JSON.parse(brainlink(['mcp-headers', 'claude-code'], TIMEOUT_MS));
    if (h && !Array.isArray(h) && typeof h === 'object' && Object.values(h).every((v) => typeof v === 'string')) return JSON.stringify(h);
  } catch {
    /* not JSON */
  }
  return '{}';
}

failOpen(() => process.stdout.write(headers()));
