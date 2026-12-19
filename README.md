# brainctx plugins

brainctx is one shared memory for your AI clients and teammates. This repo is its plugin marketplace for Claude Code and Codex. Codex gets the MCP server and skill; the hooks are Claude Code only for now.

```bash
# Claude Code
claude plugin marketplace add brainctx/plugins && claude plugin install brainctx@brainctx

# Codex
codex plugin marketplace add brainctx/plugins && codex plugin add brainctx@brainctx
codex mcp login brainctx

# The CLI the hooks use
npm install -g brainctx && brainctx login
```

What the plugin does and how to sign in: [plugins/brainctx/README.md](plugins/brainctx/README.md). `plugins/brainlink` is the old plugin's last release (0.3.19), which points to brainctx.

## Switching from the brainlink plugin

The commands for Claude Code and Codex are in [plugins/brainctx/README.md](plugins/brainctx/README.md#switching-from-the-brainlink-plugin).

License: MIT.
