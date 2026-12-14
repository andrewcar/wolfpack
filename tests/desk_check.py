#!/usr/bin/env python3
"""Desk-check suites: each scenario step must be backed by text the bot will actually read.
A step passes when every quoted anchor is present in the named shipped file."""
import os, sys
ROOT = os.environ.get("WOLF_DESK_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import json
META = json.load(open(os.path.join(ROOT, "core/meta.json")))
VER = META["version"]; VN = int(VER.split("(")[1].rstrip(")")); VDIR = "core/releases/%s-%d/" % (VER.split(" ")[0], VN)
IDROOT = META.get("idRoot", "wolf-"); BASE = META.get("baseLink", "https://raw.githubusercontent.com/andrewcar/wolfpack/main/")
PROD_BASE = "https://raw.githubusercontent.com/andrewcar/wolfpack/main/"
def sub(a): return a.replace("wolf-live-", IDROOT + "live-").replace(PROD_BASE, BASE)
REL = VDIR
BT = chr(96)
K = "template/skills/wolf-bootstrap/SKILL.md"
def P(n): return "template/skills/%s/SKILL.md" % n
R, U, W = sub(REL + "wolf-live-router.md"), sub(REL + "wolf-live-updates.md"), sub(REL + "wolf-live-wake.md")
G = sub(REL + "wolf-live-getting-started.md")
SUITES = {
 "Bootstrap first wake": [
  ("wake pointer forwards to its live copy, Repair writes it on first wake", P("wolf-wake"), ["Load `wolf-live-wake` with the Skill tool", "on a first-ever wake, that writes the live copies"]),
  ("live wake runs the kernel check first", W, ["first load wolf-bootstrap and run its Wake check"]),
  ("no live core means Materialize", K, ["No live core means Materialize"]),
  ("index checked against the install pin", K, ["install pin: Wolf core " + VER + " | release " + VDIR + "release.json", "check its sha256 equals the pin's"]),
  ("router written last", K, ["(the router is always last)"]),
  ("shared library, default scope", K, ["UpdateSkill with its default scope, the owner's shared skill library", "Never ask for bot scope", "this bot cannot keep skills of its own"]),
  ("silent on success", K, ["say nothing to the owner: this is the version they installed"]),
  ("state folder per bot", K, ["/workspace/wolf-core/<this bot's own id>/", "never a shared path"]),
  ("getting-started still sends intro + help card", G, ["I'm Wolf. I keep your bots out of each other's way.", "wolf-router, Help"]),
  ("offline first wake: quiet retry, card after three", K, ["Retry quietly at the next wake", "After the third failed try"]),
 ],
 "Edited copy vs foreign stand-in (T9, T10e)": [
  ("a deleted id is created, never updated", K, ["if the id isn't there (a first write, or a skill someone deleted), use UpdateSkill **create**", "The folder is only a hint"]),
  ("an existing id is updated", K, ["if it is there, use UpdateSkill **update**"]),
  ("fallback: update refused as missing is retried once as create", K, ["**Fallback, once:**", "if update is refused because the id doesn't exist (\"no skill with id ... exists\"), retry once as **create** with the same name, description and text"]),
  ("fallback: create refused as existing is retried once as update, only after the guards pass again", K, ["If create is refused because the id already exists (\"already exists\")", "first check the allow-list, the claim and the never-overwrite rule again for that id", "only if they pass, retry once as **update**"]),
  ("fallback never repeats and ignores other errors", K, ["Never retry more than once, and never fall back on any other error."]),
  ("the release folder of the previous version stays for rollback", None, None),
  ("restore follows the same create-or-update rule", K, ["(create if the id is gone, update if it is there)"]),
  ("own edited copy (no stamp) is provable by record, claim and description", K, ["its id is in `owned.json`", "this bot holds the claim", "its description, read as in Read a description, is the one recorded there"]),
  ("owner's edit saved before replacement", K, ["Before it is replaced, its current text is saved to `backups/edited/<n>/<id>.md`"]),
  ("foreign stand-in is refused with the standard line", K, ["a copy another Wolf or the owner created with the same id has a different description and is refused", "A skill with that name already exists and isn't Wolf's, so I changed nothing."]),
  ("repair names the saved copy in one line", K, ["I restored <skill>. Your edited copy is saved in <path>."]),
  ("repair leaves an unproven copy alone", K, ["A copy that isn't proven Wolf's is left alone"]),
  ("description is read from the saved file's YAML front matter, not the raw description: line", K, ["**Read a description:**", "the text right after `description:` can be just `>-`", "Never compare the raw `description:` line"]),
  ("every front matter form is decoded: plain, quoted, folded, literal, CRLF", K, ["plain, single-quoted (`''` is one quote)", "double-quoted (backslash escapes", "folded (`>`, `>-`, `>+`", "literal (`|`, `|-`, `|+`", "lines may end in CRLF or trailing spaces"]),
  ("descriptions compare after trimming, trailing newline included", K, ["**the same** when they match after trimming whitespace (a trailing newline included) from both ends"]),
  ("the edited-copy proof uses the decoded description", K, ["its description, read as in Read a description, is the one recorded there"]),
  ("exact backup and sums file names", K, ["`backups/<version>/<live id>.md`", "`index sha256 <hex>`", "`<sha256>  <live id>.md`"]),
  ("owned.json format and when it is written", K, ["`owned.json` is", "updated after every verified write or restore", "never listing an id Wolf didn't write"]),
  ("rollback of the run's own writes is not an edit", K, ["these are Wolf's own writes of this run, so they are not saved as edited copies"]),
  ("edited snapshots are never deleted by retention", K, ["never delete `backups/edited/`"]),
 ],
 "Update N to N+1": [
  ("updates watch the release pointer the template ships", U, ["**Wolf core** uses a release pointer", "<the release link this template ships>"]),
  ("the template ships that watch line", "template/memory.txt", ["wolf-core-release.json | installed " + VER + " | skipped none"]),
  ("pointer -> index sha/size check", U, ["check the index's size and sha256 against the pointer"]),
  ("border check covers every file", U, ["- **Files:** for `Wolf core`, every index entry's size and sha256 must match"]),
  ("one card with index sha", U, ["Index <first 12 hex of the index sha256>. Apply this update?", "Apply this update"]),
  ("nothing without the tap", U, ["Nothing changes without the owner's tap"]),
  ("apply goes to the kernel", U, ["load wolf-bootstrap and run Apply"]),
  ("kernel: card sha must still match", K, ["the index sha still equals the one on the card"]),
  ("kernel: snapshot before write, keep two", K, ["Snapshot:", "Keep only the two newest core backup folders"]),
  ("kernel: owner's notes kept", K, ["that section unchanged"]),
  ("kernel: smoke test then commit", K, ["## Smoke test", "Applied Wolf core <version>."]),
  ("weekly check opt-in, created paused", U, ['create a routine named "Wolf updates" paused', "Wolf starts with no routines"]),
  ("old v10 record gets the fresh-install line, no Apply", U, ["that is an older install", "offer no Apply"]),
 ],
 "Failed write mid-update rolls back": [
  ("journal tracks the in-flight skill", K, ["Set `writing` to a skill's name just before writing it", "a write can land even when its read-back fails"]),
  ("any failure in write or smoke rolls back", K, ["**Any failure in 4 or 5:** Roll back now"]),
  ("rollback restores in-flight + done, reverse order", K, ["restore the skill named in the journal's `writing` (if any) and then every skill in its `done` list, in reverse order"]),
  ("never-landed write left alone", K, ["that write never landed"]),
  ("owner card after rollback", K, ["The update didn't finish, so I put <old version> back. Try again?"]),
  ("checksum mismatch: nothing written", K, ["One mismatch anywhere stops the whole run before any write"]),
  ("interrupted run: next wake rolls back, never forward", K, ["A journal is present (an interrupted run)", "Never finish a half-done update forward"]),
 ],
 "Broken live copy -> safe mode": [
  ("pointer: missing/unstamped -> Repair", P("wolf-router"), ["doesn't start with a `wolf-core` stamp line, load `wolf-bootstrap` and run Repair"]),
  ("pointer: Repair fails -> Safe mode", P("wolf-router"), ["If Repair can't finish, follow Safe mode."]),
  ("safe mode: read-only, no improvising", P("wolf-router"), ["Never improvise this skill's job", "Do only read-only things"]),
  ("safe mode: one repair card that can repair", P("wolf-router"), ['"My Wolf skills need a repair. Repair now?"', '"Repair now" (recommended)', "run Repair"]),
  ("safe mode in all nine pointers", None, None),
  ("first-run entry forwards to the live getting-started copy", P("wolf-first-run"), ["name: wolf-first-run", "Load " + BT + "wolf-live-getting-started" + BT + " with the Skill tool and follow only it", "load " + BT + "wolf-bootstrap" + BT + " and run Repair"]),
  ("template names wolf-first-run as its getting-started skill, with the staging steps", "template/TEMPLATE.md", ["getting-started skill to **wolf-first-run**", "wolf-first-run"]),
  ("kernel lists wolf-first-run among the read-only pointers", K, ["and wolf-first-run (the template's first-run entry"]),
  ("safe mode: routines deferred", P("wolf-intake"), ["A routine that fires in safe mode doesn't run"]),
  ("repair puts back the installed version only", K, ["they never move to a newer one"]),
  ("router: Repair before the reinstall card", R, ["load wolf-bootstrap and run Repair first"]),
 ],
 "help routing": [
  ("router pointer keeps the help trigger", P("wolf-router"), ['whenever anyone says \\"help\\"']),
  ("pointer forwards to live router", P("wolf-router"), ["Load `wolf-live-router` with the Skill tool and follow only it"]),
  ("live router has the help card", R, ["## Help", "Put out a fire", "Sort out bots stepping on each other", "Install an add-on", "See how things are going"]),
  ("live copies explained; plain names still used", R, ["the template's `wolf-<name>` skills only point to them"]),
  ("live description also triggers on help", sub(REL + "release.json"), ["Wolf only: live copy of wolf-router, preferred over the template pointer."]),
 ],
 "Version answer": [
  ("router row", R, ["| The owner asks which version Wolf is, what version he's on, or what's new in Wolf | wolf-updates, Version question |"]),
  ("two-line answer", U, ['"Wolf core <version>." then "New: <the `new:` text from that line>."']),
  ("no card, no fetch", U, ["No card, no fetch."]),
  ("what's new saved at commit", K, ["new: <changelog, up to 140 characters>"]),
  ("mismatch -> Repair first", U, ["If the stamps disagree with memory, run wolf-bootstrap, Repair first"]),
 ],
 "Add-ons through the same writer": [
  ("router install saves through the kernel", R, ["through wolf-bootstrap, Add-on write"]),
  ("kernel requires sha256 + bytes", K, ["Every listed skill needs `sha256` and `bytes`"]),
  ("updates: add-on apply via kernel", U, ["or Add-on write for a"]),
 ],
 "Prefix isolation and collision guard": [
  ("one config block holds id root, base link and pin", K, ["## Config", "- id root: wolf-", "- base link: https://raw.githubusercontent.com/andrewcar/wolfpack/main/", "- install pin: Wolf core " + VER]),
  ("live id rule uses the id root", K, ["**<id root>live-<name>**", "**<id root><name>**"]),
  ("fetch only from the configured base link", K, ["fetch only from the base link in Config"]),
  ("live copies are described Wolf only", K, ['starts with "Wolf only:"', "so other bots ignore it"]),
  ("a test Wolf has another id root", K, ["A test Wolf is built with another id root"]),
  ("allow-list of ids", K, ["**Allow-list:**", "Never write a pointer, wolf-bootstrap, or any other id"]),
  ("index must name this id root, ids and descriptions follow the rule", K, ["An index must name this id root", "every entry's " + BT + "live" + BT + " must equal the rule above", "This release isn't for this install. Nothing changed."]),
  ("never overwrite what isn't Wolf's", K, ["**Never overwrite what Wolf can't prove he wrote.**", "A skill with that name already exists and isn't Wolf's, so I changed nothing.", "nothing half written"]),
  ("claim: one Wolf writes", K, ["**One Wolf writes (the claim):**", "<id root>claim.json", "this Wolf is attached", "take it over"]),
  ("attached Wolf's one line", K, ["Another Wolf on this account looks after the shared Wolf skills, so I changed nothing."]),
  ("skip already verified copies on first write", K, ["Skip a skill that is already verified for this version"]),
  ("add-on ids follow the id root, legacy copy adopted after a snapshot", K, ["saved under <id root><name>", "an older unstamped copy of that add-on may be replaced after a snapshot"]),
  ("router explains live copies in the shared library", R, ["in the owner's shared skill library", "each described as \"Wolf only\""]),
  ("no literal live id in the live router or updater text of a test build", None, None),
 ],
 "Rollback on request": [
  ("router row", R, ["wolf-updates, Rollback"]),
  ("card", U, ['"Go back to Wolf core <prev>?"', "Wolf keeps the two most recent earlier versions"]),
  ("kernel restores router first, sets skipped", K, ["the router first, each verified", "set `skipped <the version you left>`"]),
 ],
}
def main():
    total = ok_all = 0; out = []
    for suite, steps in SUITES.items():
        ok = 0
        for name, path, anchors in steps:
            if path is None and name.startswith("no literal"):
                good = "wolf-live-" not in open(os.path.join(ROOT, "core/src/wolf-router.md")).read() + open(os.path.join(ROOT, "core/src/wolf-updates.md")).read() + open(os.path.join(ROOT, "core/kernel/wolf-bootstrap.md")).read()
            elif path is None and name.startswith("the release folder of the previous"):
                prev = "core/releases/%s-%d/release.json" % (VER.split(" ")[0], VN - 1)
                good = (VN <= 35 or os.path.exists(os.path.join(ROOT, prev))) and json.load(open(os.path.join(ROOT, "wolf-core-release.json")))["release"] == VDIR + "release.json"
            elif path is None:  # all eight pointers carry the same safe mode
                safe = open(os.path.join(ROOT, "core/kernel/pointer-safe-mode.md")).read()
                good = all(safe in open(os.path.join(ROOT, P(n))).read() for n in ["wolf-router","wolf-wake","wolf-intake","wolf-roster","wolf-getting-started","wolf-updates","wolf-council","wolf-persona","wolf-first-run"])
            else:
                text = open(os.path.join(ROOT, path)).read()
                missing = [a for a in anchors if sub(a) not in text]
                good = not missing
            ok += good
            if not good: out.append("  FAIL %s: %s" % (name, missing if path else "safe mode"))
        out.insert(len(out) - sum(1 for _ in []), "")
        out.append("%s: %d/%d" % (suite, ok, len(steps)))
        total += len(steps); ok_all += ok
    out.append("TOTAL %d/%d" % (ok_all, total))
    print("\n".join(l for l in out if l))
    return 0 if ok_all == total else 1
if __name__ == "__main__":
    sys.exit(main())
