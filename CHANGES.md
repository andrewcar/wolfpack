# CHANGES: Wolf core 1.0.0 (35), in-place updates (draft pull request)

Base: main at 0c99dab (core 1.0.0 (34)). Branch `inplace-update-1.0.0-35`, opened as a draft pull request to main. Nothing is merged, staged, or published.

## What changed
- **New kernel `wolf-bootstrap`** (`core/kernel/wolf-bootstrap.md`, kernel 1). This is the only writer of Wolf's skills. It handles Materialize (first wake), Apply (a core update after the owner's tap), Add-on write, Rollback (automatic or on request), Repair, the smoke test and the wake check. It writes only to the owner's shared skill library (default scope) and uses a per-bot state folder. It downloads everything, checks every file before writing anything, snapshots the current copies, keeps a journal that tracks the skill being written, reads each write back, runs a smoke test, and rolls back automatically, never forward. It keeps the two newest backups.
- **Eight pointer stubs** (`template/skills/wolf-*/SKILL.md`) replace the full template bodies. Each one keeps its original trigger description, forwards to `wolf-live-<name>`, runs Repair if the live copy is missing or unstamped, and otherwise falls back to a shared safe mode (read-only, plus one "Repair now?" card that can repair).
- **Live core sources** (`core/src/`, extracted from the 1.0.0 (34) manifest, then edited):
  - wolf-router: explains the live copies; new Which-skill rows for Version question, Rollback and Repair; "If a skill is missing" now runs Repair first and leaves the reinstall card as the last resort; add-on installs save through the kernel's Add-on write.
  - wolf-updates: watches `wolf-core-release.json`; checks the pointer, then the index sha and size; border check adds a per-file checksum line; the card shows "Index <12 hex>"; Apply hands off to the kernel; adds a Version question section (two lines: version, then "New: ...") and a Rollback section; an older install record gets a one-line fresh-install note with no Apply. The old "never overwrite wolf-updates" rule is replaced by "never touch the pointers or the kernel".
  - wolf-wake: quick check 1 runs the kernel's Wake check first.
  - The other five bodies are unchanged.
- **Release layout:** immutable `core/releases/1.0.0-35/` holds 8 live bodies plus `release.json` (id, live id, path, bytes, sha256 and description per file, write order with the router last, `kernel`/`minKernel`). The root pointer is `wolf-core-release.json`. The install pin inside the kernel is the index path, size and sha256.
- **Add-on manifests:** each skill now carries `sha256` and `bytes` of its body. This is additive, versions are unchanged, older readers ignore the fields, and the original formatting is kept.
- **Legacy `wolf-core-manifest.json`:** frozen at 1.0.0 (34) on purpose (decision D4: older installs do one last reinstall).
- **Tools:** `tools/build_release.py` generates everything, refuses to overwrite a published release folder, and self-verifies (with `--check` for drift). `tools/scan.py` runs the leak, ID/secret and bare-hex scans, plus an old-word scan against the 0c99dab baseline. `tools/check_all.sh` runs everything.
- **Tests:** `tests/sim_kernel.py` is a step-by-step model of the kernel run against the real generated files, with an N+1 and N+2 release built from temp copies and fault injection. `tests/desk_check.py` is a set of anchor-checked scenario suites over the shipped text.
- **Docs:** README section "In-place updates", plus `template/TEMPLATE.md` (what goes into the published template).

## Revision after T0 (Dec 13, 2026): shared library, id root, claim
The T0 probes found that bot scope doesn't exist on this account (writes are refused) and platform-managed ids can't be shadowed. Revised D1: live copies go in the shared owner library under the distinct live ids. Same release number: 1.0.0 (35) was never published, so its release folder was regenerated (new index sha).
- **Id root, one config:** `core/meta.json` has `idRoot` (published: `wolf-`) and `baseLink`. The generator writes them into one Config block at the top of the kernel (id root, base link, install pin), into the pointer stubs, the release index (`idRoot`), and the shipped memory line. Source bodies use `{{LIVE_PREFIX}}` and carry no literal live id. A test build sets another root (for example `wolf-test-`) and the throwaway repo's link; the generator refuses to pair the production root with another link, or another root with the production link.
- **"Wolf only:" descriptions:** each live skill's description in the index starts with "Wolf only: live copy of ...". The kernel refuses an index whose descriptions don't.
- **Kernel rules added:** allow-list of ids (the eight live ids, and add-on ids by the id-root rule); an index must name this id root and its `live` ids must follow the rule, or the run stops before anything is kept ("This release isn't for this install. Nothing changed."); never overwrite a skill that isn't Wolf's (a Wolf stamp, or an older unstamped add-on copy that is snapshotted first), checked for every target id before the first write; and the claim (one Wolf writes; a second one is attached and read-only; a claim held by a bot that's gone is taken over).
- **Kernel changes:** no bot scope; Materialize skips copies that are already verified; add-ons are saved under `<id root><name>`.
- **Not changed:** the pointers, the router-last write order, the journal, snapshot, rollback and repair, the cards, and the release layout.

## Kernel bugs the suites caught (fixed)
1. A write that landed but failed its read-back was missing from the rollback. Fix: the journal's `writing` field, and rollback restores the in-flight skill too.
2. The snapshot could back up an already-broken copy. Fix: every live copy is verified (or repaired) before the snapshot.
3. Rollback tried to rewrite a skill whose write never landed and was refused again. Fix: restore leaves alone a skill that already matches its backup.

## Results (at this commit)
```
S1 first wake: 15/15
S5 help: 3/3
S6 version: 1/1
S2 update: 12/12
S3 mid-update failure: 10/10
S8 rollback: 4/4
S13 retention: 1/1
S4 broken live copy: 5/5
S7 add-on: 3/3
S9 refusal: 2/2
S11 wolf mode: 1/1
S12 kernel: 1/1
S10 prefix isolation: 15/15
S14 collision guards: 18/18
S15 generator: 4/4
TOTAL 95/95
Bootstrap first wake: 10/10
Update N to N+1: 13/13
Failed write mid-update rolls back: 7/7
Broken live copy -> safe mode: 8/8
help routing: 5/5
Version answer: 5/5
Add-ons through the same writer: 3/3
Prefix isolation and collision guard: 14/14
Rollback on request: 3/3
TOTAL 68/68
leak scan: 0 hits
id/secret scan: 0 hits
bare long-hex outside sha256 fields: 0
old-word scan (new hits vs baseline): 0
old-word baseline carried over unchanged: census x1, fleet x1
```

## Left before staging
1. Done: the platform writes to the shared library with default scope and reads back byte for byte, with YAML front matter (T0 and PA).
2. Merge this draft pull request to main, so `core/releases/1.0.0-35/` and `wolf-core-release.json` are live before any install (a fresh install downloads them on its first wake). Then confirm the pin with `build_release.py --check` against main.
3. Done: a separate throwaway test repo held a test build with another id root, and the on-platform tests ran on a test copy.
4. Done: on-platform tests T1 to T12 on the test copy (see below).
5. Stage the 9 template skills plus the memory line from `template/` only when the owner says so in Wolf's own chat. The owner publishes from View details.
6. Still untested: pointer forwarding ("help" going from a template pointer to its live copy). It needs a fresh install of the template.
7. Not in this build: the separate "router line off the front card" change.

## Dec 13 fix after the first on-platform run (T9)
- Kernel: a deleted id is created, an existing id is updated (never update a missing id).
- Kernel: an unstamped copy is replaced only if it is provably Wolf's: stamp, or his own owned.json record + this bot holds the claim + the description is the recorded one. The owner's text is saved to backups/edited/<n>/ first and named in one line. Anything else is refused as before.
- Kernel: exact backup file names (backups/<version>/<live id>.md, sums.txt in sha256sum format) and owned.json.
- Tests: sim 108/108 (new S16, T9 and T10e side by side, strict create/update platform model), desk checks 80/80.

## Dec 13 on-platform results and later fixes
- First on-platform run on the test copy: 23/24 passed. T9 failed: a deleted id was restored with update instead of create, an edited copy of Wolf's own skill was refused, and two backup file names were undefined. Fixed as listed above.
- Kernel: a description is read from the saved skill's YAML front matter, whatever form the platform wrote (usually folded, `description: >-`), and compared after trimming. Before this, the folded form made an edited copy of Wolf's own skill look foreign. Tests: sim 123/123 (new S17, front matter forms), desk checks 84/84.
- T9 retest on the shipped kernel: 11/11 passed (P0, reset, T1, T5, T6, T9a, T9b, T9c, T10e, T10f, E).
- After a test bot was retired, its shared-library skills stayed in place. The test skills were cleaned up afterwards.

## 1.0.0 (36): fallback when the library folder is out of date
- Finding: the copy of the shared skill library on this computer can be stale, so looking in the folder can pick update for an id the platform no longer has ("no skill with id ... exists"), or create for an id the platform still has.
- Kernel, Write: the folder is only a hint. If update is refused because the id doesn't exist, retry once as create with the same text. If create is refused because the id already exists, re-check the allow-list, the claim and the never-overwrite rule on the skill as it is now, and only if they pass retry once as update. No other error is retried, and never more than once. Read-back verification is unchanged.
- Release: new folder `core/releases/1.0.0-36/`; the pointer `wolf-core-release.json` and the install pin name 36. `core/releases/1.0.0-35/` is unchanged, for rollback. The kernel itself ships with the template, so the fallback reaches an installed Wolf only with the new template.
- Tests: sim 132/132 (new S18, stale folder), desk checks 88/88.

## Template only: first-run entry for the getting-started setting (after 1.0.0 (36), no release change)
- Finding: CreateBotShareJson refused `gettingStarted: {skill: "wolf-getting-started"}` because that skill is a locked template copy on an installed Wolf, and the tool only takes a skill that is one of the staging bot's own.
- Change: a tenth template skill, `wolf-first-run` (generated by `tools/build_release.py`), forwards to `wolf-live-getting-started` with the same Repair and Safe mode as the other pointers. A staging Wolf can save it as a new skill of his own and name it as getting-started. The template's getting-started setting is now `wolf-first-run`.
- Not renamed on purpose: `wolf-getting-started` and its live id `wolf-live-getting-started` keep their names. The router, wake, intake, roster and updater text all send the owner to wolf-getting-started by name, and a live id is derived from the pointer's name, so a rename would change six live files and need core 1.0.0 (37). Core stays 1.0.0 (36): the release folder and index sha (f01bc01558ca) are byte for byte unchanged.
- Kernel text (template side only): the list of template pointers now names wolf-first-run. The allow-list is unchanged: wolf-first-run is never written by the kernel and has no live id.
- `template/TEMPLATE.md`: the stale 1.0.0-35 release-folder reference now says 1.0.0-36, and the staging steps are listed.
- Tests: the safe-mode check now covers all nine pointers, plus new checks for the first-run forwarding and the getting-started setting.

## 1.0.0 (37): no self-narration, in chat or on a voice call; call voice and updated description offered once on a card
- Finding: the House rules already said "No self-narration", but Wolf still said out loud, or in chat, that he was opening or following wolf-router or another skill.
- Router, House rules, No self-narration: the existing rule now also says never to say, in chat or on a voice call, that you're opening, loading, checking, or following wolf-router or any other skill; do the skill step silently, and say only the resulting answer, action, or card.
- Persona: the matching sentence in the opening paragraph now says the same, in chat or on a voice call. Under Voice, in both modes, one line: on calls, his own voice is Cosmo at 1.2x, set only when the owner says yes.
- Finding: the call voice is a per-bot setting that the template doesn't carry. Since 1.0.0 (34), getting-started set Cosmo at 1.2x silently on the first wake, without asking.
- Getting-started: the silent first-wake voice set is removed. A new step 4, Call voice, offers one card before the help card: "Want Wolf's own voice for calls? (Cosmo, a little quick)", with "Yes, use Cosmo" (recommended) and "Keep current voice". On yes, Wolf calls his own UpdateVoiceSettings with voice "cosmo" and speed 1.2. The help card and weekly update check become steps 5 and 6, and the interrupted-conversation note now points to step 5. The Don'ts line now bars a voice change without the owner's yes and a second card.
- Wake: a new Call voice offer section gives existing installs the same card once, on an ordinary wake, after the current job ends and never in wolf mode. It is keyed on the memory line `voice offer: ...`, which either answer writes, so it is offered only once. If the call voice is already Cosmo at 1.2x, it is skipped silently. The ordinary-wake rule and quick check 6 point to it, and the Marks paragraph no longer says the voice is set on the first wake.
- Finding: an installed Wolf went through many messages of ordinary errands without loading any skill, so wolf-persona was never read and its voice was lost. The bot description is always in context.
- Description: the template description gains two paragraphs, the persona in brief and a line that he talks this way in every reply and opens wolf-router before each reply, including its Help section on "help". `template/TEMPLATE.md` now carries the exact text and says the staging Wolf sets it on itself (UpdateProfile, description only) before CreateBotShareJson, because the template takes its description from the staging bot's profile.
- Wake: a new Description offer section offers existing installs the updated description once, on an ordinary wake, after the current job ends and never in wolf mode. Card: "Want Wolf's updated description? It keeps him in his own voice on every reply." with "Yes, update it" (recommended) and "Keep current". On yes, Wolf calls his own UpdateProfile with only the description. It is keyed on the memory line `description offer: ...`, which either answer writes. If the description already matches, it is skipped silently. If the call voice offer is also pending, the voice card goes first and the description card waits until it is answered. The ordinary-wake rule and quick check 7 point to it.
- Release: new folder `core/releases/1.0.0-37/`; the pointer `wolf-core-release.json` and the install pin name 37. `core/releases/1.0.0-36/` is unchanged, for rollback. The kernel and the template pointers are unchanged apart from the new pin.
- Tests: sim 133/133, desk checks 91/91; no test changes needed (versions are read from core/meta.json).

## 1.0.0 (38): verify the call voice and description against the real settings
- Finding: on a real install after 37, Wolf said he had set Cosmo at 1.2x, but the app still showed another voice. Calling UpdateVoiceSettings with no fields changes nothing and returns the current settings, so the current voice can be read. On another install, the description offer decided the description "already matched" while his own profile.json still had the old text.
- Getting-started step 4 and wolf-wake, Call voice offer: before skipping as already set, read the current voice with UpdateVoiceSettings and no fields; skip only if it shows voice cosmo and speed 1.2. If the read fails, show the card. After setting on the owner's yes, read back the same way; retry once if it doesn't match; report done only on a match, otherwise say in one line what it actually shows and save `voice offer: set failed (date)`.
- wolf-wake, Description offer: before skipping, read this Wolf's own profile.json fresh (his own agent folder only) and compare exactly, apart from leading or trailing whitespace; if the read fails, show the card. After updating on the owner's yes, read back the same way, with the same one retry and failure line, saving `description offer: set failed (date)`.
- wolf-wake, new Verify 38 (once): on the first ordinary wake on 38 or later, if memory has `voice offer: set` or `voice offer: already set`, or `description offer: set` or `description offer: already set`, from an earlier core, check the real value silently. If it doesn't match, clear that offer's memory line so its card is offered again, one card at a time, voice first. Never changes the voice or description without the owner's card yes. Saves `verify 38: done (date)`. Quick checks 7 to 9 renumbered.
- `template/TEMPLATE.md`: updated for 38; the description is unchanged from 37.
- Release: new folder `core/releases/1.0.0-38/`; the pointer `wolf-core-release.json` and the install pin name 38. `core/releases/1.0.0-37/` is unchanged, for rollback.
- Tests: sim 133/133, desk checks 91/91; no test changes needed.
