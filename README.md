# brainctx plugins

brainctx is one shared memory for your AI clients and teammates: https://brainctx.com, invite-only for now. This repo is its plugin marketplace for Claude Code and Codex. Both get the MCP server, the skill and the hooks; Codex runs the hooks once you trust them with `/hooks`.

The service is hosted and its code is not public, so you cannot host it yourself. The plugins here and the `brainctx` command on npm are MIT. You can export what you saved at any time, as raw files or as an Obsidian vault (per export up to 20 MB of text, more is refused, and 1.2 GB of files, at most 50 MB each; a file that is left out is listed).

```bash
# Claude Code
claude plugin marketplace add brainctx/plugins && claude plugin install brainctx@brainctx

# Codex
codex plugin marketplace add brainctx/plugins && codex plugin add brainctx@brainctx
codex mcp login brainctx

# The CLI the hooks use
npm install -g brainctx && brainctx login
```

Cursor, Goose, OpenCode, Zed, VS Code and other agents need no plugin. This finds the agents on your computer (macOS, Linux, WSL) and connects the ones you choose, with a preview first:

```bash
npx brainctx@latest setup --dry-run   # changes nothing
npx brainctx@latest setup
```

If you choose Claude Code or Codex it also installs the command with `npm install -g brainctx`; the hooks call it. By hand, agent by agent: https://brainctx.com/setup, after you sign in.

What the plugin does and how to sign in: [plugins/brainctx/README.md](plugins/brainctx/README.md). `plugins/brainlink` is the old plugin's last release (0.3.19), which points to brainctx.

## Switching from the brainlink plugin

The commands for Claude Code and Codex are in [plugins/brainctx/README.md](plugins/brainctx/README.md#switching-from-the-brainlink-plugin).

## Hermes Agent

```bash
hermes plugins install brainctx/plugins/hermes-brainctx && hermes memory setup brainctx
```

Make an API key in brainctx's Settings (https://brainctx.com). Details, and what a bot key can and cannot do: [hermes-brainctx/README.md](hermes-brainctx/README.md). Installed under the old name `brainlink`? Nothing to do, `hermes plugins update brainlink` keeps working (`hermes/` is the same code under that name).

License: MIT.
