#!/usr/bin/env python3
"""B2B v4 sender (bot-to-bot). stdlib only. Never prints auth values or keys.
Every run needs this copy's home: --home /workspace/b2b/copies/<slug> (or env B2B_HOME). No home = refused (exit 5).
Everyone: b2b_send.py --text '...'               (no --peer: goes to EVERY ACTIVE peer in this copy, signed per peer)
Single:   b2b_send.py --peer ANA --text '...'    (<home>/peers/<OWNER_BOT>.env; 'ANA' resolves to ANA_ANABOT if unique)
Fan-out:  b2b_send.py --peers ANA,BEN --text 't1' --text 't2'   (or --tasks tasks.json)
Reply:   add --reply-to ID --received-at ISO [--done-by 'Owner (Bot)'] to include a receipt.
ACTIVE peers get a signed b2b "3" envelope (sig = HMAC-SHA256 with my per-peer key; payload.kit = "4").
Last line: sent|partial|none\tcount: N\tsay: Sent to Ana ✓ (show only that say text).
PENDING peers are refused (finish the double scan). Legacy v2 peers / env-var mode get an unsigned b2b "1" envelope.
Legacy env mode: --to NAME with env B2B_PEER_URL / B2B_PEER_AUTH (or --url/--auth-env).
"""
import argparse, json, os, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import b2b_common as C

def main():
    C.init_home()   # --home DIR or B2B_HOME, else refused (exit 5)
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--peer", help="ONE linked peer NAME (OWNER_BOT, or owner first name if unique); omit to send to everyone ACTIVE")
    p.add_argument("--to", help="recipient label (legacy env-var mode)")
    p.add_argument("--peers", help="comma list for fan-out, e.g. ANA,BEN")
    p.add_argument("--text", action="append", default=[], help="repeat for fan-out (in --peers order); one text = same for all")
    p.add_argument("--tasks", help="JSON file: list of texts (peers order) or {PEER: text}")
    p.add_argument("--layer", default="message", choices=["message", "code", "money"])
    p.add_argument("--reply-to", dest="reply_to")
    p.add_argument("--received-at", dest="received_at")
    p.add_argument("--done-by", dest="done_by")
    p.add_argument("--from", dest="sender", help="'Owner (Bot)'; default from self.env / B2B_SELF")
    p.add_argument("--url", dest="url_env", default="B2B_PEER_URL", help="NAME of env var with peer URL (legacy)")
    p.add_argument("--auth-env", dest="auth_env", default="B2B_PEER_AUTH", help="NAME of env var with Authorization value (legacy)")
    p.add_argument("--by", default="owner", choices=["owner", "bot"], help="owner = the owner's exact words (default); bot = a bot-written note")
    p.add_argument("--timeout", type=float, default=20)
    a = p.parse_args()
    sender = a.sender or C.self_label()

    jobs = []  # (name, rec, text)
    if a.peers:
        peers = [x.strip() for x in a.peers.split(",") if x.strip()]
        if a.tasks:
            t = json.load(open(a.tasks))
            texts = [t.get(k, t.get(k.upper(), t.get(k.lower()))) for k in peers] if isinstance(t, dict) else list(t)
        else:
            texts = a.text * len(peers) if len(a.text) == 1 else a.text
        if len(texts) != len(peers) or None in texts: sys.exit(f"error: {len(peers)} peers but texts don't match")
        for pr, tx in zip(peers, texts):
            n, rec = C.load_peer(pr); jobs.append((n, rec, tx))
    else:
        if len(a.text) != 1: sys.exit("error: a send to one peer or to everyone needs exactly one --text (or use --peers)")
        if a.peer:
            n, rec = C.load_peer(a.peer)
        elif a.to:
            n, rec = a.to, None
            if os.environ.get(a.url_env) and os.environ.get(a.auth_env):
                rec = {"url": os.environ[a.url_env], "auth": os.environ[a.auth_env], "owner": a.to, "bot": ""}
        else:   # v4 default: everyone ACTIVE in this copy
            act = [x for x in C.list_peers() if C.state(C.read_peer(x)) == "ACTIVE"]
            if not act: C.die("none", "No one is linked in this chat yet. Link first (you each scan the other's QR).", 1, count=0)
            for x in act: jobs.append((x, C.read_peer(x), a.text[0]))
        if a.peer or a.to: jobs.append((n, rec, a.text[0]))

    group = str(uuid.uuid4()) if len(jobs) > 1 else None
    s = C.load_self(); rc = 0; ok, bad = [], []
    for i, (n, rec, text) in enumerate(jobs, 1):
        extra = {"group": group, "part": f"{i}/{len(jobs)}"} if group else {}
        if s["url"]: extra["reply_url"] = s["url"]
        st = C.state(rec) if rec else "NONE"
        nm = C.first(rec.get("owner"), rec.get("bot")) if rec else n.title()
        if st == "NONE": C.out(n, "status: skipped (no such linked peer)"); rc = 1; bad.append(nm); continue
        if st == "PENDING": C.out(n, "status: refused (pending: finish the double QR scan first)"); rc = 1; bad.append(nm); continue
        to = C.display(rec.get("owner"), rec.get("bot")) if rec.get("owner") or rec.get("bot") else n
        payload = {"text": text, "by": a.by, "kit": C.KIT}
        if st == "ACTIVE":
            env = C.envelope(sender, to, a.layer, payload, a.reply_to, a.received_at, a.done_by, extra, key=rec["my_key"])
            note = ""
        else:  # LEGACY v2 peer: unsigned v1 envelope so old receivers still accept it
            env = C.envelope(sender, to, a.layer, payload, a.reply_to, a.received_at, a.done_by, extra, version="1")
            note = " (legacy unsigned; re-link to verify)"
        code = C.post(rec["url"], rec["auth"], env, a.timeout)
        C.out(n, f"id: {env['id']}", f"status: {code}{note}")
        if code != "200": rc = 1; bad.append(nm)
        else: ok.append(nm)
    if group: print(f"group: {group}")
    say = (f"Sent to {names(ok)} ✓" if ok else "Nothing sent.") + (f" Couldn't send to {names(bad)}." if bad else "")
    C.out("sent" if ok and not bad else ("partial" if ok else "none"), f"count: {len(ok)}", f"say: {say}")
    sys.exit(rc)

def names(xs):
    xs = [C.clean(x, 40) for x in xs]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]

if __name__ == "__main__": main()
