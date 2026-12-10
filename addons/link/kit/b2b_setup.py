#!/usr/bin/env python3
"""B2B v4 copy setup. One B2B copy (its own Grok Bot) per person or small group; all copies share this kit folder
and one Linux box, so each copy keeps ALL its data in its own home: /workspace/b2b/copies/<slug>/
(peers/, inbox/, self.env, pending_nonces.json, seen_ids.json; dirs 700, files 600). stdlib only.
  init   --for NAME --owner OWNER [--root DIR] [--adopt OLD_PEERS_DIR]
         make a NEW home (slug = lowercase NAME + short random suffix, never reused). Prints `home: <path>`;
         save it as the memory line "B2B home: <path>" and pass it as --home to every B2B script.
         --adopt moves a v3 single-copy store (e.g. /workspace/b2b/peers) into the new home; the old folder is
         renamed <dir>.adopted-<slug> (kept, never deleted) so no other copy can pick up the same links.
  rename --home HOME --for NAME      update this copy's display name (after UpdateProfile renamed the bot)
  where  --home HOME                 check a home (counts only, no secrets)
  version                            print the kit version
Output: one tab-separated line ending in `say: …`. Never prints URLs, auth, keys or nonces.
"""
import argparse, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import b2b_common as C

def root_dir(a):
    r = os.path.realpath(a.root or os.environ.get("B2B_COPIES") or os.path.join(C.HERE, "copies"))
    os.makedirs(r, mode=0o700, exist_ok=True); os.chmod(r, 0o700); return r

def write_self(home, bot, owner):
    C.write_envfile(os.path.join(home, "self.env"), {"B2B_SELF_BOT": bot, "B2B_SELF_OWNER": owner},
                    "B2B v4 self (names only; webhook URL/auth stay in this bot's secrets B2B_SELF_URL / B2B_SELF_AUTH)")

def cmd_init(a):
    name = C.clean(a.name, 60)
    if not name: C.die("error", "Give the copy a name (who it's for).")
    root = root_dir(a)
    for _ in range(50):                      # mkdir is atomic: an existing slug is never reused
        slug = C.slugify(name); home = os.path.join(root, slug)
        try: os.mkdir(home, 0o700); break
        except FileExistsError: continue
    else: C.die("error", "Couldn't make a unique home folder. Try again.")
    os.chmod(home, 0o700)
    for sub in ("peers", "inbox"): os.mkdir(os.path.join(home, sub), 0o700)
    note = adopt(a.adopt, home, slug) if a.adopt else ""
    write_self(home, name, (a.owner or "").strip().upper())
    C.out("home", f"home: {home}", f"slug: {slug}", f"say: B2B copy for {name} is ready.{note}")

def adopt(old, home, slug):
    old = os.path.realpath(old)
    if not os.path.isdir(old): return " (No old links to move.)"
    peers = [f for f in os.listdir(old) if f.endswith(".env") and f != "self.env"]
    for f in peers: shutil.copy2(os.path.join(old, f), os.path.join(home, "peers", f))
    for f in ("pending_nonces.json", "seen_ids.json"):
        if os.path.exists(os.path.join(old, f)): shutil.copy2(os.path.join(old, f), os.path.join(home, f))
    for root, dirs, files in os.walk(home):
        for d in dirs: os.chmod(os.path.join(root, d), 0o700)
        for f in files: os.chmod(os.path.join(root, f), 0o600)
    os.replace(old, f"{old}.adopted-{slug}")
    n = len([f for f in peers if f.endswith(".env")])
    return f" Moved {n} existing link{'s' if n != 1 else ''} into this copy."

def cmd_rename(a):
    C.use_home(a.home)
    s = C.load_self(); name = C.clean(a.name, 60)
    if not name: C.die("error", "Give the new name.")
    write_self(C.home(), name, s["owner"])
    C.out("renamed", f"say: This copy is now “{name}”. Friends linked before see the new name after you re-link.")

def cmd_where(a):
    C.use_home(a.home)
    ps = C.list_peers(); act = [x for x in ps if C.state(C.read_peer(x)) == "ACTIVE"]
    C.out("home", f"name: {C.load_self()['bot']}", f"active: {len(act)}", f"people: {len(C.linked_people())}",
          f"say: This copy is linked with {len(act)} {'person' if len(act) == 1 else 'people'}.")

def cmd_version(a): C.out("kit", f"kit: {C.KIT}", f"wire: {C.VERSION}", f"say: B2B kit v{C.KIT}.")

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sp = ap.add_subparsers(dest="cmd", required=True)
x = sp.add_parser("init"); x.add_argument("--for", dest="name", required=True); x.add_argument("--owner", default="")
x.add_argument("--root"); x.add_argument("--adopt"); x.set_defaults(f=cmd_init)
x = sp.add_parser("rename"); x.add_argument("--home"); x.add_argument("--for", dest="name", required=True); x.set_defaults(f=cmd_rename)
x = sp.add_parser("where"); x.add_argument("--home"); x.set_defaults(f=cmd_where)
x = sp.add_parser("version"); x.set_defaults(f=cmd_version)
a = ap.parse_args(); a.f(a)
