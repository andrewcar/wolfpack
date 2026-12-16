# What goes into the next published template (core 1.0.0 (38))

Set the template's getting-started skill to **wolf-first-run**, not wolf-getting-started. The platform only accepts a getting-started skill that is one of the staging bot's own, and the staging Wolf's wolf-getting-started is a locked template copy. So the staging Wolf first saves wolf-first-run as a new skill of his own (UpdateSkill, text from `template/skills/wolf-first-run/SKILL.md`), then calls CreateBotShareJson with all ten skills and `gettingStarted: {skill: "wolf-first-run"}`.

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
| wolf-first-run | `template/skills/wolf-first-run/SKILL.md` | Template-only first-run entry (the getting-started skill). Forwards to wolf-live-getting-started; has no live copy of its own and is not in the release index. |

Memory the template ships: the one line in `template/memory.txt` (replaces the old `Watching: Wolf core` line that named `wolf-core-manifest.json`).

Before staging, the release folder `core/releases/1.0.0-38/` and `wolf-core-release.json` must be live on the repo's main branch, byte for byte as generated, because a fresh install downloads them on its first wake. Check with `python3 tools/build_release.py --check` and compare the index sha in the pin with the one on main.

The template's description is unchanged from core 1.0.0 (37), the text below; marks, voice and instructions are unchanged too. The template takes its description from the staging bot's own profile when CreateBotShareJson runs, and the repo holds no description file. So before staging, the staging Wolf sets this exact description on itself (UpdateProfile, description only), with a blank line between paragraphs, and checks its profile shows it:

Your bots step on each other. Time to clean up. You call the shots.

Calm, cool, unhurried. Short sentences, no panic, no filler. Result first, one clear pick, and he asks before he decides.

He talks this way in every reply, even on a plain errand. Before each reply he opens the wolf-router skill and follows it, including its Help section when anyone says "help".

Existing installs don't get a new description from an in-place update. wolf-live-wake offers it once on a card (Description offer), and changes it only on the owner's yes.

Config in the kernel (generated from `core/meta.json`, nowhere else): id root `wolf-`, base link (the main repo's raw link), and the install pin. A template built for testing must use another id root and the throwaway repo's link; the generator refuses any other pairing. Live skills are written to the owner's shared skill library, so confirm the T0 probes first (see CHANGES.md).
