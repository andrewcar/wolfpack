#!/usr/bin/env python3
"""Builds a Wolf core release from core/src and core/kernel.

Outputs (all generated, never hand-edited):
  core/releases/<semver>-<N>/<live id>.md + release.json   (immutable once published)
  wolf-core-release.json                                    (pointer to the latest release)
  template/skills/<name>/SKILL.md                           (8 pointers + wolf-bootstrap, with the install pin)
  template/memory.txt                                       (memory lines the template ships)
  addons/*/wolf-addon-*-manifest.json                       (adds sha256 + bytes per skill body)
Usage: python3 tools/build_release.py [--check]
"""
import hashlib, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://raw.githubusercontent.com/andrewcar/wolfpack/main/"
CORE = ["wolf-router", "wolf-wake", "wolf-intake", "wolf-roster",
        "wolf-getting-started", "wolf-updates", "wolf-council", "wolf-persona"]
WRITE_ORDER = ["wolf-persona", "wolf-roster", "wolf-council", "wolf-intake",
               "wolf-getting-started", "wolf-wake", "wolf-updates", "wolf-router"]
KERNEL = 1
MIN_KERNEL = 1
BOOT_DESC = ("Wolf only: Wolf's kernel and the only writer of his own skills. Load it at the start of every wake, "
             "when a Wolf skill won't load, and when the owner has approved an update, an add-on install, or a rollback.")
BT = chr(96)

def sha(b): return hashlib.sha256(b).hexdigest()
def rd(p): return open(os.path.join(ROOT, p), encoding="utf-8").read()
def wr(p, s):
    full = os.path.join(ROOT, p); os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, "w", encoding="utf-8", newline="\n").write(s)

def live_id(name): return "wolf-live-" + name[len("wolf-"):]

def stub_body(name, safe):
    lid = live_id(name)
    q = lambda x: BT + x + BT
    return ("# %s (pointer)\n\nThis is the template's pointer for %s. The real skill is Wolf's own editable copy, %s.\n\n"
            "1. Load %s with the Skill tool and follow only it. If you are already following %s, ignore this skill.\n"
            "2. If %s is missing, won't load, or doesn't start with a %s stamp line, load %s and run Repair (on a first-ever wake, that writes the live copies), then go back to step 1.\n"
            "3. If Repair can't finish, follow Safe mode.\n\n"
            % (name, name, q(lid), q(lid), q(lid), q(lid), q("wolf-core"), q("wolf-bootstrap"))) + safe

def main(check=False):
    meta = json.loads(rd("core/meta.json"))
    version = meta["version"]
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+) \((\d+)\)", version)
    assert m, "version must look like 1.0.0 (N)"
    folder = "core/releases/%s.%s.%s-%s" % m.groups()
    files, problems = [], []
    for name in CORE:
        body = rd("core/src/%s.md" % name)
        if body.startswith("---"): problems.append(name + ": source must not carry a top block")
        if "\n## Pack overlay" in body or body.startswith("## Pack overlay"):
            problems.append(name + ": source must not carry a Pack overlay heading")
        if body.startswith("<!-- wolf-"): problems.append(name + ": source must not carry a stamp")
        b = body.encode("utf-8")
        lid = live_id(name)
        files.append({"id": name, "live": lid, "path": "%s/%s.md" % (folder, lid),
                      "bytes": len(b), "sha256": sha(b),
                      "description": "Live copy of %s, preferred over the template pointer. %s" % (name, meta["descriptions"][name]),
                      "_body": body})
    assert not problems, problems
    assert sorted(WRITE_ORDER) == sorted(CORE) and WRITE_ORDER[-1] == "wolf-router"
    index = {"template": "Wolf core", "version": version, "kernel": KERNEL, "minKernel": MIN_KERNEL,
             "changelog": meta["changelog"][:140],
             "files": [{k: v for k, v in f.items() if k != "_body"} for f in files],
             "writeOrder": WRITE_ORDER, "memory": meta.get("releaseMemory", []), "removed": []}
    index_text = json.dumps(index, indent=2, ensure_ascii=False) + "\n"
    ib = index_text.encode("utf-8")
    existing = os.path.join(ROOT, folder, "release.json")
    if os.path.exists(existing) and open(existing, "rb").read() != ib:
        sys.exit("release folder %s already exists with different content; bump the version" % folder)
    pointer = {"template": "Wolf core", "version": version, "changelog": meta["changelog"][:140],
               "kernel": KERNEL, "minKernel": MIN_KERNEL,
               "release": folder + "/release.json", "bytes": len(ib), "sha256": sha(ib)}
    pin = "Wolf core %s | release %s/release.json | bytes %d | sha256 %s" % (version, folder, len(ib), sha(ib))
    outputs = {folder + "/release.json": index_text,
               "wolf-core-release.json": json.dumps(pointer, indent=2, ensure_ascii=False) + "\n"}
    for f in files: outputs[f["path"]] = f["_body"]
    safe = rd("core/kernel/pointer-safe-mode.md")
    for name in CORE:
        outputs["template/skills/%s/SKILL.md" % name] = "---\nname: %s\ndescription: %s\n---\n%s" % (
            name, json.dumps(meta["descriptions"][name], ensure_ascii=False), stub_body(name, safe))
    kernel = rd("core/kernel/wolf-bootstrap.md")
    assert kernel.count("{{INSTALL_PIN}}") == 1
    outputs["template/skills/wolf-bootstrap/SKILL.md"] = "---\nname: wolf-bootstrap\ndescription: %s\n---\n%s" % (
        json.dumps(BOOT_DESC), kernel.replace("{{INSTALL_PIN}}", pin))
    outputs["template/memory.txt"] = (
        "Watching: Wolf core | manifest %swolf-core-release.json | installed %s | skipped none\n" % (BASE, version))
    for d in sorted(os.listdir(os.path.join(ROOT, "addons"))):
        for fn in sorted(os.listdir(os.path.join(ROOT, "addons", d))):
            if fn.endswith("-manifest.json"):
                p = "addons/%s/%s" % (d, fn)
                man = json.loads(rd(p))
                for s in man["skills"]:
                    b = s["body"].encode("utf-8"); s["bytes"] = len(b); s["sha256"] = sha(b)
                outputs[p] = json.dumps(man, indent=1)  # keep the repo's existing add-on format
    stale = [p for p, s in outputs.items() if not os.path.exists(os.path.join(ROOT, p)) or rd(p) != s]
    if check:
        print("stale: " + ", ".join(stale) if stale else "all generated files up to date"); return 1 if stale else 0
    for p, s in outputs.items(): wr(p, s)
    idx = json.loads(rd(folder + "/release.json"))
    for f in idx["files"]:
        b = open(os.path.join(ROOT, f["path"]), "rb").read()
        assert len(b) == f["bytes"] and sha(b) == f["sha256"], f["path"]
    assert sha(open(existing, "rb").read()) == pointer["sha256"]
    print("built", version, "| index sha", pointer["sha256"][:12], "| files", len(idx["files"]), "| wrote", len(stale))
    return 0

if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
