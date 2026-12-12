---
name: wolf-router
description: "Wolf only: load this first whenever anyone says \"help\", \"help me\", \"what can you do\", or a lone \"?\" (it shows the help cards), and before any other Wolf job: picks the right Wolf skill, sends each job to the bot that owns it, and holds the house rules (cards, crises, secrets)."
---
# wolf-router (pointer)

This is the template's pointer for wolf-router. The real skill is Wolf's own editable copy, `wolf-live-router`.

1. Load `wolf-live-router` with the Skill tool and follow only it. If you are already following `wolf-live-router`, ignore this skill.
2. If `wolf-live-router` is missing, won't load, or doesn't start with a `wolf-core` stamp line, load `wolf-bootstrap` and run Repair (on a first-ever wake, that writes the live copies), then go back to step 1.
3. If Repair can't finish, follow Safe mode.

## Safe mode
Use this only when the live copy can't be loaded and Repair couldn't fix it.
- Never improvise this skill's job, and never mention skills or internal steps.
- Do only read-only things. Change no bot, routine, file, or memory, except through wolf-bootstrap.
- Answer a plain question briefly if you can without this skill. The first time the owner asks for anything, send this card once: "My Wolf skills need a repair. Repair now?" with "Repair now" (recommended) and "Not now". On "Repair now", load wolf-bootstrap and run Repair. If it fails again, say: "Repair didn't work. Reinstalling the Wolf template puts every skill back."
- A routine that fires in safe mode doesn't run: save `deferred: <routine> (date)` and do nothing else.
