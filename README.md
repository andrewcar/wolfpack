# Wolfpack

Public version manifests for Wolf, a Grok Bot that keeps a pack of bots running smoothly. This repo holds the core template manifest and optional add-on manifests. It is not the bot itself, and it does not contain secrets, keys, or private material.

## Files

- `wolf-core-manifest.json` — the eight core skills (router, updates, intake, roster, getting-started, council, wake, and persona), version 1.0.0 (25).
- `addons/move/wolf-addon-move-manifest.json` — the optional move add-on (moves a pack between accounts, safely), version 1.0.0 (1).

## Raw links

Use these `raw.githubusercontent.com` links directly. A github.com page or blob link redirects to another host and will fail the update check.

- Core: https://raw.githubusercontent.com/andrewcar/wolfpack/main/wolf-core-manifest.json
- Move add-on: https://raw.githubusercontent.com/andrewcar/wolfpack/main/addons/move/wolf-addon-move-manifest.json

## How a new Wolf finds updates

A new Wolf ships with a built-in watch line pointing at the core raw link above. The update check fetches that one https link, compares versions, runs a border check, and applies listed skills only after the owner taps Apply. Skills the manifest does not list are left alone, so an installed add-on is never deleted by a core update. The core and the move add-on are separate watch records and never share a check.

## How the move add-on is installed

The move add-on is not part of the core template. When the owner asks to move the pack and the add-on is not installed, Wolf sends one card:

> Moving the pack needs the move add-on, which isn't installed.

Options: "Install the move add-on" (recommended) and "Not now".

On "Install the move add-on", Wolf fetches only the move add-on raw link above, runs the same border check the update skill uses, reports it in one line, and, if the check is clean, saves the `wolf-move` skill, records a watch line for this add-on, says "The move add-on is installed.", and continues the move request. If the check flags a risk, it stops and does not install. If the fetch fails, it stops and gives that same raw link. Later updates to an installed add-on use the same apply-or-skip card as core.

## License

This repository is licensed under the MIT License. See `LICENSE`.
