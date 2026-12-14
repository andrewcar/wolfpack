#!/usr/bin/env python3
"""Leak, ID/secret, and old-word scans over everything that ships.
Leak and old-word lists match the earlier Wolf release scans. The repo's own raw links
(raw.githubusercontent.com/<owner>/wolfpack/...) are the one allowed place for the repo owner name.
Old words are compared with the 0c99dab baseline: only NEW hits fail."""
import os, re, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.environ.get("WOLF_SCAN_ROOT", HERE)   # scan another tree (a test build) with this repo's baseline
SHIP = ["template", "core/src", "core/kernel", "core/releases", "addons", "wolf-core-release.json", "README.md", "core/meta.json", "onplatform"]
LEAK = re.compile(r"Andrew|Katie|BotBot|FleetBot|ChainBot|PressBot|Capgemini|andrewcar|gmail1|me\.com|mineclaw|notion\.com|#[0-9a-f]{8}\b|Austin|fleetswap"
                  r"|Daily Den|daily-den|Armchair|Dwigt|MoneyBot|Hearth|eggbot|UpdateBot|Swarmageddon|Polyrunner|zagan|Life Fleet|America/Chicago|Carvajal|Kevin|Erwin", re.I)
ALLOW = re.compile(r"(https://)?(raw\.githubusercontent\.com|github\.com)/andrewcar/wolfpack[^\s\"')]*")
IDS = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b|github_pat_|ghp_[A-Za-z0-9]{20}|\bsk-[A-Za-z0-9]{16}|xai-[A-Za-z0-9]{16}|AKIA[0-9A-Z]{16}|-----BEGIN|x\.ai/bot/", re.I)
HEX = re.compile(r"\b[0-9a-f]{40,64}\b")
OLD = re.compile(r"\bfleets?\b|\bcensus\b|\blanes?\b|\bsiloed\b|\bparked\b|purgatory|drift check|daily pulse|weekly upkeep|round table|owner config|steward", re.I)
def files():
    for s in SHIP:
        p = os.path.join(ROOT, s)
        if os.path.isfile(p): yield s
        else:
            for dp, _, fns in os.walk(p):
                for fn in fns: yield os.path.relpath(os.path.join(dp, fn), ROOT)
def baseline_text():
    out = subprocess.run(["git", "-C", HERE, "show", "0c99dab:wolf-core-manifest.json"], capture_output=True, text=True).stdout
    for d in ["link", "move", "newspaper", "podcast", "storage"]:
        out += subprocess.run(["git", "-C", HERE, "show", "0c99dab:addons/%s/wolf-addon-%s-manifest.json" % (d, d)], capture_output=True, text=True).stdout
    out += subprocess.run(["git", "-C", HERE, "show", "0c99dab:README.md"], capture_output=True, text=True).stdout
    return out
def main():
    leak, ids, hexbad, old_new, old_base = [], [], [], [], {}
    import json
    base = baseline_text()
    base_counts = {}
    for m in OLD.finditer(base.replace("\\n", "\n")): base_counts[m.group(0).lower()] = base_counts.get(m.group(0).lower(), 0) + 1
    seen = {}
    for f in files():
        text = open(os.path.join(ROOT, f), encoding="utf-8").read()
        for i, line in enumerate(text.splitlines(), 1):
            clean = ALLOW.sub("<repo-link>", line)
            for m in LEAK.finditer(clean): leak.append("%s:%d %s" % (f, i, m.group(0)))
            for m in IDS.finditer(line): ids.append("%s:%d %s" % (f, i, m.group(0)[:12]))
            if HEX.search(line) and "sha256" not in line: hexbad.append("%s:%d" % (f, i))
        if f.startswith("core/releases") or (f.startswith("addons") and False): continue  # copies of core/src, counted once
        if f.endswith(".json") and f.startswith("addons"): text = json.dumps(json.loads(text)); text = text.replace("\\n", "\n")
        for m in OLD.finditer(text): seen[m.group(0).lower()] = seen.get(m.group(0).lower(), 0) + 1
    for w, n in seen.items():
        if n > base_counts.get(w, 0): old_new.append("%s: %d now vs %d at 0c99dab" % (w, n, base_counts.get(w, 0)))
    print("leak scan:", len(leak), "hits"); [print("  " + x) for x in leak[:20]]
    print("id/secret scan:", len(ids), "hits"); [print("  " + x) for x in ids[:20]]
    print("bare long-hex outside sha256 fields:", len(hexbad)); [print("  " + x) for x in hexbad[:20]]
    print("old-word scan (new hits vs baseline):", len(old_new)); [print("  " + x) for x in old_new]
    print("old-word baseline carried over unchanged:", ", ".join("%s x%d" % kv for kv in sorted(base_counts.items())) or "none")
    return 1 if (leak or ids or hexbad or old_new) else 0
if __name__ == "__main__":
    sys.exit(main())
