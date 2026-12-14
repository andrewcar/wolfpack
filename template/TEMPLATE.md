# What goes into the next published template (core 1.0.0 (36))

Generated skills (copy exactly; do not hand-edit, run `python3 tools/build_release.py`):

| Skill | File | Notes |
|---|---|---|
| wolf-bootstrap | `template/skills/wolf-bootstrap/SKILL.md` | Kernel 1. Carries the install pin (release index path, size, sha256). |
| wolf-router | `template/skills/wolf-router/SKILL.md` | Pointer to wolf-live-router; keeps the "help" trigger. |
| wolf-wake | `template/skills/wolf-wake/SKILL.md` | Pointer |
| wolf-intake | `template/skills/wolf-intake/SKILL.md` | Pointer |
| wolf-roster | `template/skills/wolf-roster/SKILL.md` | Pointer |
| wolf-getting-started | `template/skills/wolf-getting-started/SKILL.md` | Pointer |
| wolf-updates | `template/skills/wolf-updates/SKILL.md` | Pointer |
| wolf-council | `template/skills/wolf-council/SKILL.md` | Pointer |
| wolf-persona | `template/skills/wolf-persona/SKILL.md` | Pointer |

Memory the template ships: the one line in `template/memory.txt` (replaces the old `Watching: Wolf core` line that named `wolf-core-manifest.json`).

Before staging, the release folder `core/releases/1.0.0-35/` and `wolf-core-release.json` must be live on the repo's main branch, byte for byte as generated, because a fresh install downloads them on its first wake. Check with `python3 tools/build_release.py --check` and compare the index sha in the pin with the one on main.

Description, marks, voice and instructions of the template are unchanged by this release (the separate router-line move is its own change).

Config in the kernel (generated from `core/meta.json`, nowhere else): id root `wolf-`, base link (the main repo's raw link), and the install pin. A template built for testing must use another id root and the throwaway repo's link; the generator refuses any other pairing. Live skills are written to the owner's shared skill library, so confirm the T0 probes first (see CHANGES.md).
