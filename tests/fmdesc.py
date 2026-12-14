"""Minimal reader for the description field of a skill file's YAML front matter (no PyYAML needed).

The platform stores a skill as: a line "---", the front matter (name, description), a line "---", then the body.
UpdateSkill may write the description plain, single-quoted, double-quoted (with escapes), folded (">", ">-", ">+")
or literal ("|", "|-", "|+"), possibly wrapped over several lines, with CRLF line ends or trailing spaces.
front_matter_description() returns the decoded value, or "" when there is none.
norm_desc() puts a description in the form used for comparisons: line ends unified, leading and trailing
whitespace (a trailing newline included) removed.
"""
import re

def norm_desc(s):
    if s is None: return ""
    return s.replace("\r\n", "\n").replace("\r", "\n").strip()

def same_desc(a, b): return norm_desc(a) == norm_desc(b)

def _fm_lines(text):
    t = text.replace("\r\n", "\n").replace("\r", "\n")
    if t.startswith("\ufeff"): t = t[1:]
    lines = t.split("\n")
    if not lines or lines[0].rstrip() != "---": return None
    for i in range(1, len(lines)):
        if lines[i].rstrip() in ("---", "..."): return lines[1:i]
    return None

_KEY = re.compile(r"""^(?:description|"description"|'description')[ \t]*:(?:[ \t]+(.*))?$""")
_BLOCK = re.compile(r"^([|>])(?:([1-9])([+-]?)|([+-]?)([1-9]?))$")
_SIMPLE = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n", "v": "\v", "f": "\f", "r": "\r",
           "e": "\x1b", " ": " ", '"': '"', "/": "/", "\\": "\\", "N": "\x85", "_": "\xa0", "L": "\u2028", "P": "\u2029"}

def _dq_tokens(s):
    """Tokens of a double-quoted scalar body: ('c', ch) or ('break', None) for an escaped line break."""
    out = []; i = 0; n = len(s)
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n:
            e = s[i + 1]
            if e == "\n":
                j = i + 2
                while j < n and s[j] in " \t\n": j += 1
                out.append(("break", None)); i = j; continue
            if e in _SIMPLE: out.append(("br" if e == "n" else "c", _SIMPLE[e])); i += 2; continue
            w = {"x": 2, "u": 4, "U": 8}.get(e)
            if w and i + 2 + w <= n:
                try: out.append(("c", chr(int(s[i + 2:i + 2 + w], 16)))); i += 2 + w; continue
                except ValueError: pass
            out.append(("c", e)); i += 2; continue
        out.append(("c", c)); i += 1
    return out

def _dq_end(s):
    """Index of the closing quote of double-quoted scalar s (s[0] == '"'), or -1."""
    i = 1
    while i < len(s):
        if s[i] == "\\": i += 2; continue
        if s[i] == '"': return i
        i += 1
    return -1

def _sq_end(s):
    i = 1
    while i < len(s):
        if s[i] == "'":
            if i + 1 < len(s) and s[i + 1] == "'": i += 2; continue
            return i
        i += 1
    return -1

def _fold(parts):
    """Fold content lines (YAML flow folding): single breaks become spaces, empty lines become breaks,
    breaks next to a more-indented line stay."""
    out = ""; prev = None; blanks = 0
    for p in parts:
        if p.strip() == "": blanks += 1; continue
        more = p[:1] in (" ", "\t")
        if prev is not None:
            if blanks: out += "\n" * blanks
            elif more or prev == "more": out += "\n"
            else: out += " "
        elif blanks: out += "\n" * blanks
        out += p; prev = "more" if more else "normal"; blanks = 0
    return out

def _fold_quoted(lines):
    """Quoted scalars continued on later lines: continuation lines are trimmed on both sides."""
    parts = [lines[0].rstrip(" \t")] + [x.strip(" \t") for x in lines[1:-1]] + ([lines[-1].lstrip(" \t")] if len(lines) > 1 else [])
    return parts

def _decode_double(inner_lines):
    text = "\n".join(_fold_quoted(inner_lines))
    toks = _dq_tokens(text)
    # split into lines of characters, remembering escaped breaks
    lines = [[]]; brk = []
    for kind, ch in toks:
        if kind == "break": lines.append([]); brk.append(True); continue
        if ch == "\n" and kind != "br": lines.append([]); brk.append(False); continue
        lines[-1].append(ch)
    res = "".join(lines[0]); blanks = 0
    for j in range(1, len(lines)):
        seg = "".join(lines[j])
        if brk[j - 1]: res += seg; blanks = 0; continue
        if seg == "": blanks += 1; continue
        res += ("\n" * blanks if blanks else " ") + seg; blanks = 0
    return res

def front_matter_description(text):
    if text is None: return ""
    if isinstance(text, bytes): text = text.decode("utf-8", "replace")
    fm = _fm_lines(text)
    if fm is None: return ""
    for k, line in enumerate(fm):
        m = _KEY.match(line.rstrip())
        if not m: continue
        v = (m.group(1) or "").strip()
        rest = fm[k + 1:]
        blk = []
        for x in rest:
            if x.strip() == "" or x[:1] in (" ", "\t"): blk.append(x)
            else: break
        bm = _BLOCK.match(v)
        if bm:
            style = bm.group(3) or bm.group(4) or ""
            ind = bm.group(2) or bm.group(5)
            nonempty = [x for x in blk if x.strip()]
            if ind: width = int(ind)
            elif nonempty: width = min(len(x) - len(x.lstrip(" ")) for x in nonempty)
            else: width = 0
            parts = [x[width:] for x in blk]
            while parts and parts[-1].strip() == "": parts.pop()
            val = "\n".join(parts) if bm.group(1) == "|" else _fold(parts)
            if nonempty and style != "-": val += "\n"
            return val
        if v[:1] == '"':
            buf = [v]; closed = _dq_end(v) >= 0
            for x in blk:
                if closed: break
                buf.append(x); closed = _dq_end("\n".join(buf)) >= 0
            s = "\n".join(buf); end = _dq_end(s)
            inner = s[1:end] if end >= 0 else s[1:]
            return _decode_double(inner.split("\n"))
        if v[:1] == "'":
            buf = [v]; closed = _sq_end(v) >= 0
            for x in blk:
                if closed: break
                buf.append(x); closed = _sq_end("\n".join(buf)) >= 0
            s = "\n".join(buf); end = _sq_end(s)
            inner = s[1:end] if end >= 0 else s[1:]
            mark = inner.replace("''", "\x00")
            return _fold(_fold_quoted(mark.split("\n"))).replace("\x00", "'")
        # plain scalar, possibly continued on indented lines
        def plain(x):
            mm = re.search(r"[ \t]#", x)
            return (x[:mm.start()] if mm else x).rstrip()
        pieces = [plain(v)] if v and not v.startswith("#") else []
        blanks = 0
        for x in blk:
            if x.strip() == "": blanks += 1; continue
            if x.lstrip().startswith("#"): break
            pieces.append(("\n" * blanks if blanks else (" " if pieces else "")) + plain(x.strip()))
            blanks = 0
        return "".join(pieces)
    return ""
