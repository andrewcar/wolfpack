# Wolfpack

Public version manifests for Wolf, a Grok Bot that keeps a pack of bots running smoothly. This repo holds the core template manifest and optional add-on manifests. It is not the bot itself, and it does not contain secrets, keys, or private material.

## Files

- `wolf-core-manifest.json` — the eight core skills (router, updates, intake, roster, getting-started, council, wake, and persona), version 1.0.0 (31).
- `addons/move/wolf-addon-move-manifest.json` — the optional move add-on (moves a pack between accounts, safely), version 1.0.0 (1).
- `addons/newspaper/wolf-addon-newspaper-manifest.json` — the optional newspaper add-on (a daily paper about the owner's day and pack, one paper at a time), version 1.0.0 (4).
- `addons/storage/wolf-addon-storage-manifest.json` — the optional storage add-on (keeps the shared bot computer tidy, and optionally the owner's connected computers and drives), version 1.0.0 (2).
- `addons/podcast/wolf-addon-podcast-manifest.json` — the optional podcast add-on (a short audio show about the owner's week or day, in ElevenLabs voices with a built-in voice note as the fallback), version 1.0.0 (5).

## Raw links

Use these `raw.githubusercontent.com` links directly. A github.com page or blob link redirects to another host and will fail the update check.

- Core: https://raw.githubusercontent.com/andrewcar/wolfpack/main/wolf-core-manifest.json
- Move add-on: https://raw.githubusercontent.com/andrewcar/wolfpack/main/addons/move/wolf-addon-move-manifest.json
- Newspaper add-on: https://raw.githubusercontent.com/andrewcar/wolfpack/main/addons/newspaper/wolf-addon-newspaper-manifest.json
- Storage add-on: https://raw.githubusercontent.com/andrewcar/wolfpack/main/addons/storage/wolf-addon-storage-manifest.json
- Podcast add-on: https://raw.githubusercontent.com/andrewcar/wolfpack/main/addons/podcast/wolf-addon-podcast-manifest.json

## How a new Wolf finds updates

A new Wolf ships with a built-in watch line pointing at the core raw link above. The update check fetches that one https link, compares versions, runs a border check, and applies listed skills only after the owner taps Apply. Skills the manifest does not list are left alone, so an installed add-on is never deleted by a core update. The core and each add-on are separate watch records and never share a check.

## How the move add-on is installed

The move add-on is not part of the core template. When the owner asks to move the pack and the add-on is not installed, Wolf sends one card:

> Moving the pack needs the move add-on, which isn't installed.

Options: "Install the move add-on" (recommended) and "Not now".

On "Install the move add-on", Wolf fetches only the move add-on raw link above, runs the same border check the update skill uses, reports it in one line, and, if the check is clean, saves the `wolf-move` skill, records a watch line for this add-on, says "The move add-on is installed.", and continues the move request. If the check flags a risk, it stops and does not install. If the fetch fails, it stops and gives that same raw link. Later updates to an installed add-on use the same apply-or-skip card as core.

## How the newspaper add-on is installed

The newspaper add-on works the same way. When the owner asks for a daily paper and the add-on is not installed, Wolf sends one card:

> A daily paper needs the newspaper add-on, which isn't installed.

Options: "Install the newspaper add-on" (recommended) and "Not now". The install fetches only the newspaper add-on raw link above and runs the same border check. If the owner simply asks Wolf to install it, that ask is the yes: Wolf installs it and goes straight into its setup cards. One paper at a time is the default: if another bot already runs a daily paper, Wolf asks whether to replace that paper or run alongside it, with no option recommended. Wolf never pauses another bot's paper; on replace, the owner pauses it in that bot's own chat. The daily routine is turned on only after the owner says yes on a card.

## How the storage add-on is installed

The storage add-on works the same way. When the owner asks about disk space or leftover files and the add-on is not installed, Wolf sends one card:

> Disk space or leftover files need the storage add-on, which isn't installed.

Options: "Install the storage add-on" (recommended) and "Not now". The install fetches only the storage add-on raw link above and runs the same border check. Setup maps the shared bot computer read-only. Deletions and moves are proposed on cards that name the exact paths and sizes, and nothing is deleted or moved without the owner's yes. After the first scan, if any of the owner's computers is connected, Wolf offers a read-only check of it and its drives; that part stays off until the owner turns it on. A weekly scan is offered on its own card and created paused.

## How the podcast add-on is installed

The podcast add-on works the same way. When the owner asks for an audio show and the add-on is not installed, Wolf sends one card:

> An audio show needs the podcast add-on, which isn't installed.

Options: "Install the podcast add-on" (recommended) and "Not now". The install fetches only the podcast add-on raw link above and runs the same border check. Setup asks, in order: how often (Weekly, recommended, noting the lowest ElevenLabs plan that covers a weekly show; Daily; or a built-in voice note with no key), then how long (about 2, 4, or 6 minutes, default 4). A daily show gets a second card: the $22 Creator plan, or pay-as-you-go (recommended). ElevenLabs needs the owner's own account and key. The key is requested through the app's masked secret request and saved as the env var `ELEVENLABS_API_KEY`; it never appears in the template, the manifest, memory, or chat. Each episode is generated on the bot's computer through the ElevenLabs text-to-speech API and sent as an MP3 attachment. If the key is missing or a call fails, that episode is sent as the built-in voice note instead, with one line saying so. The show's routines are created paused and turned on only after the owner says yes on a card.

## Asking Wolf for help

Saying "help" to Wolf brings up one card with four options: "Put out a fire", "Sort out bots stepping on each other", "Install an add-on" (which opens a pick-list of add-ons), and "See how things are going". "Sort out bots stepping on each other" runs a pack scan when no specific overlap is named. Every next step is a card too.

A new install starts the same way: Wolf says, "I'm Wolf. I keep your bots out of each other's way." He then sends that help card. He does not count the pack or ask setup questions until a job needs them. "See how things are going" is the path that runs the roster.

## License

This repository is licensed under the MIT License. See `LICENSE`.
