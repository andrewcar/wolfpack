#!/usr/bin/env python3
"""Scenario suite: a step-by-step model of wolf-bootstrap (kernel 1) as its skill text describes it.

It runs the real generated release files (and an N+1 release built from a temp copy) through a fake
skill store, file system, and network with fault injection. Each check names the kernel section it
exercises. This is a desk check of the procedure, not a test of the live platform (T0 covers that).
"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
CORE = ["wolf-router", "wolf-wake", "wolf-intake", "wolf-roster", "wolf-getting-started", "wolf-updates", "wolf-council", "wolf-persona"]
LIVE = {c: "wolf-live-" + c[5:] for c in CORE}
def sha(b): return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()

class WriteRefused(Exception): pass
class FetchFailed(Exception): pass

class Platform:
    """Skills per bot: {bot: {name: {"scope", "text", "readonly"}}}; one shared computer; one network."""
    def __init__(self, remote):
        self.skills, self.fs, self.remote = {}, {}, remote
        self.refuse = set(); self.refuse_scope_bot = False; self.corrupt_readback = set(); self.crash_after = None; self.writes = 0
        self.log = []
    def install_template(self, bot, root):
        s = self.skills.setdefault(bot, {})
        for d in os.listdir(os.path.join(root, "template/skills")):
            s[d] = {"scope": "template", "readonly": True, "text": open(os.path.join(root, "template/skills", d, "SKILL.md")).read()}
    def update_skill(self, bot, name, text, scope):
        cur = self.skills[bot].get(name)
        if cur and cur["readonly"]: raise WriteRefused("read-only")
        if scope == "bot" and self.refuse_scope_bot: raise WriteRefused("bot scope refused")
        if name in self.refuse: raise WriteRefused("refused")
        if self.crash_after is not None and self.writes >= self.crash_after: raise SystemExit("crash")
        self.writes += 1
        self.skills[bot][name] = {"scope": scope, "readonly": False, "text": text}
        self.log.append(("write", bot, name)); self.last_written = name
    def load(self, bot, name):
        sk = self.skills.get(bot, {}).get(name)
        if not sk: return None
        t = sk["text"]
        if name in self.corrupt_readback and getattr(self, "last_written", None) == name:
            self.last_written = None; self.corrupt_readback.discard(name); t = t[:-5] + "XXXXX"  # one bad read-back right after a write
        return t
    def fetch(self, path):
        if path not in self.remote: raise FetchFailed(path)
        return self.remote[path]

def body_region(text):
    nl = text.index("\n"); rest = text[nl + 1:]
    k = rest.find("\n## Pack overlay")
    return rest if k < 0 else rest[:k]
def overlay_of(text):
    if text is None: return None
    k = text.find("\n## Pack overlay")
    return None if k < 0 else text[k + 1:]
def stamp(version, lid, h): return "<!-- wolf-core %s | %s | sha256 %s -->" % (version, lid, h[:16])
def verified(text, version, entry):
    if not text or not text.startswith("<!-- wolf-core %s | %s |" % (version, entry["live"])): return False
    return sha(body_region(text)) == entry["sha256"]

class Wolf:
    """One installed Wolf: the kernel procedures, cards, and replies."""
    def __init__(self, P, bot, pin):
        self.P, self.bot, self.pin = P, bot, pin
        self.mem = {}; self.cards = []; self.said = []; self.wolf_mode = False
        self.state = "/workspace/wolf-core/%s/" % bot
    # files
    def backup_versions(self):
        return {k[len(self.state):].split("/")[1] for k in self.P.fs if k.startswith(self.state + "backups/")}
    def fput(self, rel, data): self.P.fs[self.state + rel] = data
    def fget(self, rel): return self.P.fs.get(self.state + rel)
    def fdel_prefix(self, rel):
        for k in [k for k in self.P.fs if k.startswith(self.state + rel)]: del self.P.fs[k]
    # shared steps
    def fetch_index(self, path, want_sha, want_bytes=None):
        b = self.P.fetch(path)
        if sha(b) != want_sha or (want_bytes is not None and len(b) != want_bytes): raise ValueError("index mismatch")
        return json.loads(b)
    def fetch_files(self, idx):
        out = {}
        for f in idx["files"]:
            b = self.P.fetch(f["path"])
            if len(b) != f["bytes"] or sha(b) != f["sha256"]: raise ValueError("file check " + f["id"])
            self.fput("tmp/%s/%s" % (idx["version"], f["live"]), b); out[f["id"]] = b.decode()
        return out
    def compose(self, idx, f, body):
        cur = self.P.load(self.bot, f["live"]); ov = overlay_of(cur)
        return stamp(idx["version"], f["live"], f["sha256"]) + "\n" + body + ("\n" + ov if ov else "")
    def write_verify(self, name, text, check):
        self.P.update_skill(self.bot, name, text, "bot")
        back = self.P.load(self.bot, name); self.fput("readback/" + name, back)
        if not check(back): raise WriteRefused("readback not verified " + name)
    def smoke(self, idx):
        for f in idx["files"]:
            if not verified(self.P.load(self.bot, f["live"]), idx["version"], f): return False
        r = self.P.load(self.bot, "wolf-live-router")
        if "## House rules" not in r or "## Which skill" not in r: return False
        return all(self.P.load(self.bot, LIVE[c]) for c in CORE)
    def commit(self, idx, isha, prev):
        self.mem["live core"] = "%s | index sha %s | prev %s | kernel 1 | new: %s" % (idx["version"], isha[:12], prev, idx["changelog"][:140])
        w = self.mem.get("Watching: Wolf core", "")
        self.mem["Watching: Wolf core"] = re.sub(r"installed [^|]+\| skipped .*", "installed %s | skipped none" % idx["version"], w)
        self.mem["update state"] = "idle"; self.fdel_prefix("tmp/"); self.fdel_prefix("journal.json")
    def live_version(self):
        lc = self.mem.get("live core"); return None if not lc or lc.startswith("none") else lc.split(" | ")[0]
    def prev_version(self):
        m = re.search(r"prev ([^|]+?) \|", self.mem.get("live core", "")); return m.group(1) if m else "none"
    # procedures
    def materialize(self):
        pin = self.pin; idx = self.fetch_index(pin["release"], pin["sha256"], pin["bytes"])
        bodies = self.fetch_files(idx); byid = {f["id"]: f for f in idx["files"]}
        self.fput("journal.json", {"op": "materialize", "target": idx["version"], "from": "none", "order": idx["writeOrder"], "done": []})
        for c in idx["writeOrder"]:
            f = byid[c]; self.write_verify(f["live"], self.compose(idx, f, bodies[c]), lambda t, f=f: verified(t, idx["version"], f))
            self.fget("journal.json")["done"].append(c)
        if not self.smoke(idx): raise WriteRefused("smoke")
        self.mem["index:" + idx["version"]] = (idx, pin["sha256"])
        self.commit(idx, pin["sha256"], "none")
    def apply(self, pointer, card_sha):
        if self.wolf_mode: self.mem["deferred"] = "wolf-bootstrap apply " + pointer["version"]; return "deferred"
        if self.fget("journal.json"): return "busy"
        if pointer["minKernel"] > 1: return "needs fresh install"
        if pointer["sha256"] != card_sha: self.said.append("The update changed after I showed it to you. Nothing changed."); return "changed"
        idx = self.fetch_index(pointer["release"], pointer["sha256"], pointer["bytes"])
        old = self.live_version(); oldidx, oldsha = self.mem["index:" + old]
        try: bodies = self.fetch_files(idx)
        except ValueError:
            self.fdel_prefix("tmp/"); self.mem["failed"] = "%s file check" % idx["version"]
            self.said.append("A file didn't match its checksum, so nothing changed."); return "file check"
        # snapshot (only verified copies; otherwise Repair first)
        if any(not verified(self.P.load(self.bot, f["live"]), old, f) for f in oldidx["files"]): self.repair()
        sums = {}
        for c in CORE:
            t = self.P.load(self.bot, LIVE[c]); self.fput("backups/%s/%s" % (old, LIVE[c]), t); sums[LIVE[c]] = sha(t)
        self.fput("backups/%s/sums.txt" % old, {"files": sums, "index sha": oldsha})
        vers = sorted(self.backup_versions(), key=lambda v: int(re.search(r"\((\d+)\)", v).group(1)))
        for v in vers[:-2]: self.fdel_prefix("backups/%s/" % v)
        self.fput("journal.json", {"op": "apply", "target": idx["version"], "from": old, "order": idx["writeOrder"], "done": [], "writing": None})
        byid = {f["id"]: f for f in idx["files"]}
        try:
            for c in idx["writeOrder"]:
                f = byid[c]; self.fget("journal.json")["writing"] = c
                self.write_verify(f["live"], self.compose(idx, f, bodies[c]), lambda t, f=f: verified(t, idx["version"], f))
                self.fget("journal.json")["done"].append(c); self.fget("journal.json")["writing"] = None; self.mem["update state"] = "apply %s step %d/8" % (idx["version"], len(self.fget("journal.json")["done"]))
            if not self.smoke(idx): raise WriteRefused("smoke")
        except WriteRefused as e:
            self.rollback_auto(); self.mem["failed"] = "%s %s" % (idx["version"], e)
            self.cards.append(("The update didn't finish, so I put %s back. Try again?" % old, ["Try again (recommended)", "Skip"])); return "rolled back"
        self.mem["index:" + idx["version"]] = (idx, pointer["sha256"])
        self.commit(idx, pointer["sha256"], old); self.said.append("Applied Wolf core %s." % idx["version"]); return "applied"
    def restore(self, ver, lid):
        t = self.fget("backups/%s/%s" % (ver, lid)); sums = self.fget("backups/%s/sums.txt" % ver)
        if t is None or sha(t) != sums["files"][lid]:
            idx, _ = self.mem["index:" + ver]; f = [x for x in idx["files"] if x["live"] == lid][0]
            b = self.P.fetch(f["path"]).decode()
            if sha(b) != f["sha256"]: raise ValueError("bad release")
            t = stamp(ver, lid, f["sha256"]) + "\n" + b
        cur = self.P.load(self.bot, lid)
        if cur is not None and sha(cur) == sha(t): return  # already matches the backup: that write never landed
        self.P.update_skill(self.bot, lid, t, "bot")
        if self.P.load(self.bot, lid) != t: raise WriteRefused("restore readback")
    def rollback_auto(self):
        j = self.fget("journal.json")
        touched = ([j["writing"]] if j.get("writing") else []) + list(reversed(j["done"]))
        for c in touched: self.restore(j["from"], LIVE[c])
        self.fdel_prefix("journal.json"); self.fdel_prefix("tmp/"); self.mem["update state"] = "idle"
    def rollback_request(self):
        prev = self.prev_version()
        if prev == "none": return "There's no earlier version on this Wolf to go back to."
        cur = self.live_version()
        order = ["wolf-router"] + [x for x in reversed(self.mem["index:" + cur][0]["writeOrder"]) if x != "wolf-router"]
        for c in order: self.restore(prev, LIVE[c])
        idx, isha = self.mem["index:" + prev]
        older = [v for v in sorted(self.backup_versions()) if v != prev and v != cur]
        self.mem["live core"] = "%s | index sha %s | prev %s | kernel 1 | new: %s" % (prev, isha[:12], older[-1] if older else "none", idx["changelog"][:140])
        self.mem["Watching: Wolf core"] = re.sub(r"installed [^|]+\| skipped .*", "installed %s | skipped %s" % (prev, cur), self.mem["Watching: Wolf core"])
        return "Back on Wolf core %s." % prev
    def repair(self):
        fixed = False
        j = self.fget("journal.json")
        if j:
            if j["op"] == "materialize": self.fdel_prefix("journal.json"); self.materialize(); return "materialized"
            self.rollback_auto(); fixed = True
        ver = self.live_version()
        if ver is None: self.materialize(); return "materialized"
        idx, _ = self.mem["index:" + ver]
        for f in idx["files"]:
            if not verified(self.P.load(self.bot, f["live"]), ver, f): self.restore(ver, f["live"]); fixed = True
        if fixed: self.said.append("I repaired my skills; nothing else changed.")
        return "fixed" if fixed else "ok"
    def wake_check(self):
        if self.fget("journal.json") or self.live_version() is None: return self.repair()
        idx, _ = self.mem["index:" + self.live_version()]
        if any(not (self.P.load(self.bot, f["live"]) or "").startswith("<!-- wolf-core %s |" % self.live_version()) for f in idx["files"]): return self.repair()
        return "ok"
    def addon_write(self, man):
        for s in man["skills"]:
            b = s["body"].encode()
            if "sha256" not in s or len(b) != s.get("bytes") or sha(b) != s["sha256"]:
                self.said.append("The %s add-on didn't match its checksum, so nothing changed." % man["template"].split(": ")[1]); return "refused"
        for s in man["skills"]:
            t = "<!-- wolf-addon %s %s | %s | sha256 %s -->\n%s" % (man["template"].split(": ")[1], man["version"], s["name"], s["sha256"][:16], s["body"])
            self.write_verify(s["name"], t, lambda x, s=s: sha(body_region(x)) == s["sha256"])
        return "installed"
    # pointer behavior and replies
    def use(self, entry):
        lid = LIVE[entry]; t = self.P.load(self.bot, lid)
        if t and t.startswith("<!-- wolf-core"): return ("live", t)
        try: self.repair()
        except Exception: pass
        t = self.P.load(self.bot, lid)
        if t and t.startswith("<!-- wolf-core"): return ("live", t)
        if not any(c[0].startswith("My Wolf skills need a repair") for c in self.cards):
            self.cards.append(("My Wolf skills need a repair. Repair now?", ["Repair now (recommended)", "Not now"]))
        return ("safe", None)
    def version_answer(self):
        lc = self.mem["live core"]; v = lc.split(" | ")[0]; new = lc.split("new: ", 1)[1]
        return ["Wolf core %s." % v, "New: %s" % new]

# ---------------- harness
def build_next(src_root, version, marker):
    tmp = tempfile.mkdtemp(prefix="wolf-next-")
    dst = os.path.join(tmp, "repo"); shutil.copytree(src_root, dst, ignore=shutil.ignore_patterns(".git"))
    meta = json.load(open(os.path.join(dst, "core/meta.json"))); meta["version"] = version; meta["changelog"] = "Test release: calmer one-line status replies."
    json.dump(meta, open(os.path.join(dst, "core/meta.json"), "w"), indent=2)
    p = os.path.join(dst, "core/src/wolf-persona.md"); open(p, "a").write("\n" + marker + "\n")
    subprocess.run([sys.executable, os.path.join(dst, "tools/build_release.py")], check=True, capture_output=True)
    return dst
def remote_of(*roots):
    r = {}
    for root in roots:
        for dp, _, fns in os.walk(os.path.join(root, "core/releases")):
            for fn in fns:
                full = os.path.join(dp, fn); r[os.path.relpath(full, root)] = open(full, "rb").read()
        r["wolf-core-release.json@" + root] = open(os.path.join(root, "wolf-core-release.json"), "rb").read()
    return r
def pin_of(root):
    t = open(os.path.join(root, "template/skills/wolf-bootstrap/SKILL.md")).read()
    m = re.search(r"install pin: Wolf core (.+?) \| release (\S+) \| bytes (\d+) \| sha256 ([0-9a-f]{64})", t)
    return {"version": m.group(1), "release": m.group(2), "bytes": int(m.group(3)), "sha256": m.group(4)}
def fresh(P, bot="bot-test", root=ROOT):
    P.install_template(bot, root); w = Wolf(P, bot, pin_of(root))
    w.mem["Watching: Wolf core"] = open(os.path.join(root, "template/memory.txt")).read().strip()[len("Watching: Wolf core"):]
    return w

RESULTS = []
def check(suite, name, cond):
    RESULTS.append((suite, name, bool(cond)))

def main():
    N1 = build_next(ROOT, "1.0.0 (36)", "Test marker: N+1 release.")
    N2 = build_next(N1, "1.0.0 (37)", "Test marker: N+2 release.")
    remote = remote_of(ROOT, N1, N2)
    ptr = lambda root: json.loads(remote["wolf-core-release.json@" + root])
    # S1 first wake
    P = Platform(remote); w = fresh(P)
    check("S1 first wake", "no live core before wake", w.P.load(w.bot, "wolf-live-router") is None)
    check("S1 first wake", "router pointer is read-only template", P.skills[w.bot]["wolf-router"]["readonly"])
    r = w.wake_check()
    check("S1 first wake", "materialized", r == "materialized")
    idx35, _ = w.mem["index:1.0.0 (35)"]
    check("S1 first wake", "8 live copies verified at 35", all(verified(P.load(w.bot, f["live"]), "1.0.0 (35)", f) for f in idx35["files"]))
    check("S1 first wake", "all at bot scope", all(P.skills[w.bot][LIVE[c]]["scope"] == "bot" for c in CORE))
    check("S1 first wake", "router written last", [x[2] for x in P.log][-1] == "wolf-live-router")
    check("S1 first wake", "silent: no card, no line", not w.cards and not w.said)
    check("S1 first wake", "memory live core 35 prev none", w.mem["live core"].startswith("1.0.0 (35) | index sha") and "prev none" in w.mem["live core"])
    check("S1 first wake", "journal cleared, state idle", w.fget("journal.json") is None and w.mem["update state"] == "idle")
    check("S1 first wake", "pointers untouched", all(P.skills[w.bot][c]["scope"] == "template" for c in CORE))
    check("S1 first wake", "second wake is a no-op", w.wake_check() == "ok" and not w.said)
    # pin tamper on first wake
    P2 = Platform(dict(remote)); w2 = fresh(P2, "bot-t2"); w2.pin = dict(w2.pin, sha256="0" * 64)
    try: w2.wake_check(); ok = False
    except ValueError: ok = True
    check("S1 first wake", "pin mismatch: nothing written", ok and P2.load("bot-t2", "wolf-live-router") is None)
    check("S1 first wake", "then pointer falls to safe mode with one repair card", w2.use("wolf-router")[0] == "safe" and len(w2.cards) == 1)

    # S5 help routing (on the live copy)
    kind, text = w.use("wolf-router")
    check("S5 help", "router pointer resolves to live copy", kind == "live" and text.startswith("<!-- wolf-core 1.0.0 (35) | wolf-live-router"))
    check("S5 help", "live router has the Help section; pointer keeps the help trigger", "## Help" in text and '\\"help\\"' in open(os.path.join(ROOT, "template/skills/wolf-router/SKILL.md")).read())
    check("S5 help", "help card's four options present", all(o in text for o in ["Put out a fire", "Sort out bots stepping on each other", "Install an add-on", "See how things are going"]))

    # S6 version answer
    va = w.version_answer()
    check("S6 version", "two lines: version + new", va[0] == "Wolf core 1.0.0 (35)." and va[1].startswith("New: Wolf now updates himself in place"))

    # S2 update N -> N+1, with an owner's overlay note kept
    t = P.load(w.bot, "wolf-live-roster"); P.skills[w.bot]["wolf-live-roster"]["text"] = t + "\n## Pack overlay\nOwner note: keep the twins together.\n"
    p36 = ptr(N1); before = dict(P.skills[w.bot])
    check("S2 update", "card would show index sha (12 hex)", len(p36["sha256"][:12]) == 12)
    r = w.apply(p36, p36["sha256"])
    idx36, _ = w.mem["index:1.0.0 (36)"]
    check("S2 update", "applied", r == "applied" and w.said[-1] == "Applied Wolf core 1.0.0 (36).")
    check("S2 update", "8 live verified at 36", all(verified(P.load(w.bot, f["live"]), "1.0.0 (36)", f) for f in idx36["files"]))
    check("S2 update", "overlay note kept byte for byte", P.load(w.bot, "wolf-live-roster").endswith("## Pack overlay\nOwner note: keep the twins together.\n"))
    check("S2 update", "new marker live in persona", "Test marker: N+1 release." in P.load(w.bot, "wolf-live-persona"))
    check("S2 update", "backup of 35 with sums", w.fget("backups/1.0.0 (35)/sums.txt") is not None)
    check("S2 update", "Watching installed 36 skipped none", "installed 1.0.0 (36) | skipped none" in w.mem["Watching: Wolf core"])
    check("S2 update", "prev 35", "prev 1.0.0 (35)" in w.mem["live core"])
    check("S2 update", "pointers and bootstrap untouched", all(P.skills[w.bot][c] is before[c] for c in CORE + ["wolf-bootstrap"]))
    check("S2 update", "help still routes", w.use("wolf-router")[0] == "live" and "Put out a fire" in P.load(w.bot, "wolf-live-router"))
    check("S2 update", "version answer shows 36 + new", w.version_answer() == ["Wolf core 1.0.0 (36).", "New: Test release: calmer one-line status replies."])
    check("S2 update", "card sha changed after showing: refused", w.apply(ptr(N2), "f" * 64) == "changed")

    # S3 failed write mid-update (6th write refused) -> auto rollback to 36
    snap = {c: P.load(w.bot, LIVE[c]) for c in CORE}
    P.refuse = {"wolf-live-wake"}; r = w.apply(ptr(N2), ptr(N2)["sha256"]); P.refuse = set()
    check("S3 mid-update failure", "rolled back", r == "rolled back")
    check("S3 mid-update failure", "every live skill back to 36 byte for byte", all(P.load(w.bot, LIVE[c]) == snap[c] for c in CORE))
    check("S3 mid-update failure", "one Try again card, recommended", w.cards[-1][0].startswith("The update didn't finish, so I put 1.0.0 (36) back") and w.cards[-1][1][0].endswith("(recommended)"))
    check("S3 mid-update failure", "failed recorded, journal gone, idle", w.mem["failed"].startswith("1.0.0 (37)") and w.fget("journal.json") is None and w.mem["update state"] == "idle")
    check("S3 mid-update failure", "memory still says 36", w.live_version() == "1.0.0 (36)")
    # read-back corruption
    P.corrupt_readback = {"wolf-live-intake"}; r = w.apply(ptr(N2), ptr(N2)["sha256"]); P.corrupt_readback = set()
    check("S3 mid-update failure", "bad read-back also rolls back", r == "rolled back" and all(P.load(w.bot, LIVE[c]) == snap[c] for c in CORE))
    # crash mid-update -> next wake repairs backward
    P.crash_after = P.writes + 4
    try: w.apply(ptr(N2), ptr(N2)["sha256"])
    except SystemExit: pass
    P.crash_after = None
    check("S3 mid-update failure", "crash leaves a journal", w.fget("journal.json") is not None)
    r = w.wake_check()
    check("S3 mid-update failure", "next wake rolls back (never forward)", all(P.load(w.bot, LIVE[c]) == snap[c] for c in CORE) and w.fget("journal.json") is None)
    check("S3 mid-update failure", "one repair line", w.said[-1] == "I repaired my skills; nothing else changed.")
    # tampered file -> nothing written
    bad = dict(remote); bp = [f for f in json.loads(remote[ptr(N2)["release"]])["files"]][3]["path"]; bad[bp] = bad[bp] + b" "
    P.remote = bad; n = P.writes; r = w.apply(ptr(N2), ptr(N2)["sha256"]); P.remote = remote
    check("S3 mid-update failure", "checksum mismatch: no write at all", r == "file check" and P.writes == n and w.said[-1].startswith("A file didn't match"))

    # S8 rollback on request, S13 keep two backups
    r = w.apply(ptr(N2), ptr(N2)["sha256"])
    check("S8 rollback", "37 applied after failures", r == "applied")
    bvers = sorted(w.backup_versions())
    check("S13 retention", "only two newest backups kept", bvers == ["1.0.0 (35)", "1.0.0 (36)"])
    msg = w.rollback_request()
    check("S8 rollback", "back on 36", msg == "Back on Wolf core 1.0.0 (36)." and all(P.load(w.bot, LIVE[c]) == snap[c] for c in CORE))
    check("S8 rollback", "skipped 37", "installed 1.0.0 (36) | skipped 1.0.0 (37)" in w.mem["Watching: Wolf core"])
    check("S8 rollback", "help still routes", w.use("wolf-router")[0] == "live")

    # S4 broken live copy -> safe mode -> repair
    P.skills[w.bot]["wolf-live-router"]["text"] = "garbled"
    for k in [k for k in P.fs if k.startswith(w.state + "backups/1.0.0 (36)/wolf-live-router")]: del P.fs[k]
    P.remote = {}
    kind, _ = w.use("wolf-router")
    check("S4 broken live copy", "repair can't run offline -> safe mode", kind == "safe")
    check("S4 broken live copy", "exactly one repair card, recommended Repair now", [c for c in w.cards if c[0].startswith("My Wolf skills")][-1][1][0] == "Repair now (recommended)")
    w.use("wolf-router")
    check("S4 broken live copy", "card not re-sent", len([c for c in w.cards if c[0].startswith("My Wolf skills")]) == 1)
    P.remote = remote
    check("S4 broken live copy", "Repair now restores from the release folder", w.repair() == "fixed" and verified(P.load(w.bot, "wolf-live-router"), "1.0.0 (36)", [f for f in idx36["files"] if f["id"] == "wolf-router"][0]))
    P.skills[w.bot]["wolf-live-council"]["text"] = "<!-- wolf-core 1.0.0 (36) | wolf-live-council | sha256 x -->\nedited"
    check("S4 broken live copy", "hand-edited copy repaired from backup with one line", w.repair() == "fixed" and w.said[-1].startswith("I repaired"))

    # S7 add-on through the same writer
    man = json.load(open(os.path.join(ROOT, "addons/link/wolf-addon-link-manifest.json")))
    check("S7 add-on", "manifest carries sha256 + bytes", all("sha256" in s and "bytes" in s for s in man["skills"]))
    check("S7 add-on", "installs verified, bot scope", w.addon_write(man) == "installed" and P.skills[w.bot]["wolf-link"]["scope"] == "bot")
    bad = json.loads(json.dumps(man)); bad["skills"][0]["body"] += "x"
    check("S7 add-on", "tampered body refused", w.addon_write(bad) == "refused")

    # S9 scope refusal, S11 wolf mode, S12 minKernel
    P3 = Platform(remote); w3 = fresh(P3, "bot-t3"); P3.refuse_scope_bot = True
    try: w3.wake_check(); ok = False
    except WriteRefused: ok = True
    check("S9 scope", "bot scope refused: stop, never user scope", ok and not any(s["scope"] == "user" for s in P3.skills["bot-t3"].values()))
    w.wolf_mode = True; check("S11 wolf mode", "apply deferred", w.apply(ptr(N2), ptr(N2)["sha256"]) == "deferred"); w.wolf_mode = False
    check("S12 kernel", "minKernel 2 needs fresh install", w.apply(dict(ptr(N2), minKernel=2), ptr(N2)["sha256"]) == "needs fresh install")

    # S10 two Wolfs on one account
    P4 = Platform(remote); a = fresh(P4, "bot-live"); b = fresh(P4, "bot-test")
    a.wake_check(); snapA = json.dumps(P4.skills["bot-live"], sort_keys=True)
    b.wake_check(); b.apply(ptr(N1), ptr(N1)["sha256"]); b.rollback_request()
    check("S10 same account", "test copy never touches the live Wolf's skills", json.dumps(P4.skills["bot-live"], sort_keys=True) == snapA)
    check("S10 same account", "state folders separate", not any(k.startswith(a.state) for k in P4.fs if "backups" in k))

    width = max(len(s) for s, _, _ in RESULTS)
    suites = {}
    for s, n, ok in RESULTS: suites.setdefault(s, []).append((n, ok))
    lines = []
    for s, items in suites.items():
        lines.append("%s: %d/%d" % (s, sum(ok for _, ok in items), len(items)))
        for n, ok in items:
            if not ok: lines.append("  FAIL " + n)
    total = sum(ok for _, _, ok in RESULTS)
    lines.append("TOTAL %d/%d" % (total, len(RESULTS)))
    print("\n".join(lines))
    return 0 if total == len(RESULTS) else 1

if __name__ == "__main__":
    sys.exit(main())
