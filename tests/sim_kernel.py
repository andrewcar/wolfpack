#!/usr/bin/env python3
"""Scenario suite: a step-by-step model of wolf-bootstrap (kernel 1) as its skill text describes it.

It runs the real generated release files (and an N+1 release built from a temp copy) through a fake
skill store, file system, and network with fault injection. Each check names the kernel section it
exercises. This is a desk check of the procedure, not a test of the live platform (T0 covers that).
"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from fmdesc import front_matter_description, norm_desc, same_desc
CORE = ["wolf-router", "wolf-wake", "wolf-intake", "wolf-roster", "wolf-getting-started", "wolf-updates", "wolf-council", "wolf-persona"]
LIVE = {c: "wolf-live-" + c[5:] for c in CORE}   # production id root
ADDONS = ["wolf-move", "wolf-newspaper", "wolf-storage", "wolf-podcast", "wolf-link"]
def sha(b): return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()

class WriteRefused(Exception): pass
class FetchFailed(Exception): pass

class GuardError(Exception): pass

class Platform:
    """Template pointers per bot (read-only, managed); ONE shared skill library for every writable skill;
    one shared computer; one network. A bot cannot keep skills of its own."""
    def __init__(self, remote):
        self.pointers, self.library, self.fs, self.remote = {}, {}, {}, remote
        self.bots = set(); self.log = []; self.scopes = []; self.last_written = None
        self.refuse = set(); self.refuse_all = False; self.stale_extra = set(); self.stale_missing = set(); self.fallbacks = []; self.calls = []; self.corrupt_readback = set(); self.crash_after = None; self.writes = 0
    @property
    def skills(self): return self
    def __getitem__(self, bot):
        d = dict(self.library); d.update(self.pointers.get(bot, {})); return d
    def install_template(self, bot, root):
        self.bots.add(bot); s = self.pointers.setdefault(bot, {})
        for d in os.listdir(os.path.join(root, "template/skills")):
            s[d] = {"scope": "template", "readonly": True, "text": open(os.path.join(root, "template/skills", d, "SKILL.md")).read()}
    def _put(self, op, bot, name, text, desc, scope):
        self.scopes.append(scope)
        if scope == "bot": raise WriteRefused("this bot cannot keep skills of its own")
        if name in self.pointers.get(bot, {}): raise WriteRefused("read-only")   # managed ids can't be shadowed
        if op == "update" and name not in self.library:
            raise WriteRefused('Not saved: no skill with id "%s" exists, or the new fields were invalid. Cursor-managed skills cannot be edited.' % name)
        if op == "create" and name in self.library: raise WriteRefused('Not created: "%s" already exists.' % name)
        if self.refuse_all or name in self.refuse: raise WriteRefused("refused")
        if self.crash_after is not None and self.writes >= self.crash_after: raise SystemExit("crash")
        self.writes += 1
        if desc is None and name in self.library: desc = disk_desc(self.library[name])   # a body-only update keeps the description
        self.library[name] = {"scope": "library", "readonly": False, "text": text, "by": bot, "desc": desc}
        self.log.append((op, bot, name)); self.last_written = name
    def _call(self, op, name):
        self.calls.append((op, name))
    def update_skill(self, bot, name, text, scope=None, desc=None): self._call("update", name); self._put("update", bot, name, text, desc, scope)
    def create_skill(self, bot, name, text, scope=None, desc=None): self._call("create", name); self._put("create", bot, name, text, desc, scope)
    def delete_skill(self, name): self.library.pop(name, None)
    def load(self, bot, name):
        sk = self.pointers.get(bot, {}).get(name) or self.library.get(name)
        if not sk: return None
        t = sk["text"]
        if name in self.corrupt_readback and self.last_written == name:
            self.last_written = None; self.corrupt_readback.discard(name); t = t[:-5] + "XXXXX"  # one bad read-back right after a write
        return t
    def fetch(self, url):
        if url not in self.remote: raise FetchFailed(url)
        return self.remote[url]

def platform_file(name, desc, body, style="folded", nl="\n"):
    """What the library keeps on disk: front matter (the platform folds long descriptions: `description: >-`) and the body."""
    desc = "" if desc is None else desc
    if style == "folded":
        lines = textwrap.wrap(desc, 76, break_long_words=False, break_on_hyphens=False) or [""]
        fm = "description: >-" + "".join("\n  " + l for l in lines) if desc else "description: ''"
    elif style == "double": fm = "description: " + json.dumps(desc, ensure_ascii=False)
    elif style == "single": fm = "description: '" + desc.replace("'", "''") + "'"
    elif style == "literal": fm = "description: |-" + "".join("\n  " + l for l in (desc.split("\n") or [""]))
    else: fm = "description: " + desc
    out = "---\nname: %s\n%s\n---\n%s" % (name, fm, body)
    return out.replace("\n", nl)
def disk_file(sk, name="skill"):
    """The SKILL.md as it sits in the library. A skill put there by hand with its own front matter is kept as is."""
    t = sk["text"]
    if t.startswith("---\n") or t.startswith("---\r\n"): return t
    return platform_file(name, sk.get("desc"), t, sk.get("style", "folded"), sk.get("nl", "\n"))
def disk_desc(sk):
    """The description as the kernel reads it from the saved file (Read a description)."""
    return front_matter_description(disk_file(sk))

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
    def __init__(self, P, bot, pin, cfg):
        self.P, self.bot, self.pin = P, bot, pin
        self.root, self.base = cfg["root"], cfg["base"]
        self.LIVE = {c: self.root + "live-" + c[5:] for c in CORE}
        self.addon_ids = {a: self.root + a[5:] for a in ADDONS}
        self.mem = {}; self.cards = []; self.said = []; self.wolf_mode = False; self.edited_saved = []
        self.state = "/workspace/wolf-core/%s/" % bot
    # files
    def backup_versions(self):
        return {k[len(self.state):].split("/")[1] for k in self.P.fs if k.startswith(self.state + "backups/") and not k.startswith(self.state + "backups/edited/")}
    def fput(self, rel, data): self.P.fs[self.state + rel] = data
    def fget(self, rel): return self.P.fs.get(self.state + rel)
    def fdel_prefix(self, rel):
        for k in [k for k in self.P.fs if k.startswith(self.state + rel)]: del self.P.fs[k]
    # shared steps
    def fetch_index(self, path, want_sha, want_bytes=None):
        b = self.P.fetch(self.base + path)
        if sha(b) != want_sha or (want_bytes is not None and len(b) != want_bytes): raise ValueError("index mismatch")
        idx = json.loads(b); self.guard_index(idx); return idx
    def guard_index(self, idx):
        ok = idx.get("idRoot") == self.root and all(f.get("live") == self.LIVE.get(f.get("id")) and str(f.get("description", "")).startswith("Wolf only:") for f in idx["files"]) and len(idx["files"]) == 8
        if not ok: raise GuardError("This release isn't for this install. Nothing changed.")
    # claim and id guards (kernel: Hard limits)
    def claim_key(self): return "/workspace/wolf-core/%sclaim.json" % self.root
    def claim_peek(self):
        c = self.P.fs.get(self.claim_key())
        if c is None: return "none"
        if c["bot"] == self.bot: return "mine"
        return "attached" if c["bot"] in self.P.bots else "gone"
    def claim(self):
        st = self.claim_peek()
        if st == "attached":
            self.said.append("Another Wolf on this account looks after the shared Wolf skills, so I changed nothing."); return "attached"
        self.P.fs[self.claim_key()] = {"bot": self.bot}; return "mine"   # none, mine, or take over from a bot that is gone
    def owned(self): return self.fget("owned.json") or {}
    def record_owned(self, name, back):
        o = self.owned(); o[name] = {"sha256": sha(back), "description": norm_desc(disk_desc(self.P.library[name]))}; self.fput("owned.json", o)
    def listed(self, name):
        # the library folder on this computer is a hint: it can be out of date (stale_extra: shows an id the platform no longer has;
        # stale_missing: lacks an id the platform has)
        if name in self.P.stale_extra: return True
        if name in self.P.stale_missing: return False
        return name in self.P.library
    def guard_now(self, name):
        """Guards re-run before a fallback update, on the skill as it is now (the platform's copy)."""
        if name not in set(self.LIVE.values()) | set(self.addon_ids.values()): raise GuardError("id off the allow-list: " + name)
        if self.claim_peek() != "mine": raise GuardError("claim")
        cur = self.P.library.get(name)
        if cur is None: return
        t = cur["text"]
        if t.startswith("<!-- wolf-core") or t.startswith("<!-- wolf-addon"): return
        if name in self.addon_ids.values() and t.startswith("---") and norm_desc(front_matter_description(t)).startswith("Wolf only:"): return
        rec = self.owned().get(name)
        if rec and same_desc(disk_desc(cur), rec["description"]): return
        self.said.append("A skill with that name already exists and isn't Wolf's, so I changed nothing."); raise GuardError("not wolf's: " + name)
    def save(self, name, text, desc=None):
        # the kernel's Write step: update when the folder shows the id, create when it doesn't; the folder is only a hint
        if self.listed(name):
            try: self.P.update_skill(self.bot, name, text, desc=desc); return
            except WriteRefused as e:
                if "no skill with id" not in str(e): raise
                self.P.fallbacks.append((name, "update->create"))
                self.P.create_skill(self.bot, name, text, desc=desc); return   # once; a failure here is a failed write
        try: self.P.create_skill(self.bot, name, text, desc=desc); return
        except WriteRefused as e:
            if "already exists" not in str(e): raise
            self.guard_now(name)
            self.P.fallbacks.append((name, "create->update"))
            self.P.update_skill(self.bot, name, text, desc=desc)
    def known_good(self, text):
        if text.startswith("<!-- wolf-addon"): return True
        for k, v in self.mem.items():
            if k.startswith("index:"):
                ver = k[len("index:"):]
                if any(verified(text, ver, f) for f in v[0]["files"]): return True
        return False
    def snapshot_if_edited(self, name):
        cur = self.P.library.get(name)
        if cur is None or name in self.addon_ids.values() or self.known_good(cur["text"]): return
        n = len({k.split("/")[2] for k in self.P.fs if k.startswith(self.state + "backups/edited/")}) + 1
        self.fput("backups/edited/%d/%s" % (n, name), cur["text"]); self.edited_saved.append((name, "backups/edited/%d/" % n))
    def may_overwrite(self, name):
        cur = self.P.library.get(name) if self.listed(name) else None
        if cur is None and self.listed(name): return "stamp"   # folder shows an id the platform lost: nothing there to protect; the write falls back to create
        if cur is None: return "new"
        t = cur["text"]
        if t.startswith("<!-- wolf-core") or t.startswith("<!-- wolf-addon"): return "stamp"
        if name in self.addon_ids.values() and t.startswith("---") and norm_desc(front_matter_description(t)).startswith("Wolf only:"): return "legacy"
        rec = self.owned().get(name)
        if rec and self.claim_peek() == "mine" and same_desc(disk_desc(cur), rec["description"]): return "edited"   # his own copy, edited, stamp lost
        return False
    def preflight(self, ids):
        allowed = set(self.LIVE.values()) | set(self.addon_ids.values())
        for n in ids:
            if n not in allowed: raise GuardError("id off the allow-list: " + n)
        for n in ids:
            if not self.may_overwrite(n):
                self.said.append("A skill with that name already exists and isn't Wolf's, so I changed nothing."); raise GuardError("not wolf's: " + n)
    def fetch_files(self, idx):
        out = {}
        for f in idx["files"]:
            b = self.P.fetch(self.base + f["path"])
            if len(b) != f["bytes"] or sha(b) != f["sha256"]: raise ValueError("file check " + f["id"])
            self.fput("tmp/%s/%s" % (idx["version"], f["live"]), b); out[f["id"]] = b.decode()
        return out
    def compose(self, idx, f, body):
        cur = self.P.load(self.bot, f["live"]); ov = overlay_of(cur)
        return stamp(idx["version"], f["live"], f["sha256"]) + "\n" + body + ("\n" + ov if ov else "")
    def write_verify(self, name, text, check, desc=None):
        self.preflight([name]); self.snapshot_if_edited(name)
        self.save(name, text, desc)
        back = self.P.load(self.bot, name); self.fput("readback/" + name, back)
        if not check(back): raise WriteRefused("readback not verified " + name)
        self.record_owned(name, back)
    def smoke(self, idx):
        for f in idx["files"]:
            if not verified(self.P.load(self.bot, f["live"]), idx["version"], f): return False
        r = self.P.load(self.bot, self.LIVE["wolf-router"])
        if "## House rules" not in r or "## Which skill" not in r: return False
        return all(self.P.load(self.bot, self.LIVE[c]) for c in CORE)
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
        if self.claim() == "attached": return "attached"
        pin = self.pin
        try: idx = self.fetch_index(pin["release"], pin["sha256"], pin["bytes"])
        except GuardError: self.said.append("This release isn't for this install. Nothing changed."); return "not for this install"
        bodies = self.fetch_files(idx); byid = {f["id"]: f for f in idx["files"]}
        try: self.preflight(list(self.LIVE.values()))
        except GuardError: return "refused"
        self.fput("journal.json", {"op": "materialize", "target": idx["version"], "from": "none", "order": idx["writeOrder"], "done": []})
        for c in idx["writeOrder"]:
            f = byid[c]
            if not verified(self.P.load(self.bot, f["live"]), idx["version"], f):   # skip what is already verified
                self.write_verify(f["live"], self.compose(idx, f, bodies[c]), lambda t, f=f: verified(t, idx["version"], f), f["description"])
            self.fget("journal.json")["done"].append(c)
        if not self.smoke(idx): raise WriteRefused("smoke")
        self.mem["index:" + idx["version"]] = (idx, pin["sha256"])
        self.commit(idx, pin["sha256"], "none"); return "materialized"
    def apply(self, pointer, card_sha):
        if self.wolf_mode: self.mem["deferred"] = "wolf-bootstrap apply " + pointer["version"]; return "deferred"
        if self.fget("journal.json"): return "busy"
        if pointer["minKernel"] > 1: return "needs fresh install"
        if pointer["sha256"] != card_sha: self.said.append("The update changed after I showed it to you. Nothing changed."); return "changed"
        if self.claim() == "attached": return "attached"
        try: idx = self.fetch_index(pointer["release"], pointer["sha256"], pointer["bytes"])
        except GuardError: self.said.append("This release isn't for this install. Nothing changed."); return "not for this install"
        try: self.preflight(list(self.LIVE.values()))
        except GuardError: return "refused"
        old = self.live_version(); oldidx, oldsha = self.mem["index:" + old]
        try: bodies = self.fetch_files(idx)
        except ValueError:
            self.fdel_prefix("tmp/"); self.mem["failed"] = "%s file check" % idx["version"]
            self.said.append("A file didn't match its checksum, so nothing changed."); return "file check"
        # snapshot (only verified copies; otherwise Repair first)
        if any(not verified(self.P.load(self.bot, f["live"]), old, f) for f in oldidx["files"]): self.repair()
        sums = {}
        for c in CORE:
            t = self.P.load(self.bot, self.LIVE[c]); self.fput("backups/%s/%s" % (old, self.LIVE[c]), t); sums[self.LIVE[c]] = sha(t)
        self.fput("backups/%s/sums.txt" % old, {"files": sums, "index sha": oldsha})
        vers = sorted(self.backup_versions(), key=lambda v: int(re.search(r"\((\d+)\)", v).group(1)))
        for v in vers[:-2]: self.fdel_prefix("backups/%s/" % v)
        self.fput("journal.json", {"op": "apply", "target": idx["version"], "from": old, "order": idx["writeOrder"], "done": [], "writing": None})
        byid = {f["id"]: f for f in idx["files"]}
        try:
            for c in idx["writeOrder"]:
                f = byid[c]; self.fget("journal.json")["writing"] = c
                self.write_verify(f["live"], self.compose(idx, f, bodies[c]), lambda t, f=f: verified(t, idx["version"], f), f["description"])
                self.fget("journal.json")["done"].append(c); self.fget("journal.json")["writing"] = None; self.mem["update state"] = "apply %s step %d/8" % (idx["version"], len(self.fget("journal.json")["done"]))
            if not self.smoke(idx): raise WriteRefused("smoke")
        except WriteRefused as e:
            self.rollback_auto(); self.mem["failed"] = "%s %s" % (idx["version"], e)
            self.cards.append(("The update didn't finish, so I put %s back. Try again?" % old, ["Try again (recommended)", "Skip"])); return "rolled back"
        self.mem["index:" + idx["version"]] = (idx, pointer["sha256"])
        self.commit(idx, pointer["sha256"], old); self.said.append("Applied Wolf core %s." % idx["version"]); return "applied"
    def restore(self, ver, lid, own_write=False):
        t = self.fget("backups/%s/%s" % (ver, lid)); sums = self.fget("backups/%s/sums.txt" % ver)
        if t is None or sha(t) != sums["files"][lid]:
            idx, _ = self.mem["index:" + ver]; f = [x for x in idx["files"] if x["live"] == lid][0]
            b = self.P.fetch(self.base + f["path"]).decode()
            if sha(b) != f["sha256"]: raise ValueError("bad release")
            t = stamp(ver, lid, f["sha256"]) + "\n" + b
        cur = self.P.load(self.bot, lid)
        if cur is not None and sha(cur) == sha(t): return  # already matches the backup: that write never landed
        self.preflight([lid])
        if not own_write: self.snapshot_if_edited(lid)   # a copy Wolf wrote in this run (named in the journal) is his own, not an owner edit
        idx0, _ = self.mem["index:" + ver]; desc = [x for x in idx0["files"] if x["live"] == lid][0]["description"]
        self.save(lid, t, desc)
        back = self.P.load(self.bot, lid)
        if back != t: raise WriteRefused("restore readback")
        self.record_owned(lid, back)
    def rollback_auto(self):
        j = self.fget("journal.json")
        touched = ([j["writing"]] if j.get("writing") else []) + list(reversed(j["done"]))
        for c in touched: self.restore(j["from"], self.LIVE[c], own_write=True)
        self.fdel_prefix("journal.json"); self.fdel_prefix("tmp/"); self.mem["update state"] = "idle"
    def rollback_request(self):
        if self.claim() == "attached": return self.said[-1]
        prev = self.prev_version()
        if prev == "none": return "There's no earlier version on this Wolf to go back to."
        cur = self.live_version()
        order = ["wolf-router"] + [x for x in reversed(self.mem["index:" + cur][0]["writeOrder"]) if x != "wolf-router"]
        for c in order: self.restore(prev, self.LIVE[c])
        idx, isha = self.mem["index:" + prev]
        older = [v for v in sorted(self.backup_versions()) if v != prev and v != cur]
        self.mem["live core"] = "%s | index sha %s | prev %s | kernel 1 | new: %s" % (prev, isha[:12], older[-1] if older else "none", idx["changelog"][:140])
        self.mem["Watching: Wolf core"] = re.sub(r"installed [^|]+\| skipped .*", "installed %s | skipped %s" % (prev, cur), self.mem["Watching: Wolf core"])
        return "Back on Wolf core %s." % prev
    def repair(self):
        if self.claim() == "attached": return "attached"
        fixed = False; es = len(self.edited_saved); refused = False
        j = self.fget("journal.json")
        if j:
            if j["op"] == "materialize": self.fdel_prefix("journal.json"); return self.materialize()
            self.rollback_auto(); fixed = True
        ver = self.live_version()
        if ver is None: return self.materialize()
        idx, _ = self.mem["index:" + ver]
        for f in idx["files"]:
            if not verified(self.P.load(self.bot, f["live"]), ver, f):
                try: self.restore(ver, f["live"]); fixed = True
                except GuardError: refused = True
        if refused: return "refused"
        if len(self.edited_saved) > es: self.said.append("I restored %s. Your edited copy is saved in %s." % (self.edited_saved[-1][0], self.edited_saved[-1][1]))
        elif fixed: self.said.append("I repaired my skills; nothing else changed.")
        return "fixed" if fixed else "ok"
    def wake_check(self):
        if self.claim_peek() == "attached": return "attached"
        if self.fget("journal.json") or self.live_version() is None: return self.repair()
        idx, _ = self.mem["index:" + self.live_version()]
        if any(not (self.P.load(self.bot, f["live"]) or "").startswith("<!-- wolf-core %s |" % self.live_version()) for f in idx["files"]): return self.repair()
        return "ok"
    def addon_write(self, man):
        for s in man["skills"]:
            b = s["body"].encode()
            if "sha256" not in s or len(b) != s.get("bytes") or sha(b) != s["sha256"]:
                self.said.append("The %s add-on didn't match its checksum, so nothing changed." % man["template"].split(": ")[1]); return "refused"
        if self.claim() == "attached": return "attached"
        ids = [self.addon_ids[s["name"]] for s in man["skills"]]
        try: self.preflight(ids)
        except GuardError: return "refused"
        for s, aid in zip(man["skills"], ids):
            cur = self.P.library.get(aid)
            if cur: self.fput("backups/addon-%s-%s/%s" % (man["template"].split(": ")[1], "old", aid), cur["text"])
            t = "<!-- wolf-addon %s %s | %s | sha256 %s -->\n%s" % (man["template"].split(": ")[1], man["version"], aid, s["sha256"][:16], s["body"])
            self.write_verify(aid, t, lambda x, s=s: sha(body_region(x)) == s["sha256"], s.get("description", "Wolf only: add-on skill."))
        return "installed"
    # pointer behavior and replies
    def use(self, entry):
        lid = self.LIVE[entry]; t = self.P.load(self.bot, lid)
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
TEST_BASE = "https://raw.githubusercontent.com/andrewcar/wolfpack-inplace-test/main/"
def build_variant(src_root, id_root, base):
    """A test build: same sources, another id root and base link (what the throwaway repo carries)."""
    tmp = tempfile.mkdtemp(prefix="wolf-test-variant-")
    dst = os.path.join(tmp, "repo"); shutil.copytree(src_root, dst, ignore=shutil.ignore_patterns(".git"))
    meta = json.load(open(os.path.join(dst, "core/meta.json"))); meta["idRoot"] = id_root; meta["baseLink"] = base
    json.dump(meta, open(os.path.join(dst, "core/meta.json"), "w"), indent=2)
    shutil.rmtree(os.path.join(dst, "core/releases")); os.remove(os.path.join(dst, "wolf-core-release.json")); shutil.rmtree(os.path.join(dst, "template"))
    subprocess.run([sys.executable, os.path.join(dst, "tools/build_release.py")], check=True, capture_output=True)
    return dst
def base_of(root): return json.load(open(os.path.join(root, "core/meta.json")))["baseLink"]
def remote_of(*roots):
    r = {}
    for root in roots:
        base = base_of(root)
        for dp, _, fns in os.walk(os.path.join(root, "core/releases")):
            for fn in fns:
                full = os.path.join(dp, fn); r[base + os.path.relpath(full, root)] = open(full, "rb").read()
        r["wolf-core-release.json@" + root] = open(os.path.join(root, "wolf-core-release.json"), "rb").read()
    return r
def cfg_of(root):
    t = open(os.path.join(root, "template/skills/wolf-bootstrap/SKILL.md")).read()
    m = re.search(r"install pin: Wolf core (.+?) \| release (\S+) \| bytes (\d+) \| sha256 ([0-9a-f]{64})", t)
    pin = {"version": m.group(1), "release": m.group(2), "bytes": int(m.group(3)), "sha256": m.group(4)}
    cfg = {"root": re.search(r"- id root: (\S+)", t).group(1), "base": re.search(r"- base link: (\S+)", t).group(1)}
    return pin, cfg, t
def fresh(P, bot="bot-test", root=ROOT):
    P.install_template(bot, root); pin, cfg, _ = cfg_of(root); w = Wolf(P, bot, pin, cfg)
    w.mem["Watching: Wolf core"] = open(os.path.join(root, "template/memory.txt")).read().strip()[len("Watching: Wolf core"):]
    return w

BASE_N = int(re.search(r"\((\d+)\)", json.load(open(os.path.join(ROOT, "core/meta.json")))["version"]).group(1))
def V(k=0): return "1.0.0 (%d)" % (BASE_N + k)
def D(k=0): return "1.0.0-%d" % (BASE_N + k)
RESULTS = []
def check(suite, name, cond):
    RESULTS.append((suite, name, bool(cond)))

def main():
    N1 = build_next(ROOT, V(1), "Test marker: N+1 release.")
    N2 = build_next(N1, V(2), "Test marker: N+2 release.")
    T35 = build_variant(ROOT, "wolf-test-", TEST_BASE); T36 = build_next(T35, V(1), "Test marker: test N+1.")
    PB = base_of(ROOT)
    remote = remote_of(ROOT, N1, N2, T35, T36)
    ptr = lambda root: json.loads(remote["wolf-core-release.json@" + root])
    # S1 first wake
    P = Platform(remote); w = fresh(P)
    check("S1 first wake", "no live core before wake", w.P.load(w.bot, "wolf-live-router") is None)
    check("S1 first wake", "router pointer is read-only template", P.skills[w.bot]["wolf-router"]["readonly"])
    r = w.wake_check()
    check("S1 first wake", "materialized", r == "materialized")
    idx35, _ = w.mem["index:" + V(0) + ""]
    check("S1 first wake", "8 live copies verified at 35", all(verified(P.load(w.bot, f["live"]), V(0), f) for f in idx35["files"]))
    check("S1 first wake", "all written to the shared library, bot scope never requested", all(P.skills[w.bot][LIVE[c]]["scope"] == "library" for c in CORE) and set(P.scopes) == {None})
    check("S1 first wake", "every live description starts with Wolf only:", all(f["description"].startswith("Wolf only:") for f in idx35["files"]))
    check("S1 first wake", "claim file names this bot", P.fs["/workspace/wolf-core/wolf-claim.json"] == {"bot": w.bot})
    check("S1 first wake", "router written last", [x[2] for x in P.log][-1] == "wolf-live-router")
    check("S1 first wake", "silent: no card, no line", not w.cards and not w.said)
    check("S1 first wake", "memory live core 35 prev none", w.mem["live core"].startswith("" + V(0) + " | index sha") and "prev none" in w.mem["live core"])
    check("S1 first wake", "journal cleared, state idle", w.fget("journal.json") is None and w.mem["update state"] == "idle")
    check("S1 first wake", "pointers untouched", all(P.skills[w.bot][c]["scope"] == "template" for c in CORE))
    check("S1 first wake", "first-run entry is a read-only template pointer, never written, no live copy of its own", P.skills[w.bot]["wolf-first-run"]["readonly"] and "wolf-live-first-run" not in P.library and "wolf-first-run" not in P.library)
    check("S1 first wake", "second wake is a no-op", w.wake_check() == "ok" and not w.said)
    # pin tamper on first wake
    P2 = Platform(dict(remote)); w2 = fresh(P2, "bot-t2"); w2.pin = dict(w2.pin, sha256="0" * 64)
    try: w2.wake_check(); ok = False
    except ValueError: ok = True
    check("S1 first wake", "pin mismatch: nothing written", ok and P2.load("bot-t2", "wolf-live-router") is None)
    check("S1 first wake", "then pointer falls to safe mode with one repair card", w2.use("wolf-router")[0] == "safe" and len(w2.cards) == 1)

    # S5 help routing (on the live copy)
    kind, text = w.use("wolf-router")
    check("S5 help", "router pointer resolves to live copy", kind == "live" and text.startswith("<!-- wolf-core " + V(0) + " | wolf-live-router"))
    check("S5 help", "live router has the Help section; pointer keeps the help trigger", "## Help" in text and '\\"help\\"' in open(os.path.join(ROOT, "template/skills/wolf-router/SKILL.md")).read())
    check("S5 help", "help card's four options present", all(o in text for o in ["Put out a fire", "Sort out bots stepping on each other", "Install an add-on", "See how things are going"]))

    # S6 version answer
    va = w.version_answer()
    check("S6 version", "two lines: version + new", va[0] == "Wolf core " + V(0) + "." and va[1] == "New: " + json.load(open(os.path.join(ROOT, "core/meta.json")))["changelog"])

    # S2 update N -> N+1, with an owner's overlay note kept
    t = P.load(w.bot, "wolf-live-roster"); P.skills[w.bot]["wolf-live-roster"]["text"] = t + "\n## Pack overlay\nOwner note: keep the twins together.\n"
    p36 = ptr(N1); before = dict(P.skills[w.bot])
    check("S2 update", "card would show index sha (12 hex)", len(p36["sha256"][:12]) == 12)
    r = w.apply(p36, p36["sha256"])
    idx36, _ = w.mem["index:" + V(1) + ""]
    check("S2 update", "applied", r == "applied" and w.said[-1] == "Applied Wolf core " + V(1) + ".")
    check("S2 update", "8 live verified at 36", all(verified(P.load(w.bot, f["live"]), V(1), f) for f in idx36["files"]))
    check("S2 update", "overlay note kept byte for byte", P.load(w.bot, "wolf-live-roster").endswith("## Pack overlay\nOwner note: keep the twins together.\n"))
    check("S2 update", "new marker live in persona", "Test marker: N+1 release." in P.load(w.bot, "wolf-live-persona"))
    check("S2 update", "backup of 35 with sums", w.fget("backups/" + V(0) + "/sums.txt") is not None)
    check("S2 update", "Watching installed 36 skipped none", "installed " + V(1) + " | skipped none" in w.mem["Watching: Wolf core"])
    check("S2 update", "prev 35", "prev " + V(0) + "" in w.mem["live core"])
    check("S2 update", "pointers and bootstrap untouched", all(P.skills[w.bot][c] is before[c] for c in CORE + ["wolf-bootstrap"]))
    check("S2 update", "help still routes", w.use("wolf-router")[0] == "live" and "Put out a fire" in P.load(w.bot, "wolf-live-router"))
    check("S2 update", "version answer shows 36 + new", w.version_answer() == ["Wolf core " + V(1) + ".", "New: Test release: calmer one-line status replies."])
    check("S2 update", "card sha changed after showing: refused", w.apply(ptr(N2), "f" * 64) == "changed")

    # S3 failed write mid-update (6th write refused) -> auto rollback to 36
    snap = {c: P.load(w.bot, LIVE[c]) for c in CORE}
    P.refuse = {"wolf-live-wake"}; r = w.apply(ptr(N2), ptr(N2)["sha256"]); P.refuse = set()
    check("S3 mid-update failure", "rolled back", r == "rolled back")
    check("S3 mid-update failure", "every live skill back to 36 byte for byte", all(P.load(w.bot, LIVE[c]) == snap[c] for c in CORE))
    check("S3 mid-update failure", "one Try again card, recommended", w.cards[-1][0].startswith("The update didn't finish, so I put " + V(1) + " back") and w.cards[-1][1][0].endswith("(recommended)"))
    check("S3 mid-update failure", "failed recorded, journal gone, idle", w.mem["failed"].startswith(V(2)) and w.fget("journal.json") is None and w.mem["update state"] == "idle")
    check("S3 mid-update failure", "memory still says 36", w.live_version() == V(1))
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
    bad = dict(remote); bp = PB + [f for f in json.loads(remote[PB + ptr(N2)["release"]])["files"]][3]["path"]; bad[bp] = bad[bp] + b" "
    P.remote = bad; n = P.writes; r = w.apply(ptr(N2), ptr(N2)["sha256"]); P.remote = remote
    check("S3 mid-update failure", "checksum mismatch: no write at all", r == "file check" and P.writes == n and w.said[-1].startswith("A file didn't match"))

    # S8 rollback on request, S13 keep two backups
    r = w.apply(ptr(N2), ptr(N2)["sha256"])
    check("S8 rollback", "37 applied after failures", r == "applied")
    bvers = sorted(w.backup_versions())
    check("S13 retention", "only two newest backups kept", bvers == [V(0), V(1)])
    msg = w.rollback_request()
    check("S8 rollback", "back on 36", msg == "Back on Wolf core " + V(1) + "." and all(P.load(w.bot, LIVE[c]) == snap[c] for c in CORE))
    check("S8 rollback", "skipped 37", "installed " + V(1) + " | skipped " + V(2) + "" in w.mem["Watching: Wolf core"])
    check("S8 rollback", "help still routes", w.use("wolf-router")[0] == "live")

    # S4 broken live copy -> safe mode -> repair
    P.skills[w.bot]["wolf-live-router"]["text"] = "garbled"
    for k in [k for k in P.fs if k.startswith(w.state + "backups/" + V(1) + "/wolf-live-router")]: del P.fs[k]
    P.remote = {}
    kind, _ = w.use("wolf-router")
    check("S4 broken live copy", "repair can't run offline -> safe mode", kind == "safe")
    check("S4 broken live copy", "exactly one repair card, recommended Repair now", [c for c in w.cards if c[0].startswith("My Wolf skills")][-1][1][0] == "Repair now (recommended)")
    w.use("wolf-router")
    check("S4 broken live copy", "card not re-sent", len([c for c in w.cards if c[0].startswith("My Wolf skills")]) == 1)
    P.remote = remote
    check("S4 broken live copy", "Repair now restores from the release folder", w.repair() == "fixed" and verified(P.load(w.bot, "wolf-live-router"), V(1), [f for f in idx36["files"] if f["id"] == "wolf-router"][0]))
    P.skills[w.bot]["wolf-live-council"]["text"] = "<!-- wolf-core " + V(1) + " | wolf-live-council | sha256 x -->\nedited"
    check("S4 broken live copy", "hand-edited copy (stamp kept) repaired, edited text saved first, one line", w.repair() == "fixed" and w.said[-1].startswith("I restored wolf-live-council. Your edited copy is saved in backups/edited/"))

    # S7 add-on through the same writer
    man = json.load(open(os.path.join(ROOT, "addons/link/wolf-addon-link-manifest.json")))
    check("S7 add-on", "manifest carries sha256 + bytes", all("sha256" in s and "bytes" in s for s in man["skills"]))
    check("S7 add-on", "installs verified into the shared library", w.addon_write(man) == "installed" and P.skills[w.bot]["wolf-link"]["scope"] == "library")
    bad = json.loads(json.dumps(man)); bad["skills"][0]["body"] += "x"
    check("S7 add-on", "tampered body refused", w.addon_write(bad) == "refused")

    # S9 library write refused, S11 wolf mode, S12 minKernel
    P3 = Platform(remote); w3 = fresh(P3, "bot-t3"); P3.refuse_all = True
    try: w3.wake_check(); ok = False
    except WriteRefused: ok = True
    check("S9 refusal", "refused write: stop, nothing saved anywhere", ok and not P3.library and set(P3.scopes) <= {None})
    BS = Platform({}); BS.install_template("b0", ROOT)
    try: BS.update_skill("b0", "t0-probe", "x", "bot"); refused_bot = False
    except WriteRefused as e: refused_bot = "cannot keep skills of its own" in str(e)
    try: BS.update_skill("b0", "wolf-router", "x"); shadow = False
    except WriteRefused: shadow = True
    check("S9 refusal", "platform model: bot scope refused, managed ids can't be shadowed (T0 findings); kernel never asks", refused_bot and shadow and "bot" not in P.scopes)
    w.wolf_mode = True; check("S11 wolf mode", "apply deferred", w.apply(ptr(N2), ptr(N2)["sha256"]) == "deferred"); w.wolf_mode = False
    check("S12 kernel", "minKernel 2 needs fresh install", w.apply(dict(ptr(N2), minKernel=2), ptr(N2)["sha256"]) == "needs fresh install")

    # S10 prefix isolation: a live Wolf and a test Wolf on one account, one shared library
    LEG = "---\nname: wolf-link\ndescription: >-\n  Wolf only: older add-on copy\n---\nold body"
    P4 = Platform(remote); P4.library["wolf-link"] = {"scope": "library", "readonly": False, "text": LEG, "by": "old"}
    a = fresh(P4, "bot-live"); b = fresh(P4, "bot-test", T35)
    a.wake_check(); snapA = {k: v["text"] for k, v in P4.library.items()}
    check("S10 prefix isolation", "live Wolf has 8 wolf-live-* copies", len([k for k in P4.library if k.startswith("wolf-live-")]) == 8)
    b.wake_check()
    test_ids = {k for k in P4.library if k.startswith("wolf-test-live-")}
    check("S10 prefix isolation", "test Wolf wrote 8 wolf-test-live-* copies", len(test_ids) == 8 and b.mem["live core"].startswith(V(0)))
    check("S10 prefix isolation", "live copies unchanged byte for byte after the test Wolf's first wake", all(P4.library[k]["text"] == v for k, v in snapA.items()))
    tp = P4.pointers["bot-test"]; lp = P4.pointers["bot-live"]
    check("S10 prefix isolation", "test pointers forward only to wolf-test-live-*", all("`wolf-test-live-" in tp[c]["text"] and "`wolf-live-" not in tp[c]["text"] for c in CORE))
    check("S10 prefix isolation", "live pointers forward only to wolf-live-*", all("`wolf-live-" in lp[c]["text"] and "wolf-test-" not in lp[c]["text"] for c in CORE))
    gen = ""
    for dp, _, fns in os.walk(T35):
        if "/template" in dp or "/core/releases" in dp:
            for fn in fns: gen += open(os.path.join(dp, fn), errors="ignore").read()
    check("S10 prefix isolation", "test build carries no live-prefix id anywhere (pointers, kernel, release)", "wolf-live-" not in gen)
    pin_t, cfg_t, kt = cfg_of(T35)
    check("S10 prefix isolation", "prefix and base link live in one config block in the kernel", cfg_t == {"root": "wolf-test-", "base": TEST_BASE} and "wolf-test-" not in kt.split("## What it manages")[1])
    pt36 = json.loads(remote["wolf-core-release.json@" + T36])
    check("S10 prefix isolation", "test Wolf updates in place under its prefix", b.apply(pt36, pt36["sha256"]) == "applied" and "Test marker: test N+1." in P4.load("bot-test", "wolf-test-live-persona"))
    check("S10 prefix isolation", "test Wolf rolls back under its prefix", b.rollback_request() == "Back on Wolf core " + V(0) + ".")
    P4.library["wolf-test-live-council"]["text"] = "<!-- wolf-core " + V(0) + " | wolf-test-live-council | sha256 x -->\nedited"
    check("S10 prefix isolation", "test Wolf repairs under its prefix", b.repair() == "fixed")
    man = json.load(open(os.path.join(ROOT, "addons/link/wolf-addon-link-manifest.json")))
    check("S10 prefix isolation", "test add-on write lands at wolf-test-link", b.addon_write(man) == "installed" and "wolf-test-link" in P4.library)
    check("S10 prefix isolation", "live Wolf's copies and its add-on are untouched by every test-Wolf operation", all(P4.library[k]["text"] == v for k, v in snapA.items()) and P4.library["wolf-link"]["text"] == LEG)
    check("S10 prefix isolation", "every library write by the test Wolf is under wolf-test-", all(x[2].startswith("wolf-test-") for x in P4.log if x[1] == "bot-test"))
    check("S10 prefix isolation", "two claim files, two owners", P4.fs["/workspace/wolf-core/wolf-claim.json"]["bot"] == "bot-live" and P4.fs["/workspace/wolf-core/wolf-test-claim.json"]["bot"] == "bot-test")
    check("S10 prefix isolation", "live Wolf's next wake finds everything verified", a.wake_check() == "ok")

    # S14 collision guards
    P5 = Platform({**{k: v for k, v in remote.items() if k.startswith(PB) and "" + D(0) + "" in k}, **{PB + k[len(TEST_BASE):]: v for k, v in remote.items() if k.startswith(TEST_BASE) and "" + D(1) + "" in k}})
    live5 = fresh(P5, "bot-live5"); live5.wake_check(); w5 = P5.writes
    check("S14 collision guards", "live Wolf refuses a test-root release served from its own link", live5.apply(pt36, pt36["sha256"]) == "not for this install" and P5.writes == w5 and live5.said[-1].startswith("This release isn't for this install"))
    P6 = Platform({TEST_BASE + k[len(PB):]: v for k, v in remote.items() if k.startswith(PB) and "" + D(1) + "" in k})
    for k2, v2 in remote.items():
        if k2.startswith(TEST_BASE) and "" + D(0) + "" in k2: P6.remote[k2] = v2
    test6 = fresh(P6, "bot-test6", T35); test6.wake_check(); w6 = P6.writes
    check("S14 collision guards", "test Wolf refuses a production release served from its link", test6.apply(ptr(N1), ptr(N1)["sha256"]) == "not for this install" and P6.writes == w6)
    def tampered(mut):
        idx = json.loads(remote[PB + "core/releases/" + D(1) + "/release.json"]); mut(idx)
        b2 = (json.dumps(idx, indent=2) + "\n").encode()
        rem = {k: v for k, v in remote.items() if k.startswith(PB)}; rem[PB + "core/releases/" + D(1) + "/release.json"] = b2
        return rem, dict(ptr(N1), bytes=len(b2), sha256=sha(b2))
    for label, mut in [("an add-on id", lambda i: i["files"][0].__setitem__("live", "wolf-move")),
                       ("a pointer id", lambda i: i["files"][0].__setitem__("live", "wolf-router")),
                       ("the other family's id", lambda i: i["files"][0].__setitem__("live", "wolf-test-live-router")),
                       ("a description without Wolf only:", lambda i: i["files"][1].__setitem__("description", "Do this first. Wolf only: no.")),
                       ("another id root", lambda i: i.__setitem__("idRoot", "wolf-other-"))]:
        rem, pt = tampered(mut); P7 = Platform(rem); P7.library["wolf-move"] = {"scope": "library", "readonly": False, "text": "keep me", "by": "x"}
        x7 = fresh(P7, "bot-x7"); x7.wake_check(); n7 = P7.writes; snap7 = {k: v["text"] for k, v in P7.library.items()}
        res = x7.apply(pt, pt["sha256"])
        check("S14 collision guards", "tampered index naming " + label + ": refused, nothing written", res == "not for this install" and P7.writes == n7 and {k: v["text"] for k, v in P7.library.items()} == snap7)
    gw = fresh(Platform(remote), "bot-g")
    for bad_id in ["wolf-bootstrap", "wolf-router", "wolf-test-live-router", "t0-probe", "wolf-live-extra"]:
        try: gw.write_verify(bad_id, "x", lambda t: True); ok = False
        except GuardError: ok = True
        check("S14 collision guards", "direct write to %s refused by the allow-list" % bad_id, ok and not gw.P.library)
    P8 = Platform(remote); P8.library["wolf-live-router"] = {"scope": "library", "readonly": False, "text": "---\nname: wolf-live-router\ndescription: Mine\n---\nsomeone else's skill", "by": "other"}
    x8 = fresh(P8, "bot-x8"); r8 = x8.wake_check()
    check("S14 collision guards", "a non-Wolf skill at a live id is never overwritten, and nothing is half written", r8 == "refused" and P8.writes == 0 and x8.said[-1].startswith("A skill with that name already exists") and x8.use("wolf-router")[0] == "safe")
    P9 = Platform(remote); first = fresh(P9, "bot-first"); first.wake_check(); second = fresh(P9, "bot-second"); w9 = P9.writes
    check("S14 collision guards", "a second Wolf on the same id root attaches: no write of any kind", second.wake_check() == "attached" and second.apply(ptr(N1), ptr(N1)["sha256"]) == "attached" and second.addon_write(man) == "attached" and second.rollback_request().startswith("Another Wolf") and second.repair() == "attached" and P9.writes == w9)
    check("S14 collision guards", "the attached Wolf still reads the live copies", second.use("wolf-router")[0] == "live" and second.said[-1].startswith("Another Wolf on this account looks after"))
    P9.bots.discard("bot-first"); w9 = P9.writes; r9 = second.wake_check()
    check("S14 collision guards", "a claim held by a bot that is gone is taken over, and verified copies are not rewritten", r9 == "materialized" and P9.writes == w9 and P9.fs["/workspace/wolf-core/wolf-claim.json"]["bot"] == "bot-second")
    P10 = Platform(remote); P10.library["wolf-link"] = {"scope": "library", "readonly": False, "text": LEG, "by": "old"}
    w10 = fresh(P10, "bot-w10"); w10.wake_check()
    check("S14 collision guards", "an older unstamped add-on copy is adopted after a snapshot", w10.addon_write(man) == "installed" and w10.fget("backups/addon-link-old/wolf-link") == LEG)
    P11 = Platform(remote); P11.library["wolf-link"] = {"scope": "library", "readonly": False, "text": "---\nname: wolf-link\ndescription: Mine\n---\nnot wolf's", "by": "x"}
    w11 = fresh(P11, "bot-w11"); w11.wake_check(); n11 = P11.writes
    check("S14 collision guards", "a non-Wolf skill at an add-on id is never overwritten", w11.addon_write(man) == "refused" and P11.writes == n11)

    # S16 T9 and T10e side by side: an owner-edited copy of his own vs a foreign stand-in
    P12 = Platform(remote); w12 = fresh(P12, "bot-w12"); w12.wake_check()
    check("S16 edited vs foreign", "every write of the first install is a create", [x[0] for x in P12.log] == ["create"] * 8)
    P12.delete_skill("wolf-live-council"); r12 = w12.wake_check()
    check("S16 edited vs foreign", "T9a: a deleted id is restored with create, not update", r12 == "fixed" and P12.log[-1][:3] == ("create", "bot-w12", "wolf-live-council") and w12.said[-1].startswith("I repaired"))
    try: P12.update_skill("bot-w12", "wolf-live-extra", "x"); platform_refuses = False
    except WriteRefused as e: platform_refuses = str(e).startswith('Not saved: no skill with id "wolf-live-extra" exists')
    check("S16 edited vs foreign", "model: update on a missing id is refused with the T9 error text", platform_refuses)
    P12.library["wolf-live-persona"]["text"] = "edited"   # the owner's edit: stamp lost, description kept
    w12.said.clear(); r12 = w12.wake_check(); idx12, _ = w12.mem["index:" + V(0) + ""]
    check("S16 edited vs foreign", "T9b: an edited copy of his own (no stamp, same description) is restored", r12 == "fixed" and verified(P12.load("bot-w12", "wolf-live-persona"), V(0), [f for f in idx12["files"] if f["id"] == "wolf-persona"][0]))
    check("S16 edited vs foreign", "T9b: the owner's edit is saved before it is replaced, and told in one line", w12.fget("backups/edited/1/wolf-live-persona") == "edited" and w12.said[-1].startswith("I restored wolf-live-persona. Your edited copy is saved in backups/edited/1/"))
    P12.delete_skill("wolf-live-council"); P12.create_skill("bot-other", "wolf-live-council", "not wolf's", desc="Mine"); n12 = P12.writes
    r12 = w12.wake_check()
    check("S16 edited vs foreign", "T10e: a foreign stand-in at the same id is refused, untouched, 0 writes", r12 == "refused" and P12.writes == n12 and P12.library["wolf-live-council"]["text"] == "not wolf's" and w12.said[-1].startswith("A skill with that name already exists"))
    check("S16 edited vs foreign", "T10e: refusal leaves that skill in safe mode with one repair card", w12.use("wolf-council")[0] == "safe" and len([c for c in w12.cards if c[0].startswith("My Wolf skills")]) == 1)
    P12.delete_skill("wolf-live-council"); r12 = w12.wake_check()
    check("S16 edited vs foreign", "T10e: once the stand-in is removed the skill is created again", r12 == "fixed" and P12.log[-1][0] == "create")
    P12.library["wolf-live-persona"]["text"] = "edited"; P12.library["wolf-live-persona"]["desc"] = "Mine"; n12 = P12.writes
    check("S16 edited vs foreign", "edited text but a different description: refused, nothing written", w12.wake_check() == "refused" and P12.writes == n12 and P12.library["wolf-live-persona"]["text"] == "edited")
    P12.library["wolf-live-persona"]["desc"] = idx12["files"][7]["description"]
    P13 = Platform(remote); a13 = fresh(P13, "bot-a13"); a13.wake_check(); b13 = fresh(P13, "bot-b13"); P13.bots.discard("bot-a13")
    P13.library["wolf-live-persona"]["text"] = "edited"; n13 = P13.writes; r13 = b13.wake_check()
    check("S16 edited vs foreign", "a Wolf with no record of writing the copy (after a takeover) refuses an unstamped one", r13 == "refused" and P13.writes == n13 and P13.library["wolf-live-persona"]["text"] == "edited")
    P14 = Platform(remote); w14 = fresh(P14, "bot-w14"); w14.wake_check(); P14.library["wolf-live-persona"]["text"] = "edited"
    P14.fs["/workspace/wolf-core/wolf-claim.json"] = {"bot": "bot-someone"}; P14.bots.add("bot-someone"); n14 = P14.writes
    check("S16 edited vs foreign", "an edited copy is not restored while another Wolf holds the claim", w14.wake_check() == "attached" and P14.writes == n14)
    P15 = Platform(remote); w15 = fresh(P15, "bot-w15"); w15.wake_check(); P15.library["wolf-live-persona"]["text"] = "edited"
    w15.fdel_prefix("owned.json"); n15 = P15.writes
    check("S16 edited vs foreign", "no ownership record, no restore of an unstamped copy", w15.wake_check() == "refused" and P15.writes == n15)
    check("S16 edited vs foreign", "owned.json lists only the eight ids Wolf wrote", set(w12.owned()) == set(w12.LIVE.values()))

    # S17 reading a description from the saved file's YAML front matter (the library folds it: description: >-)
    PD = [f for f in idx35["files"] if f["id"] == "wolf-persona"][0]["description"]
    folded = platform_file("wolf-live-persona", PD, "body")
    naive = re.search(r"^description: (.*)$", folded, re.M).group(1)
    check("S17 description front matter", "the library writes the description folded, so the raw description: line is only >-", "\ndescription: >-\n  " in folded and naive == ">-")
    check("S17 description front matter", "folded >- is read back as the whole description", same_desc(front_matter_description(folded), PD))
    fm_cases = {
        "plain": "---\nname: x\ndescription: Mine\n---\nbody",
        "plain with trailing spaces": "---\nname: x\ndescription: Mine   \n---\nbody",
        "single-quoted": "---\nname: x\ndescription: 'Mine'\n---\nbody",
        "double-quoted": "---\nname: x\ndescription: \"Mine\"\n---\nbody",
        "literal |-": "---\nname: x\ndescription: |-\n  Mine\n---\nbody",
        "folded >": "---\nname: x\ndescription: >\n  Mine\n---\nbody",
        "CRLF": "---\r\nname: x\r\ndescription: >-\r\n  Mine\r\n---\r\nbody",
    }
    check("S17 description front matter", "plain, quoted, literal, folded, CRLF and trailing spaces all read as Mine", all(same_desc(front_matter_description(t), "Mine") for t in fm_cases.values()))
    quoted = "Wolf only: say \"help\", it's fine, a backslash \\ and more"
    dq = "---\nname: x\ndescription: " + json.dumps(quoted) + "\n---\nbody"
    sq = "---\nname: x\ndescription: '" + quoted.replace("'", "''") + "'\n---\nbody"
    check("S17 description front matter", "escapes in double quotes and doubled quotes in single quotes decode", front_matter_description(dq) == quoted and front_matter_description(sq) == quoted)
    multi_dq = "---\nname: x\ndescription: \"Wolf only: one\n  two\n  three\"\n---\nbody"
    lit = "---\nname: x\ndescription: |\n  line one\n  line two\n---\nbody"
    check("S17 description front matter", "a double-quoted value wrapped over lines folds to spaces; literal | keeps line breaks", front_matter_description(multi_dq) == "Wolf only: one two three" and front_matter_description(lit).rstrip("\n") == "line one\nline two")
    import glob
    real = sorted(glob.glob("/home/box/agent-data/workflows/wolf-test-live-*/SKILL.md"))
    if real:
        okr = all(norm_desc(front_matter_description(open(p).read())).startswith("Wolf only: live copy of") for p in real)
        check("S17 description front matter", "real library files written by the platform read back their description", okr and len(real) == 8)

    persona35 = [f for f in idx35["files"] if f["id"] == "wolf-persona"][0]
    def edited_persona(style="folded", nl="\n", desc=None, recorded_nl=False):
        P = Platform(remote); w = fresh(P, "bot-d17"); w.wake_check()
        lid = "wolf-live-persona"; sk = P.library[lid]
        d = sk["desc"] if desc is None else desc
        if recorded_nl:
            o = w.owned(); o[lid]["description"] = o[lid]["description"] + "\n"; w.fput("owned.json", o)
        P.library[lid] = dict(sk, text="edited", desc=d, style=style, nl=nl)
        n = P.writes; w.said.clear(); r = w.wake_check()
        return P, w, r, P.writes - n
    for style in ["folded", "double", "single", "literal", "plain"]:
        P, w, r, nw = edited_persona(style)
        check("S17 description front matter", "T9b with the description written %s: edited copy saved and restored" % style, r == "fixed" and nw == 1 and w.fget("backups/edited/1/wolf-live-persona") == "edited" and verified(P.load("bot-d17", "wolf-live-persona"), V(0), persona35))
    P, w, r, nw = edited_persona("folded", "\r\n", recorded_nl=True)
    check("S17 description front matter", "T9b with CRLF front matter and a trailing newline in the record: restored", r == "fixed" and nw == 1)
    P, w, r, nw = edited_persona("folded", desc="Mine")
    check("S17 description front matter", "T10f with a folded foreign description: refused, untouched, 0 writes", r == "refused" and nw == 0 and P.library["wolf-live-persona"]["text"] == "edited")
    P, w, r, nw = edited_persona("double", desc=PD.replace("calm", "Calm"))
    check("S17 description front matter", "a description that differs by one letter is refused (normalizing does not loosen the match)", r == "refused" and nw == 0)
    PL = Platform(remote); PL.library["wolf-link"] = {"scope": "library", "readonly": False, "text": "---\nname: wolf-link\ndescription: >-\n  Wolf only: older add-on copy\n---\nold body", "by": "old"}
    check("S17 description front matter", "an older add-on copy whose description is folded is still recognized", disk_desc(PL.library["wolf-link"]) == "Wolf only: older add-on copy")

    # S18 stale library folder: the folder is a hint; the platform's answer decides create vs update
    def fresh_installed():
        P = Platform(remote); w = fresh(P, "bot-s18"); w.wake_check(); return P, w
    persona0 = [f for f in idx35["files"] if f["id"] == "wolf-persona"][0]

    # folder still shows a skill the platform no longer has: update refused -> create
    P, w = fresh_installed()
    P.delete_skill("wolf-live-council"); P.stale_extra.add("wolf-live-council")
    P.calls.clear(); r = w.wake_check()
    check("S18 stale folder", "folder shows a deleted id: update is refused, retried once as create, restored", r == "fixed" and P.calls == [("update", "wolf-live-council"), ("create", "wolf-live-council")] and verified(P.load("bot-s18", "wolf-live-council"), V(0), [f for f in idx35["files"] if f["id"] == "wolf-council"][0]))
    check("S18 stale folder", "after the fallback the id is recorded in owned.json", "wolf-live-council" in w.owned())

    # folder lacks a skill the platform has (Wolf's own, stamped): create refused -> guards -> update
    P, w = fresh_installed()
    P.library["wolf-live-council"]["text"] = "<!-- wolf-core " + V(0) + " | wolf-live-council | sha256 x -->\nedited"
    P.stale_missing.add("wolf-live-council")
    P.calls.clear(); r = w.repair()
    check("S18 stale folder", "folder lacks an existing Wolf copy: create is refused, guards pass, retried once as update", r == "fixed" and P.calls == [("create", "wolf-live-council"), ("update", "wolf-live-council")] and verified(P.load("bot-s18", "wolf-live-council"), V(0), [f for f in idx35["files"] if f["id"] == "wolf-council"][0]))

    # folder lacks an id the platform has, held by someone else's skill: fallback update refused by the guards
    P, w = fresh_installed()
    P.delete_skill("wolf-live-council"); P.create_skill("bot-other", "wolf-live-council", "not wolf's", desc="Mine")
    P.stale_missing.add("wolf-live-council")
    P.calls.clear(); n = P.writes; w.said.clear(); r = w.wake_check()
    check("S18 stale folder", "folder lacks an id held by a non-Wolf skill: create refused, guards refuse the update, nothing written", r == "refused" and P.writes == n and P.library["wolf-live-council"]["text"] == "not wolf's" and ("update", "wolf-live-council") not in P.calls and w.said[-1].startswith("A skill with that name already exists"))

    # an edited copy of Wolf's own (stamp lost, same description) hidden from the folder: fallback update allowed by the record
    P, w = fresh_installed()
    P.library["wolf-live-persona"]["text"] = "edited"
    P.stale_missing.add("wolf-live-persona")
    P.calls.clear(); r = w.wake_check()
    check("S18 stale folder", "folder lacks Wolf's own edited copy: fallback update passes on owned.json and the description, edit saved", r == "fixed" and P.calls == [("create", "wolf-live-persona"), ("update", "wolf-live-persona")] and w.fget("backups/edited/1/wolf-live-persona") == "edited" and verified(P.load("bot-s18", "wolf-live-persona"), V(0), persona0))

    # same, but the description differs: refused
    P, w = fresh_installed()
    P.library["wolf-live-persona"]["text"] = "edited"; P.library["wolf-live-persona"]["desc"] = "Mine"
    P.stale_missing.add("wolf-live-persona")
    n = P.writes; r = w.wake_check()
    check("S18 stale folder", "folder lacks an unstamped copy with another description: fallback update refused, untouched", r == "refused" and P.writes == n and P.library["wolf-live-persona"]["text"] == "edited")

    # fallback while another Wolf holds the claim
    P, w = fresh_installed()
    P.library["wolf-live-council"]["text"] = "<!-- wolf-core " + V(0) + " | wolf-live-council | sha256 x -->\nedited"
    P.stale_missing.add("wolf-live-council")
    P.fs["/workspace/wolf-core/wolf-claim.json"] = {"bot": "bot-s18"}
    orig_guard = w.guard_now
    def claim_lost(name, w=w, P=P):
        P.fs["/workspace/wolf-core/wolf-claim.json"] = {"bot": "bot-other18"}; P.bots.add("bot-other18"); return orig_guard(name)
    w.guard_now = claim_lost
    P.calls.clear(); n = P.writes
    try: w.repair(); res = "done"
    except GuardError: res = "refused"
    check("S18 stale folder", "claim taken by another Wolf before the fallback update: no update", ("update", "wolf-live-council") not in P.calls and P.writes == n)

    # no fallback on other errors
    P, w = fresh_installed()
    P.library["wolf-live-council"]["text"] = "garbled"; P.refuse = {"wolf-live-council"}
    P.calls.clear()
    try: w.repair()
    except WriteRefused: pass
    P.refuse = set()
    check("S18 stale folder", "a refusal that is not 'no skill with id' or 'already exists' is not retried the other way", P.calls.count(("update", "wolf-live-council")) >= 1 and ("create", "wolf-live-council") not in P.calls)

    # apply and rollback go through the same write step
    P, w = fresh_installed()
    P.stale_missing |= set(w.LIVE.values())
    r = w.apply(ptr(N1), ptr(N1)["sha256"])
    check("S18 stale folder", "apply with every id missing from the folder still lands, each by fallback update", r == "applied" and len([f for f in P.fallbacks if f[1] == "create->update"]) == 8 and all(verified(P.load("bot-s18", f["live"]), V(1), f) for f in json.loads(open(os.path.join(N1, "core/releases", D(1), "release.json")).read())["files"]))
    P.stale_missing.clear(); P.stale_extra |= set(w.LIVE.values())
    for lid in list(w.LIVE.values()): P.delete_skill(lid)
    msg = w.rollback_request()
    check("S18 stale folder", "rollback with the folder still showing deleted ids restores all eight by fallback create", msg == "Back on Wolf core " + V(0) + "." and all(verified(P.load("bot-s18", f["live"]), V(0), f) for f in idx35["files"]))

    # S15 generator keeps the two roots apart
    def gen_exit(root_id, base):
        tmp = tempfile.mkdtemp(prefix="wolf-gen-"); dst = os.path.join(tmp, "repo"); shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".git"))
        m = json.load(open(os.path.join(dst, "core/meta.json"))); m["idRoot"] = root_id; m["baseLink"] = base; json.dump(m, open(os.path.join(dst, "core/meta.json"), "w"))
        shutil.rmtree(os.path.join(dst, "core/releases")); return subprocess.run([sys.executable, os.path.join(dst, "tools/build_release.py")], capture_output=True).returncode
    check("S15 generator", "production root with a test link is refused", gen_exit("wolf-", TEST_BASE) != 0)
    check("S15 generator", "test root with the production link is refused", gen_exit("wolf-test-", PB) != 0)
    check("S15 generator", "an id root that doesn't look like wolf-...- is refused", gen_exit("wolf", PB) != 0 and gen_exit("lupine-", TEST_BASE) != 0)
    check("S15 generator", "test root with its own link builds", gen_exit("wolf-other-", TEST_BASE) == 0)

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
