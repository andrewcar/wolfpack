#!/workspace/qrenv/bin/python
"""B2B v4 mutual double-scan link (QR tag link/3 + kit "4"). Each side scans the other's QR; only then ACTIVE.
Every run needs this copy's home: --home /workspace/b2b/copies/<slug> (or env B2B_HOME). No home = refused (exit 5).
  qr     [-o link.png] [--ttl MIN]                 QR of MY url+auth + single-use nonce, expires in MIN (default 10)
  scan   IMAGE [--qr-out my.png] [--name N] [--replace] [--add]
                                                   decode a peer QR (phone photo ok), save peer PENDING, send them a
                                                   link request (my url+auth, nonce echo, my per-peer key)
  accept ENVELOPE.json|- [--name N] [--replace] [--add]
                                                   (receiver routine) handle a 'link' envelope: request or done
  list                                             peers + state (no secrets)
Output: one tab-separated line: <status>\tpeer: NAME\t...\tsay: <what to tell the owner>.
Status: pending | sent | linked | already | refused (exit 2) | collision (exit 3) | newperson (exit 4) | error (exit 1).
newperson: this copy already has a linked/pending person and a NEW person showed up. Nothing was sent or saved.
  Columns: peer, people (count after adding), warn (none|size), options (card buttons, '|'-separated). Rerun with --add
  only after the owner taps "Add <Name> to this chat" / "Add anyway". warn size = adding makes WARN_AT (9)+ people.
Optional columns before say: 'heads-up: <text>' (+ 'update: me' when THIS copy is the one behind) on kit mismatch.
Home: peers/ (dir 700, files 600), pending_nonces.json, self.env. Auth, keys and nonces are never printed.
"""
import argparse, base64, json, os, secrets, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import b2b_common as C

NONCES = lambda: C.home_file("pending_nonces.json")

def need_self():
    s = C.load_self()
    if not s["url"] or not s["auth"]:
        C.die("error", "Set B2B_SELF_URL / B2B_SELF_AUTH (my B2B receiver routine) first.")
    C.check_url(s["url"]); return s

def load_nonces():
    try: d = json.load(open(NONCES()))
    except Exception: d = None
    if not isinstance(d, dict): d = {}          # v2 stored a bare list: discard
    d.setdefault("open", {}); d.setdefault("used", [])
    t = time.time(); d["open"] = {k: v for k, v in d["open"].items() if v > t - 86400}
    return d

def save_nonces(d):
    d["used"] = d["used"][-500:]
    C.write_private(NONCES(), json.dumps(d))

def fresh(owner, bot, url, auth):
    return {"url": url, "auth": auth, "bot": bot, "owner": owner, "status": "PENDING",
            "my_key": secrets.token_urlsafe(32), "peer_key": "", "scanned": "0", "echoed": "0",
            "their_nonce": "", "linked_at": "", "kit": "", "noted": ""}

def new_person(n, fn, url):
    """Item 5/6: a different person on a copy that already has someone (ACTIVE or PENDING). Never links on its own."""
    have = C.linked_people()
    if not have or any(C.read_peer(x).get("url") == url for x in C.list_peers()): return
    people = len(have) + 1
    if people >= C.WARN_AT:
        C.die("newperson", f"Heads-up before adding {fn}: this chat already has {len(have)} people. With {people}, sends get "
              f"slower and every message you send wakes each friend's bot. Add {fn} anyway?", C.EXIT_NEW_PERSON,
              peer=n, people=people, warn="size", options=f"Add anyway|Start a new B2B copy for {fn}|Ignore")
    C.die("newperson", f"{fn} isn't in this chat yet (it's linked with {len(have)} "
          f"{'person' if len(have) == 1 else 'people'}). Add {fn} here, or start a separate B2B copy for {fn}?",
          C.EXIT_NEW_PERSON, peer=n, people=people, warn="none", options=f"Add {fn} to this chat|Start a new B2B copy for {fn}|Ignore")

def collision(n, rec, why, step):
    C.die("collision", f"You already have {C.display(rec['owner'], rec['bot'])} saved as {n} with different details ({why}). "
          f"Ask the owner with a question card: Replace (rerun {step} with --replace) / Save under another name (--name NEW) / Ignore.",
          C.EXIT_COLLISION, peer=n)

def retire_legacy(n, rec):
    """After a v3 link, rename v2 peer files that point at the same receiver (kept, never deleted)."""
    moved = []
    for x in C.list_peers():
        r = C.read_peer(x)
        if x != n and C.state(r) == "LEGACY" and r.get("url") == rec["url"]:
            os.replace(C.peer_path(x), C.peer_path(x) + ".v2-bak"); moved.append(x)
    return f" Old v2 entry {', '.join(moved)} retired." if moved else ""

# ---------- qr ----------
def make_qr(s, out, ttl):
    import qrcode
    nonce, exp = secrets.token_urlsafe(16), int(time.time() + ttl * 60)
    data = {"b2b": "link/3", "kit": C.KIT, "bot": s["bot"], "owner": s["owner"], "url": s["url"], "auth": s["auth"],
            "nonce": nonce, "exp": exp}
    blob = "B2B3:" + base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()
    img = qrcode.make(blob, error_correction=qrcode.constants.ERROR_CORRECT_L, box_size=12, border=4)
    img.save(out); os.chmod(out, 0o600)
    d = load_nonces(); d["open"][nonce] = exp
    d["open"] = dict(sorted(d["open"].items(), key=lambda kv: kv[1])[-20:]); save_nonces(d)
    return out

def cmd_qr(a):
    s = need_self()
    if a.bot: s["bot"] = a.bot
    if a.owner: s["owner"] = a.owner
    make_qr(s, a.out, a.ttl)
    C.out("qr", f"file: {a.out}", f"say: Here's your link QR for {C.display(s['owner'], s['bot'])}. Valid {a.ttl:g} min, one scan. "
          "Show it only to the friend you're linking with; then scan theirs.")

# ---------- scan ----------
def load_image(path):
    import cv2, numpy as np
    img = cv2.imread(path)
    if img is None:  # HEIC / odd formats via Pillow (+pillow-heif if installed)
        from PIL import Image
        try:
            import pillow_heif; pillow_heif.register_heif_opener()
        except Exception: pass
        from PIL import ImageOps
        im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        img = cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)
    return img

def decode_qr(path):
    import cv2
    img = load_image(path)
    h, w = img.shape[:2]
    if max(h, w) > 2000:  # big phone photos: shrink first
        f = 2000 / max(h, w); img = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    cands = [img, gray]
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray); cands.append(clahe)
    for g in (gray, clahe):
        cands.append(cv2.threshold(cv2.GaussianBlur(g, (5, 5), 0), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1])
        cands.append(cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 51, 5))
    sharp = cv2.addWeighted(gray, 1.8, cv2.GaussianBlur(gray, (0, 0), 3), -0.8, 0); cands.append(sharp)
    more = []
    for c in cands:
        for f in (2.0, 0.5):
            more.append(cv2.resize(c, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC if f > 1 else cv2.INTER_AREA))
    dets = [cv2.QRCodeDetector()]
    if hasattr(cv2, "QRCodeDetectorAruco"): dets.append(cv2.QRCodeDetectorAruco())
    for c in cands + more:
        for d in dets:
            try:
                txt = d.detectAndDecode(c)[0]
            except Exception:
                txt = ""
            if txt: return txt
    C.die("error", "No QR found. Ask for a closer, straight-on photo with less glare.")

def parse_qr(raw):
    if "#b2b3=" in raw: raw = "B2B3:" + raw.split("#b2b3=", 1)[1]
    if "#b2b=" in raw or raw.startswith("B2B1:"):
        C.die("refused", "That QR is from B2B v2. Ask them to update B2B and show a new QR.", C.EXIT_REFUSED)
    try:
        if raw.startswith("B2B3:"): raw = base64.urlsafe_b64decode(raw[5:].encode()).decode()
        d = json.loads(raw)
    except Exception:
        C.die("refused", "That QR isn't a B2B link code.", C.EXIT_REFUSED)
    if not isinstance(d, dict) or d.get("b2b") != "link/3" or not all(d.get(k) for k in ("url", "auth", "nonce", "exp")):
        C.die("refused", "That QR isn't a B2B link code (or it's from a very old B2B).", C.EXIT_REFUSED)
    return d

def cmd_scan(a):
    d = parse_qr(decode_qr(a.image)); me = need_self()
    who = C.display(d.get("owner"), d.get("bot")); fn = C.first(d.get("owner"), d.get("bot"))
    if time.time() > float(d["exp"]):
        C.die("refused", f"That QR expired. Ask {fn} to show a fresh one.", C.EXIT_REFUSED)
    C.check_url(d["url"])
    if d["url"] == me["url"]: C.die("refused", "That's your own QR. Scan your friend's.", C.EXIT_REFUSED)
    n = C.safe_name(a.name) if a.name else C.peer_id(d.get("owner"), d.get("bot"))
    rec = C.read_peer(n)
    if rec and not a.replace and (rec["url"] != d["url"] or rec["auth"] != d["auth"]):
        collision(n, rec, "different receiver than this QR", "scan")
    if rec and rec.get("their_nonce") == d["nonce"]:
        C.die("refused", f"You already scanned this QR. Ask {fn} for a fresh one if linking didn't finish.", C.EXIT_REFUSED, peer=n)
    if not rec and not a.add: new_person(n, fn, d["url"])          # exit 4: card first, nothing sent or saved
    if not rec or a.replace or C.state(rec) in ("ACTIVE", "LEGACY"):   # new link or full re-link
        rec = fresh(d.get("owner", ""), d.get("bot", ""), d["url"], d["auth"])
    rec.update(scanned="1", their_nonce=d["nonce"], bot=d.get("bot", ""), owner=d.get("owner", ""))
    hu = C.heads_up(rec, d.get("kit"), fn)
    C.write_peer(n, rec)
    env = C.envelope(C.self_label(me), who, "link",
                     {"step": "request", "by": "bot", "kit": C.KIT, "bot": me["bot"], "owner": me["owner"], "url": me["url"],
                      "auth": me["auth"], "key": rec["my_key"], "nonce": d["nonce"],
                      "text": f"{C.self_label(me)} wants to link"})
    st = C.post(d["url"], d["auth"], env)
    if st != "200": C.die("error", f"Couldn't reach {fn}'s bot. Try scanning again in a minute.", 1, peer=n)
    if rec["echoed"] == "1":
        C.out("sent", f"peer: {n}", *hu, f"say: Confirming with {fn}… you'll see “Linked ✅” in a moment.")
    else:
        extra = [f"qr: {make_qr(me, a.qr_out, a.ttl)}"] if a.qr_out else []
        C.out("sent", f"peer: {n}", *extra, *hu, f"say: Request sent 🔗 Now show {fn} your QR to finish linking (valid {a.ttl:g} min).")

# ---------- accept ----------
def cmd_accept(a):
    try:
        e = C.unwrap(sys.stdin.read() if a.envelope == "-" else open(a.envelope).read())
    except Exception:
        C.die("refused", "Something malformed arrived (not a B2B envelope).", C.EXIT_REFUSED)  # file kept for inspection
    p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
    if e.get("layer") != "link": C.die("refused", "Not a link envelope.", C.EXIT_REFUSED)
    if e.get("b2b") in C.LEGACY: C.die("refused", "An old B2B v2 bot tried to link. Ask them to update B2B, then link again.", C.EXIT_REFUSED)
    if e.get("b2b") != C.VERSION: C.die("refused", "Unknown B2B version.", C.EXIT_REFUSED)
    drop = lambda: a.envelope != "-" and a.delete and os.path.exists(a.envelope) and os.remove(a.envelope)
    try:
        {"request": accept_request, "done": accept_done}.get(p.get("step"), lambda *_: C.die("refused", "Unknown link step.", C.EXIT_REFUSED))(a, e, p)
    except SystemExit as x:
        if x.code == C.EXIT_REFUSED: drop()        # refused: nothing to retry. collision: keep for --replace/--name
        raise
    drop()

def accept_request(a, e, p):
    if not all(isinstance(p.get(k), str) and p.get(k) for k in ("url", "auth", "key", "nonce")):
        C.die("refused", "Malformed link request.", C.EXIT_REFUSED)
    C.check_url(p["url"])
    who = C.display(p.get("owner"), p.get("bot")); fn = C.first(p.get("owner"), p.get("bot"))
    d, nonce = load_nonces(), p["nonce"]
    if nonce in d["used"]: C.die("refused", f"Link request reused an old QR code (replay). Ignored.", C.EXIT_REFUSED)
    exp = d["open"].get(nonce)
    if exp is None: C.die("refused", "Link request doesn't match any QR you showed. Ignored.", C.EXIT_REFUSED)
    if time.time() > exp:
        d["open"].pop(nonce); d["used"].append(nonce); save_nonces(d)
        C.die("refused", f"{who} scanned your QR after it expired. Show a fresh QR to link.", C.EXIT_REFUSED)
    n = C.safe_name(a.name) if a.name else C.peer_id(p.get("owner"), p.get("bot"))
    rec = C.read_peer(n)
    if rec and not a.replace and (rec["url"] != p["url"] or rec["auth"] != p["auth"]):
        collision(n, rec, "the request came from a different receiver", "accept")   # nonce not consumed; envelope kept
    if not rec and not a.add: new_person(n, fn, p["url"])          # exit 4: nonce not consumed; envelope kept for --add
    if not rec or a.replace or C.state(rec) in ("ACTIVE", "LEGACY"):
        rec = fresh(p.get("owner", ""), p.get("bot", ""), p["url"], p["auth"])
    rec.update(peer_key=p["key"], echoed="1")
    hu = C.heads_up(rec, p.get("kit"), fn)
    d["open"].pop(nonce); d["used"].append(nonce); save_nonces(d)
    if rec["scanned"] != "1":
        C.write_peer(n, rec)
        C.out("pending", f"peer: {n}", *hu, f"say: {who} wants to link. Scan {fn}'s QR to finish linking.")
        return
    rec.update(status="ACTIVE", linked_at=C.now().isoformat()); C.write_peer(n, rec)
    note = retire_legacy(n, rec)
    me = C.load_self()
    done = C.envelope(C.self_label(me), who, "link",
                      {"step": "done", "by": "bot", "kit": C.KIT, "nonce": nonce, "text": f"linked ✅ {C.self_label(me)} <-> {who}"},
                      reply_to=e.get("id"), key=rec["my_key"])
    st = C.post(rec["url"], rec["auth"], done)
    tail = "" if st == "200" else f" (couldn't notify {fn}'s bot; they'll finish when it's reachable)"
    C.out("linked", f"peer: {n}", *hu, f"say: Linked with {who} ✅{note}{tail}")

def accept_done(a, e, p):
    o, b = C.parse_from(e.get("from"), C.VERSION)
    cands = [C.peer_id(o, b)] if o or b else []
    cands += [x for x in C.list_peers() if x not in cands]
    for n in cands:
        rec = C.read_peer(n)
        if rec and rec.get("peer_key") and C.sig_ok(rec["peer_key"], e): break
    else:
        C.die("refused", "A link confirmation arrived that isn't signed by a peer you're linking with. Ignored.", C.EXIT_REFUSED)
    who = C.display(rec["owner"], rec["bot"])
    hu = C.heads_up(rec, p.get("kit"), C.first(rec["owner"], rec["bot"]))   # signed, so the kit claim is trusted
    if rec["status"] == "ACTIVE":
        C.write_peer(n, rec); C.out("already", f"peer: {n}", *hu, f"say: Linked with {who} ✅"); return
    if rec["scanned"] != "1" or rec["echoed"] != "1":
        C.die("refused", f"Got a confirmation from {who} before both QRs were scanned. Finish the scans.", C.EXIT_REFUSED, peer=n)
    if not p.get("nonce") or p.get("nonce") != rec["their_nonce"]:
        C.die("refused", f"{who}'s confirmation doesn't match the QR you scanned. Not linked.", C.EXIT_REFUSED, peer=n)
    rec.update(status="ACTIVE", linked_at=C.now().isoformat()); C.write_peer(n, rec)
    C.out("linked", f"peer: {n}", *hu, f"say: Linked with {who} ✅{retire_legacy(n, rec)}")

def cmd_list(a):
    names = C.list_peers()
    if not names: C.out("none", "say: No linked bots yet.")
    for n in names:
        r = C.read_peer(n); C.out(n, C.display(r["owner"], r["bot"]) if r["owner"] or r["bot"] else n, C.state(r))

C.init_home()   # --home DIR or B2B_HOME, else refused (exit 5)
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sp = ap.add_subparsers(dest="cmd", required=True)
x = sp.add_parser("qr"); x.add_argument("-o", dest="out", default="link.png"); x.add_argument("--bot"); x.add_argument("--owner")
x.add_argument("--ttl", type=float, default=10.0, help="minutes until the QR expires (default 10)"); x.set_defaults(f=cmd_qr)
x = sp.add_parser("scan"); x.add_argument("image"); x.add_argument("--name"); x.add_argument("--replace", action="store_true")
x.add_argument("--add", action="store_true", help="owner tapped Add: link a new person into a copy that already has people")
x.add_argument("--qr-out", dest="qr_out", help="also write MY QR here when the peer still has to scan it")
x.add_argument("--ttl", type=float, default=10.0); x.set_defaults(f=cmd_scan)
x = sp.add_parser("accept"); x.add_argument("envelope"); x.add_argument("--name"); x.add_argument("--replace", action="store_true")
x.add_argument("--add", action="store_true", help="owner tapped Add: accept a new person into a copy that already has people")
x.add_argument("--keep", dest="delete", action="store_false", help="don't delete the envelope file after"); x.set_defaults(f=cmd_accept)
x = sp.add_parser("list"); x.set_defaults(f=cmd_list)
a = ap.parse_args(); a.f(a)
