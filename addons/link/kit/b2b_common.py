"""Shared B2B v4 helpers: per-copy home, peer store, self identity, envelope, HMAC signing, POST, version heads-up.
stdlib only. Never prints auth values or keys."""
import datetime, hashlib, hmac, json, os, re, shlex, sys, unicodedata, uuid
import urllib.request, urllib.error, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION, LEGACY = "3", ("1",)   # WIRE format: unchanged from v3 so v3 and v4 kits verify each other
KIT = os.environ.get("B2B_TEST_KIT") or "4"   # kit release, carried as QR "kit" and signed payload.kit (env = tests only)
WARN_AT = 9                     # adding the 9th linked person shows the size warning (no hard limit)
SIG_FIELDS = ("id", "from", "to", "layer", "payload", "sent_at", "reply_to")
FIELDS = ("URL", "AUTH", "BOT", "OWNER", "STATUS", "MY_KEY", "PEER_KEY", "SCANNED", "ECHOED", "THEIR_NONCE", "LINKED_AT",
          "KIT", "NOTED")
SECRET = ("auth", "my_key", "peer_key", "their_nonce")
EXIT_REFUSED, EXIT_COLLISION, EXIT_NEW_PERSON, EXIT_NO_HOME = 2, 3, 4, 5

def now(): return datetime.datetime.now(datetime.timezone.utc)

def out(*cols):
    """One tab-separated safe line for the bot. Callers never pass secrets."""
    print("\t".join(str(c) for c in cols)); sys.stdout.flush()

def die(status, say, code=1, **kv):
    out(status, *[f"{k}: {v}" for k, v in kv.items()], f"say: {say}"); sys.exit(code)

# ---------- per-copy home ----------
# Every copy of the B2B bot on a shared box keeps ALL its data in its own home
# (/workspace/b2b/copies/<slug>/: peers/, inbox/, self.env, pending_nonces.json, seen_ids.json; dirs 700, files 600).
# Scripts get it from --home DIR (anywhere on the command line) or env B2B_HOME and REFUSE to run without one.
# There is deliberately no default and no fallback to a shared peers folder (B2B_STORE is ignored).
_HOME = None
NO_HOME = ("This B2B copy has no home folder, so nothing ran. Use the path from this copy's memory line "
           "\u201cB2B home: /workspace/b2b/copies/<slug>\u201d (or finish B2B v4 setup in this copy's chat).")

def take_home(argv=None):
    """Strip --home DIR / --home=DIR from argv (in place) and return DIR or None."""
    argv = sys.argv if argv is None else argv
    for i, x in enumerate(list(argv)):
        if x == "--home" and i + 1 < len(argv): v = argv[i + 1]; del argv[i:i + 2]; return v
        if x.startswith("--home="): del argv[i]; return x[7:]
    return None

def use_home(h=None):
    """Set this run's copy home (flag value, else B2B_HOME). Refuses (exit 5) when missing or unsafe."""
    global _HOME
    h = h or os.environ.get("B2B_HOME") or ""
    if not h.strip(): die("refused", NO_HOME, EXIT_NO_HOME)
    rp = os.path.realpath(os.path.expanduser(h))
    shared = {os.path.realpath(x) for x in (HERE, os.path.join(HERE, "peers"), os.path.join(HERE, "copies"), "/workspace/b2b",
                                             "/workspace/b2b/peers", "/workspace/b2b/copies", "/", os.path.expanduser("~"))}
    if rp in shared: die("refused", "That's the shared kit folder, not a copy's home. Use this copy's own B2B home.", EXIT_NO_HOME)
    if not os.path.isdir(rp): die("refused", "This copy's B2B home folder is missing. Finish B2B v4 setup in this copy's chat.", EXIT_NO_HOME)
    os.chmod(rp, 0o700)
    for sub in ("peers", "inbox"):
        d = os.path.join(rp, sub); os.makedirs(d, mode=0o700, exist_ok=True); os.chmod(d, 0o700)
    _HOME = rp
    return rp

def init_home():
    """Called by every script before doing anything: --home flag, else B2B_HOME, else refuse."""
    h = take_home()
    if any(x in ("-h", "--help") for x in sys.argv[1:]): return None   # help text only
    return use_home(h)

def home():
    if not _HOME: die("refused", NO_HOME, EXIT_NO_HOME)
    return _HOME

def home_file(name): return os.path.join(home(), name)
def store_dir(): return os.path.join(home(), "peers")

def slugify(name, rand=None):
    """'Ana & Ben' -> 'ana-ben-x7k2q'. Lowercase name + short random suffix, so two copies never collide."""
    base = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")[:24].strip("-") or "b2b"
    import secrets as _s
    rand = rand or "".join(_s.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(5))
    return f"{base}-{rand}"

def safe_name(s):
    n = re.sub(r"[^A-Z0-9]+", "_", (s or "").upper()).strip("_")
    if not n: die("error", "empty peer name")
    return n[:48]

def peer_id(owner, bot): return safe_name(" ".join(x for x in (owner, bot) if x))
def pretty(n): n = (n or "").strip(); return n.title() if n.isupper() else n
def display(owner, bot):
    o, b = pretty(owner), (bot or "").strip()
    return f"{o} ({b})" if o and b else (o or b or "?")
def first(owner, bot=""): return (pretty(owner).split() or [bot or "Unknown"])[0]

def check_url(url):
    u = urllib.parse.urlparse(url or "")
    if u.scheme == "https" and u.netloc: return
    if u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost"): return
    die("error", "peer url must be https:// (http only for localhost)")

def norm_auth(a): return re.sub(r"^authorization\s*:\s*", "", (a or "").strip(), flags=re.I)

def clean(s, n=2000):
    """Single display line: no newlines/tabs/control or bidi chars, capped."""
    r = []
    for ch in str(s if s is not None else ""):
        if ch in "\r\n": r.append(" ⏎ ")
        elif ch == "\t": r.append(" ")
        elif unicodedata.category(ch) == "Cc": continue
        elif unicodedata.category(ch) == "Cf" and ch != "\u200d": continue
        else: r.append(ch)
    s = re.sub(r" {2,}", " ", "".join(r)).strip()
    return s if len(s) <= n else s[:n] + "…"

# ---------- env files ----------
def q(s): return "'" + str(s).replace("'", "'\\''") + "'"

def read_envfile(path):
    res = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"): continue
            if line.startswith("export "): line = line[7:]
            k, _, v = line.partition("=")
            res[k.strip()] = (shlex.split(v) or [""])[0]
    return res

def write_private(path, text):
    fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: f.write(text)
    os.replace(path + ".tmp", path); os.chmod(path, 0o600)

def write_envfile(path, kv, comment=""):
    body = (f"# {comment}\n" if comment else "") + "".join(f"export {k}={q(v)}\n" for k, v in kv.items())
    write_private(path, body)

# ---------- peers ----------
def peer_path(n): return os.path.join(store_dir(), n + ".env")

def read_peer(n):
    p = peer_path(n)
    if not os.path.exists(p): return None
    kv = read_envfile(p)
    return {f.lower(): kv.get(f"B2B_{n}_{f}", "") for f in FIELDS}

def write_peer(n, d):
    kv = {f"B2B_{n}_{f}": d.get(f.lower(), "") for f in FIELDS}
    write_envfile(peer_path(n), kv, f"B2B v{KIT} peer {n}: {display(d.get('owner'), d.get('bot'))} [{state(d)}]")

def state(d):
    if not d: return "NONE"
    if d.get("status") in ("ACTIVE", "PENDING"): return d["status"]
    return "LEGACY"  # v2 file: url+auth, no keys

def list_peers():
    d = store_dir()
    return sorted(f[:-4] for f in os.listdir(d) if f.endswith(".env") and f != "self.env")

def linked_people():
    """Peers in this copy that count as people in the chat: ACTIVE or PENDING (legacy v2 files don't count)."""
    return [x for x in list_peers() if state(read_peer(x)) in ("ACTIVE", "PENDING")]

def resolve(name):
    """Exact v3 name, else unique owner-first-name match among v3 peers, else exact legacy file."""
    n = safe_name(name); names = list_peers()
    v3 = [x for x in names if state(read_peer(x)) != "LEGACY"]
    if n in v3: return n
    hits = [x for x in v3 if x == n or x.startswith(n + "_") or safe_name(read_peer(x).get("owner") or "-") == n]
    if len(hits) == 1: return hits[0]
    if len(hits) > 1: die("ambiguous", f"Which one: {', '.join(hits)}?", 1, peer=n)
    if n in names: return n
    return n

def load_peer(name):
    """(n, rec) from store, else legacy env vars B2B_<NAME>_URL/_AUTH, else (n, None)."""
    n = resolve(name); rec = read_peer(n)
    if rec is None and os.environ.get(f"B2B_{n}_URL") and os.environ.get(f"B2B_{n}_AUTH"):
        rec = {f.lower(): "" for f in FIELDS}
        rec.update(url=os.environ[f"B2B_{n}_URL"], auth=os.environ[f"B2B_{n}_AUTH"], owner=n.title())
    return n, rec

# ---------- self ----------
def load_self():
    """Env B2B_SELF_URL/_AUTH (this bot's secrets), names from <home>/self.env (env overrides)."""
    kv = {}
    f = home_file("self.env")
    if os.path.exists(f): kv = read_envfile(f)
    g = lambda k: os.environ.get(k) or kv.get(k, "")
    return {"url": g("B2B_SELF_URL"), "auth": g("B2B_SELF_AUTH"), "bot": g("B2B_SELF_BOT") or "Grok Bot", "owner": g("B2B_SELF_OWNER")}

def self_label(s=None):
    s = s or load_self()
    return os.environ.get("B2B_SELF") or display(s["owner"], s["bot"])

def parse_from(label, version):
    """'Owner (Bot)' in v3, 'Bot (Owner)' in v1 -> (owner, bot)."""
    m = re.match(r"^\s*(.*?)\s*\((.*)\)\s*$", str(label or ""))
    if not m: return str(label or ""), ""
    a, b = m.group(1), m.group(2)
    return (a, b) if version == VERSION else (b, a)

# ---------- envelope + signing ----------
def canonical(env):
    return json.dumps({k: env.get(k) for k in SIG_FIELDS}, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

def sign(key, env): return hmac.new(key.encode(), canonical(env), hashlib.sha256).hexdigest()

def sig_ok(key, env):
    s = env.get("sig")
    return bool(key) and isinstance(s, str) and hmac.compare_digest(sign(key, env), s)

def envelope(sender, to, layer, payload, reply_to=None, received_at=None, done_by=None, extra=None, version=VERSION, key=None):
    env = {"b2b": version, "id": str(uuid.uuid4()), "from": sender, "to": to, "layer": layer,
           "payload": payload, "sent_at": now().isoformat()}
    if extra: env.update(extra)
    if reply_to: env["reply_to"] = reply_to
    if received_at:
        ra = datetime.datetime.fromisoformat(received_at.replace("Z", "+00:00"))
        if ra.tzinfo is None: ra = ra.astimezone()
        rp = now()
        env["receipt"] = {"done_by": done_by or sender, "received_at": ra.isoformat(),
                          "replied_at": rp.isoformat(), "elapsed_s": round((rp - ra).total_seconds(), 1)}
    if key: env["sig"] = sign(key, env)
    return env

def unwrap(raw):
    e = json.loads(raw)
    if isinstance(e, dict) and "b2b" not in e and "body" in e:  # tolerate wrapped webhook events
        e = e["body"] if isinstance(e["body"], dict) else json.loads(e["body"])
    if not isinstance(e, dict): raise ValueError("not an object")
    return e

def post(url, auth, env, timeout=20):
    req = urllib.request.Request(url, data=json.dumps(env).encode(), method="POST",
          headers={"Content-Type": "application/json", "Authorization": norm_auth(auth)})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return str(r.status)
    except urllib.error.HTTPError as e: return str(e.code)
    except Exception as e:
        msg = str(e)
        for s in (auth, norm_auth(auth), url): msg = msg.replace(s, "***") if s else msg
        return f"error {type(e).__name__}: {msg}"

# ---------- kit version heads-up (never sent to the friend; shown only to my owner) ----------
def kit_of(v):
    v = str(v or "").strip()
    return v if re.fullmatch(r"[0-9]{1,4}", v) else "3"   # v3 kits send no kit field

def vnum(v):
    try: return int(v)
    except Exception: return 0

def heads_up(rec, theirs, name):
    """Record the peer's kit in rec (caller writes it) and return extra output columns, once per version pair.
    Behind = me: 'You're on B2B vN; Name is on vM. Their owner can update their copy.' + 'update: me'.
    Ahead = me: 'Name's copy is on an older B2B. They'll need to update.'"""
    theirs = kit_of(theirs); rec["kit"] = theirs
    if theirs == KIT: rec["noted"] = ""; return []
    pair = f"{theirs}/{KIT}"
    if rec.get("noted") == pair: return []
    rec["noted"] = pair
    if vnum(theirs) > vnum(KIT):
        return [f"heads-up: You're on B2B v{KIT}; {name} is on v{theirs}. Their owner can update their copy.", "update: me"]
    return [f"heads-up: {name}'s copy is on an older B2B. They'll need to update."]
