"""Text utilities: tokenising, forensic entity extraction (phones, IPs, UPI IDs, emails,
transaction IDs, account numbers) and timestamp normalisation across many formats."""
import re
from datetime import datetime

STOPWORDS = set("""
a an the and or but if then else of to in on at by for from with about as into over under after before between during
is are was were be been being am do does did done doing have has had having can could should would will shall may might must
i me my we our you your he him his she her it its they them their this that these those there here what which who whom whose
when where why how all any each every some such no not only own same so than too very just also more most other
tell show give list find explain describe summarise summarize please kindly know according mentioned mention mentions say says said
details detail information info evidence record records document documents file files case regarding related anything something
happen happened happens get got take took make made one ones per via upon whether yes did does doing
many much go goes went see saw seen use used look looked anyone someone exact exactly approximately
suspicious important relevant unusual main key specific overall possible notable significant particular
same two three four five six first second third come came while
""".split())

IRREGULAR = {
    "lost": "lose", "sent": "send", "found": "find", "paid": "pay", "gave": "give", "given": "give", "took": "take",
    "taken": "take", "left": "leave", "met": "meet", "told": "tell", "spoke": "speak", "spoken": "speak", "made": "make",
    "bought": "buy", "sold": "sell", "kept": "keep", "stole": "steal", "stolen": "steal", "wrote": "write",
    "written": "write", "came": "come", "knew": "know", "known": "know", "began": "begin", "held": "hold",
    "heard": "hear", "said": "say", "fled": "flee", "hid": "hide", "hidden": "hide", "slept": "sleep", "asleep": "sleep",
}

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MONTH_RE = r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"


def stem(w: str) -> str:
    """Small, consistent English stemmer (same rules applied to questions and evidence)."""
    w = w.lower()
    w = IRREGULAR.get(w, w)
    if w.isdigit() or len(w) <= 3:
        return w
    for suf, minlen in (("ing", 6), ("ed", 5), ("es", 5), ("s", 4)):
        if w.endswith(suf) and len(w) >= minlen and not w.endswith("ss"):
            w = w[: -len(suf)]
            break
    if w.endswith("ure") and len(w) >= 7:
        w = w[:-3]
    if w.endswith("e") and len(w) > 4:
        w = w[:-1]
    return w


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


# ---------------------------------------------------------------- entities
PHONE_RE = re.compile(r"(?<![\d\w])(?:\+?91[\s\-]?)?([6-9]\d{4})[\s\-]?(\d{5})(?!\d)")
IP_RE = re.compile(r"(?<![\d.])((?:\d{1,3}\.){3}\d{1,3})(?![\d.]*\d)")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")
UPI_RE = re.compile(r"(?<![\w.@])([A-Za-z0-9][A-Za-z0-9._\-]{1,63}@[A-Za-z]{2,20})(?![\w@])(?!\.[A-Za-z])")
TXN_RE = re.compile(r"\b((?:UTR|TXN|REF)[\-:]?\s?[A-Z0-9]{6,})\b")
ACCOUNT_RE = re.compile(r"(?:a/c|acct|account)\s*(?:no\.?|number|#)?\s*[:\-]?\s*(\d{9,18})\b", re.I)
IMEI_RE = re.compile(r"IMEI[\s:#-]*(\d{15})\b", re.I)


def _valid_ip(ip: str) -> bool:
    parts = ip.split(".")
    return len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)


def extract_entities(text: str) -> list[tuple[str, str, str]]:
    """Returns (type, normalized_value, raw_text) tuples."""
    out: list[tuple[str, str, str]] = []
    for m in PHONE_RE.finditer(text):
        digits = m.group(1) + m.group(2)
        out.append(("phone", f"+91 {digits[:5]} {digits[5:]}", m.group(0)))
    emails = set()
    for m in EMAIL_RE.finditer(text):
        e = m.group(0).rstrip(".").lower()
        emails.add(e)
        out.append(("email", e, m.group(0)))
    for m in UPI_RE.finditer(text):
        u = m.group(1).lower()
        if any(e.startswith(u) for e in emails):
            continue
        out.append(("upi_id", u, m.group(1)))
    for m in IP_RE.finditer(text):
        if _valid_ip(m.group(1)):
            out.append(("ip_address", m.group(1), m.group(1)))
    for m in TXN_RE.finditer(text):
        out.append(("transaction_id", re.sub(r"[\s:\-]", "", m.group(1)).upper(), m.group(1)))
    for m in ACCOUNT_RE.finditer(text):
        out.append(("bank_account", m.group(1), m.group(1)))
    for m in IMEI_RE.finditer(text):
        out.append(("imei", m.group(1), m.group(1)))
    return out


def entity_tokens(text: str) -> list[str]:
    """Normalised entity + date tokens appended to the search index so that
    '9000011223', '+91 90000 11223' and '+91-90000-11223' all match each other."""
    toks = [f"ent_{t}_{re.sub(r'[^a-z0-9]', '', v.lower())}" for t, v, _ in extract_entities(text)]
    toks += [f"date_{d.strftime('%Y%m%d')}" for d, _, _, _ in extract_datetimes(text)]
    return toks


# ---------------------------------------------------------------- dates & times
_PATTERNS = [
    # 2026-03-14T02:14:33+05:30 / 2026-03-14 02:41:07 / 2026-03-14
    ("iso", re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2})(?::(\d{2}))?)?")),
    # [14/03/26, 3:05:17 AM]  14-03-2026 03:20:44   14/03/2026
    ("dmy", re.compile(r"\b(\d{1,2})[/\-](\d{1,2})[/\-](\d{4}|\d{2})\b(?:,?\s+(\d{1,2}):(\d{2})(?::(\d{2}))?(?:\s*([AaPp])\.?[Mm]\.?)?)?")),
    # 14 March 2026 at 11:30 AM  /  Sat, 21 Mar 2026 10:15:00 +0530  /  14th March 2026
    ("dmonthy", re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+" + _MONTH_RE + r",?\s+(20\d{2})"
                           r"(?:,?\s*(?:at|around|about|approx\.?|by)?\s*(\d{1,2})[:.](\d{2})(?::(\d{2}))?(?:\s*([AaPp])\.?[Mm]\.?)?)?")),
    # March 14, 2026
    ("monthdy", re.compile(_MONTH_RE + r"\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d{2})"
                           r"(?:,?\s*(?:at|around|about)?\s*(\d{1,2})[:.](\d{2})(?::(\d{2}))?(?:\s*([AaPp])\.?[Mm]\.?)?)?")),
]


def _mk(y, mo, d, hh, mm, ss, ampm):
    y = int(y)
    if y < 100:
        y += 2000
    has_time = hh is not None
    h = int(hh) if hh is not None else 0
    if ampm:
        ap = ampm.lower()
        if ap == "p" and h < 12:
            h += 12
        if ap == "a" and h == 12:
            h = 0
    try:
        return datetime(y, int(mo), int(d), h, int(mm or 0), int(ss or 0)), has_time
    except ValueError:
        return None, False


def extract_datetimes(text: str) -> list[tuple[datetime, bool, str, int]]:
    """Returns (datetime, has_time, raw_match, start_index). Day-first for dd/mm (Indian format).
    Timezone offsets are ignored: all times are treated as IST local time."""
    found, taken = [], []
    for kind, rx in _PATTERNS:
        for m in rx.finditer(text):
            s, e = m.span()
            if any(s < te and e > ts for ts, te in taken):
                continue
            g = m.groups()
            if kind == "iso":
                dt, ht = _mk(g[0], g[1], g[2], g[3], g[4], g[5], None)
            elif kind == "dmy":
                dt, ht = _mk(g[2], g[1], g[0], g[3], g[4], g[5], g[6])
            elif kind == "dmonthy":
                dt, ht = _mk(g[2], MONTHS[g[1][:3].lower()], g[0], g[3], g[4], g[5], g[6])
            else:
                dt, ht = _mk(g[2], MONTHS[g[0][:3].lower()], g[1], g[3], g[4], g[5], g[6])
            if dt and 1990 <= dt.year <= 2100:
                taken.append((s, e))
                found.append((dt, ht, m.group(0).strip(), s))
    return sorted(found, key=lambda x: x[3])
