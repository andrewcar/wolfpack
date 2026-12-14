# Wolfpack

Public version manifests for Wolf, a Grok Bot that keeps a pack of bots running smoothly. This repo holds the core template manifest and optional add-on manifests. It is not the bot itself, and it does not contain secrets, keys, or private material.

## Files

- `wolf-core-release.json` — the pointer to the latest core release, version 1.0.0 (36). The release itself is in `core/releases/1.0.0-36/` (see In-place updates).
- `wolf-core-manifest.json` — the eight core skills in the older single-file format, frozen at version 1.0.0 (34) for older installs.
- `addons/move/wolf-addon-move-manifest.json` — the optional move add-on (moves a pack between accounts, safely), version 1.0.0 (1).
- `addons/newspaper/wolf-addon-newspaper-manifest.json` — the optional newspaper add-on (a daily paper about the owner's day and pack, one paper at a time), version 1.0.0 (4).
- `addons/storage/wolf-addon-storage-manifest.json` — the optional storage add-on (keeps the shared bot computer tidy, and optionally the owner's connected computers and drives), version 1.0.0 (2).
- `addons/podcast/wolf-addon-podcast-manifest.json` — the optional podcast add-on (a short audio show about the owner's week or day, in ElevenLabs voices with a built-in voice note as the fallback), version 1.0.0 (5).
- `addons/link/wolf-addon-link-manifest.json` — the optional link add-on (links any bot in the pack, or Wolf himself, to a bot on another account, the owner's own or someone else's), version 1.0.0 (2).
- `addons/link/kit/` — the pinned pairing-kit files the link add-on installs on an owner's yes (seven files; the add-on lists each file's sha256).

## Raw links

Use these `raw.githubusercontent.com` links directly. A github.com page or blob link redirects to another host and will fail the update check.

- Core: https://raw.githubusercontent.com/andrewcar/wolfpack/main/wolf-core-release.json
- Core, older installs (1.0.0 (34) and earlier): https://raw.githubusercontent.com/andrewcar/wolfpack/main/wolf-core-manifest.json
- Move add-on: https://raw.githubusercontent.com/andrewcar/wolfpack/main/addons/move/wolf-addon-move-manifest.json
- Newspaper add-on: https://raw.githubusercontent.com/andrewcar/wolfpack/main/addons/newspaper/wolf-addon-newspaper-manifest.json
- Storage add-on: https://raw.githubusercontent.com/andrewcar/wolfpack/main/addons/storage/wolf-addon-storage-manifest.json
- Podcast add-on: https://raw.githubusercontent.com/andrewcar/wolfpack/main/addons/podcast/wolf-addon-podcast-manifest.json
- Link add-on: https://raw.githubusercontent.com/andrewcar/wolfpack/main/addons/link/wolf-addon-link-manifest.json

## How a new Wolf finds updates

A new Wolf ships with a built-in watch line pointing at the core raw link above. The update check fetches that one https link, then the release index it names, checks the index's size and sha256, compares versions, runs a border check, and applies listed skills only after the owner taps Apply. Skills the manifest does not list are left alone, so an installed add-on is never deleted by a core update. The core and each add-on are separate watch records and never share a check.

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

## How the link add-on is installed

The link add-on works the same way. When the owner asks to link a bot to a bot on another account and the add-on is not installed, Wolf sends one card:

> Linking to another account needs the link add-on, which isn't installed.

Options: "Install the link add-on" (recommended) and "Not now". The install fetches only the link add-on raw link above and runs the same border check. The add-on itself carries no code. Linking can be applied to any bot in the pack, or to Wolf himself, and the other side can be the owner's own other account or someone else's bot. Each link is held by the bot it belongs to. Wolf holds only his own; for any other bot, Wolf prepares the link folder and a hand-over note, the owner finishes in that bot's own chat, and Wolf records the link as unconfirmed until it shows active. Each link is one connection and one card per step. If the pairing kit is not on the bot computer, Wolf asks on a card before fetching its seven files from `addons/link/kit/` and checks each file's sha256 against the table in the add-on before keeping it (the add-on's own skill is written the same checked way, through the kernel); a second card covers installing the kit's Python packages. Pairing is a mutual scan: each side shows a short-lived QR and scans the other's, and a link counts only after both scans. Messages are signed and are only the owner's exact words after a confirming card. Wolf drafts a note to the other person for the owner to edit and send himself; Wolf never sends it. Receivers are created off and turned on on the owner's yes, and Wolf never pauses or deletes one.

## In-place updates (from core 1.0.0 (35))

From core 1.0.0 (35) on, an installed Wolf updates himself in place. No reinstall, and no second Wolf to retire.

- **What the template ships:** ten small skills. Eight are pointers named after the core skills (`wolf-router`, `wolf-wake`, and so on), one is `wolf-first-run` (the template's getting-started skill, which forwards to the live `wolf-getting-started`), and one is `wolf-bootstrap`, the kernel. Template skills are read-only, so they hold almost nothing that ever needs changing.
- **First wake:** `wolf-bootstrap` downloads the release the template was built from, checks every file's size and sha256 against a pin inside the template, and saves Wolf's own editable copies (`wolf-live-router`, `wolf-live-wake`, and so on) in the owner's shared skill library, where every writable skill lives. Each is described as "Wolf only", so other bots ignore it. Nothing is asked, because this is the version the owner just installed.
- **Every later update** is one card in Wolf's chat that shows the version, a one-line changelog, and the first 12 characters of the release index's sha256. Nothing changes until the owner taps Apply. Then the kernel downloads every file, checks every checksum, backs up the current copies, writes the new ones (the router last), reads each one back, runs a smoke test, and puts everything back on its own if any step fails. Wolf keeps the two most recent earlier versions, so "roll back" works.
- **Checking for updates** happens only when the owner asks, or weekly if the owner says yes to the weekly-check card. That routine is created paused and turned on only on that yes.
- **If a copy breaks,** Wolf repairs it from his backup or from the same release folder, and says one line. If he can't, the pointers keep him in a safe, read-only mode with one "Repair now?" card.
- **Isolation:** all ids come from one id root (`wolf-` in the published build). A test build uses another root and its own link, so a test Wolf on the same account can't write a live Wolf's copies or add-ons, and a live Wolf refuses a release for another root. One claim file names the one Wolf that writes the shared copies; a second Wolf with the same root only reads them. Wolf never overwrites a skill that isn't his.
- **Add-ons** are written through the same kernel, with a sha256 and size per skill in each add-on manifest.
- **Older installs** (core 1.0.0 (34) and earlier) need one last fresh install of the Wolf template to get onto this path. After that, no more reinstalls.

### Release files

- `wolf-core-release.json`: a pointer to the latest release (version, changelog, kernel numbers, and the sha256 and size of that release's index).
- `core/releases/<version>/release.json`: the index. Each core skill's live id, path, size, sha256, and description, plus the write order. A release folder never changes once published.
- `core/src/`: the source of each core skill. `core/kernel/`: the kernel and the pointers' shared safe mode. `template/`: the nine template skills and the memory line the template ships, all generated.
- **Test builds:** in a separate throwaway repo, set `idRoot` (for example `wolf-test-`) and `baseLink` in `core/meta.json`, then run the generator. It refuses a mismatched pair. Never publish a test build.
- `tools/build_release.py` generates every release file, the pointer, the template skills, and the add-on checksums. `tools/scan.py` runs the leak, ID, and old-word scans. `tests/` holds the scenario suites.
- `wolf-core-manifest.json` stays at 1.0.0 (34) for older installs, which can't apply the new layout in place.

## Asking Wolf for help

Saying "help" to Wolf brings up one card with four options: "Put out a fire", "Sort out bots stepping on each other", "Install an add-on" (which opens a pick-list of add-ons), and "See how things are going". "Sort out bots stepping on each other" runs a pack scan when no specific overlap is named. Every next step is a card too.

A new install starts the same way: Wolf says, "I'm Wolf. I keep your bots out of each other's way." He then sends that help card. He does not count the pack or ask setup questions until a job needs them. "See how things are going" is the path that runs the roster.

## License

This repository is licensed under the MIT License. See `LICENSE`.
