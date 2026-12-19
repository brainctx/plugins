# brainctx memory provider for Hermes Agent (installed as `brainlink`)

This folder is the same plugin as [hermes-brainctx](../hermes-brainctx/README.md), kept under the folder name `brainlink` so that `hermes plugins update brainlink` keeps working for installs made under the old name. Nothing to do if you have one.

New install: `hermes plugins install brainctx/plugins/hermes-brainctx`. The code in both folders is identical (a test checks it); only `plugin.yaml` differs.

## Tests

    cd hermes && python3 -m unittest discover -s tests

Stdlib only, against an in-process fake server.
