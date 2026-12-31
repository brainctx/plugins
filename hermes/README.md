# brainctx memory provider for Hermes Agent (installed as `brainlink`)

This folder holds the earlier code of [hermes-brainctx](../hermes-brainctx/README.md): it still says `domain` where that one says space. It is kept under the folder name `brainlink` so that `hermes plugins update brainlink` keeps working for installs made under the old name. Nothing to do if you have one: it keeps `memory.provider: brainlink`, `BRAINLINK_API_KEY`, `BRAINLINK_DOMAIN`, `BRAINLINK_URL`, `brainlink-skills.json` and `skills-brainlink`, and never reads `BRAINCTX_*`.

New install: `hermes plugins install brainctx/plugins/hermes-brainctx`, then `hermes memory setup brainctx`. Its skill state starts fresh (`brainctx-skills.json`, `skills-brainctx`): a skill deleted locally comes back from its page, and skills only in `skills-brainlink` are not synced until you move them. The code in the two folders differs: this one keeps the old word, sending `domain` and reading `BRAINLINK_DOMAIN`; the other sends `space` and reads `BRAINCTX_SPACE` (else `BRAINCTX_DOMAIN`). The name is `name:` in the `plugin.yaml` beside the code, and the setting names, files and provider name all follow it.

Make an API key in brainctx's Settings (https://brainctx.com). A bot key cannot upload skills: with a skill to upload, the sync is refused at the first upload, before downloading anything, and says so once; with nothing to upload it downloads as usual.

## Tests

    cd hermes && python3 -m unittest discover -s tests

Stdlib only, against an in-process fake server. The same tests against the other folder: `HERMES_PLUGIN=../hermes-brainctx python3 -m unittest discover -s tests`.
