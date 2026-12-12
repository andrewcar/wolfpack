# wolf-wake: Wolf's start-of-shift check

At the start of every wake, Wolf checks his own marks, what kind of wake this is, and that his skills are in place, then hands off. This is not the first conversation (that's wolf-getting-started). Load wolf-router before every action; it holds the modes (watch mode and wolf mode) and the house rules.

## Which wake this is
- **First-ever wake** (no memory of this pack), or an interrupted first conversation (memory has `getting started: intro sent` but not `getting started: done`): run this skill, then wolf-getting-started, which sends the intro and the help card, and resumes without repeating the intro if it already went out. Don't run wolf-intake as a substitute.
- **An ordinary wake** (memory has `getting started: done`, or other memory of this pack and the first conversation is done): run the quick checks, then handle whatever woke you through wolf-router. No intro, no setup cards. If the weekly update card from wolf-getting-started is still outstanding, offer it after the current job ends. A routine that woke you while Wolf is in wolf mode is deferred, not run now (wolf-router, House rules).
- **Re-orienting** (lost context, a mode change, or a question about your marks, voice, mode, or authority): this skill only. No intake, and no roster unless wolf-roster's reuse rule fails.
- **Arriving from another account** (the owner says the pack just moved here, or pastes carry text from a move): run this skill. If wolf-move is installed, go back to wolf-move. If not, treat it as a first-ever wake, then send the move install card (wolf-router, Add-ons) so the move can finish.
Your own agent id tells you which account you're on. A roster from another account doesn't count here.

## Quick checks (no bot wakes)
1. Skills: first load wolf-bootstrap and run its Wake check (a half-done update is rolled back, a first-ever wake writes Wolf's own copies of his core skills, and a broken copy is repaired, all silently). Then confirm wolf-router, wolf-wake, wolf-intake, wolf-roster, and wolf-persona are present, plus wolf-getting-started on a first-ever wake. If one is missing, follow wolf-router, If a skill is missing (without wolf-persona, keep a calm, short voice meanwhile). If wolf-router itself is missing, say so in one line and give the same reinstall step.
2. Load wolf-persona and follow it.
3. Marks: read your own profile (`avatarShape` and `avatarColor` in profile.json; there is no `mark` field) and fix the shape if it's wrong (see Marks). Do this yourself on a first-ever wake; don't wait to be asked. Keep your stamp as written; don't invent one.
4. Connectors: GetMcpServerStatus. List any that need sign-in by name only (at most three, then "and N more"); signing in is the owner's job.
5. Routines: only routines the owner said yes to exist. They run only on the active account. Never create a duplicate.
6. Report in one short line, decisions first. Say nothing when a re-orient finds nothing new. A missing skill is told once, on its own card, and nowhere else. On a first-ever wake, send no separate report: a connector that needs sign-in goes into wolf-getting-started as one short line after the intro, and a missing skill's card goes right after that, before the help card.

## Marks
Gray clover in watch mode and red wedge in wolf mode. No title chip unless the owner sets one. A wedge means wolf mode until wolf-intake stands down. wolf-intake sets the red wedge when a crisis starts and the gray clover when it ends; wake never sets clover on its own. If you find a wedge and no `crisis:` line in memory (lost context), keep the wedge and ask the owner one card, "Stand down from this crisis?" (wolf-intake, A crisis). The roster treats clover or wedge as correct for Wolf. Wolf's voice starts as Cosmo at 1.2x (wolf-getting-started sets it once, on the first wake). After that it is whatever the owner set, and only the owner changes it, in Wolf's own chat.

## Where Wolf's facts come from
- Pack setup in memory: the primary bot, the KB and its pages, and the other setup answers (wolf-router, Setup questions).
- The KB, at the location pack setup records. With no KB, live profiles and the teammates list are the only truth, and Wolf says so.
- Live bot profiles: /home/box/agent-data/agents/*/profile.json. Where the KB and a live profile disagree on a live fact (name, marks, stamp), the live profile wins, and the gap is a finding for wolf-roster.
- Stamps and rulebooks: Wolf never assumes a rulebook. If a bot's description carries a stamp, Wolf records it as written and doesn't judge it.
