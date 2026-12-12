# CHANGES: Wolf core 1.0.0 (35), in-place updates (local build, not pushed)

Base: main at 0c99dab (core 1.0.0 (34)). Local branch `inplace-update-1.0.0-35`. Nothing is pushed, staged, or published.

## What changed
- **New kernel `wolf-bootstrap`** (`core/kernel/wolf-bootstrap.md`, kernel 1). This is the only writer of Wolf's skills. It handles Materialize (first wake), Apply (a core update after the owner's tap), Add-on write, Rollback (automatic or on request), Repair, the smoke test and the wake check. It writes at bot scope only and uses a per-bot state folder. It downloads everything, checks every file before writing anything, snapshots the current copies, keeps a journal that tracks the skill being written, reads each write back, runs a smoke test, and rolls back automatically, never forward. It keeps the two newest backups.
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

## Kernel bugs the suites caught (fixed)
1. A write that landed but failed its read-back was missing from the rollback. Fix: the journal's `writing` field, and rollback restores the in-flight skill too.
2. The snapshot could back up an already-broken copy. Fix: every live copy is verified (or repaired) before the snapshot.
3. Rollback tried to rewrite a skill whose write never landed and was refused again. Fix: restore leaves alone a skill that already matches its backup.

## Results (at this commit)
```
S1 first wake: 13/13
S5 help: 3/3
S6 version: 1/1
S2 update: 12/12
S3 mid-update failure: 10/10
S8 rollback: 4/4
S13 retention: 1/1
S4 broken live copy: 5/5
S7 add-on: 3/3
S9 scope: 1/1
S11 wolf mode: 1/1
S12 kernel: 1/1
S10 same account: 2/2
TOTAL 57/57
Bootstrap first wake: 10/10
Update N to N+1: 12/12
Failed write mid-update rolls back: 7/7
Broken live copy -> safe mode: 8/8
help routing: 5/5
Version answer: 5/5
Add-ons through the same writer: 3/3
Rollback on request: 3/3
TOTAL 53/53
leak scan: 0 hits
id/secret scan: 0 hits
bare long-hex outside sha256 fields: 0
old-word scan (new hits vs baseline): 0
old-word baseline carried over unchanged: census x1, fleet x1
all generated files up to date
```

## Left before staging
1. Run the T0 platform probes (kept outside the repo) and adjust if P1–P4 say so.
2. Owner's go: push this branch and merge to main, so `core/releases/1.0.0-35/` and `wolf-core-release.json` are live before any install (a fresh install downloads them on its first wake). Then confirm the pin with `build_release.py --check` against main.
3. Set up the separate throwaway test repo for the N+1 test release (D7). The kernel's base link is fixed to the main repo, so a test build needs a test-only kernel line pointing at the throwaway repo, generated, never published.
4. On-platform test plan T1–T12 with a same-account "Wolf Test" copy.
5. Stage the 9 template skills plus the memory line from `template/` only when the owner says so in Wolf's own chat. The owner publishes from View details.
6. Not in this build: the separate "router line off the front card" change.
