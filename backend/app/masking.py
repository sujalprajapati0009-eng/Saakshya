"""Privacy mask: hides most of each identifier (for screen-sharing or sharing a report).
The stored evidence is never changed; only what is displayed/exported."""
import re

from .extract import EMAIL_RE, IMEI_RE, IP_RE, PHONE_RE, TXN_RE, UPI_RE, _valid_ip

DOT = "\u2022"


def _phone(m):
    digits = m.group(1) + m.group(2)
    return f"+91 {digits[:2]}{DOT*3} {DOT*3}{digits[-2:]}"


def _local(addr: str) -> str:
    local, _, domain = addr.partition("@")
    return f"{local[:2]}{DOT*3}@{domain}"


def _ip(m):
    ip = m.group(1)
    if not _valid_ip(ip):
        return m.group(0)
    a, b, _, _ = ip.split(".")
    return m.group(0).replace(ip, f"{a}.{b}.x.x")


ACCOUNT_DIGITS = re.compile(r"\b\d{9,18}\b")


def mask_text(text: str) -> str:
    if not text:
        return text
    text = EMAIL_RE.sub(lambda m: _local(m.group(0)), text)
    text = UPI_RE.sub(lambda m: m.group(0).replace(m.group(1), _local(m.group(1))), text)
    text = IP_RE.sub(_ip, text)
    text = PHONE_RE.sub(_phone, text)
    text = TXN_RE.sub(lambda m: m.group(1)[:5] + DOT * 4 + m.group(1)[-3:], text)
    text = IMEI_RE.sub(lambda m: m.group(0).replace(m.group(1), DOT * 12 + m.group(1)[-3:]), text)
    text = ACCOUNT_DIGITS.sub(lambda m: DOT * (len(m.group(0)) - 4) + m.group(0)[-4:], text)
    return text
