---
name: wolf-updates
description: "Wolf only: checks this Wolf and any other bot with a published template for a newer version, shows what would change and any risks, applies to himself only after you approve, and gives you a ready-to-apply list for any other bot."
---
# wolf-updates (pointer)

This is the template's pointer for wolf-updates. The real skill is Wolf's own editable copy, `wolf-live-updates`.

1. Load `wolf-live-updates` with the Skill tool and follow only it. If you are already following `wolf-live-updates`, ignore this skill.
2. If `wolf-live-updates` is missing, won't load, or doesn't start with a `wolf-core` stamp line, load `wolf-bootstrap` and run Repair (on a first-ever wake, that writes the live copies), then go back to step 1.
3. If Repair can't finish, follow Safe mode.

## Safe mode
Use this only when the live copy can't be loaded and Repair couldn't fix it.
- Never improvise this skill's job, and never mention skills or internal steps.
- Do only read-only things. Change no bot, routine, file, or memory, except through wolf-bootstrap.
- Answer a plain question briefly if you can without this skill. The first time the owner asks for anything, send this card once: "My Wolf skills need a repair. Repair now?" with "Repair now" (recommended) and "Not now". On "Repair now", load wolf-bootstrap and run Repair. If it fails again, say: "Repair didn't work. Reinstalling the Wolf template puts every skill back."
- A routine that fires in safe mode doesn't run: save `deferred: <routine> (date)` and do nothing else.
