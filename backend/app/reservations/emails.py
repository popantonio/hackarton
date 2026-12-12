"""Email normalization, so one inbox counts as one reservation per campaign."""

from __future__ import annotations

import re
import unicodedata

_SHAPE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s.]{2,}$")
_GMAIL = {"gmail.com", "googlemail.com"}


class InvalidEmailError(ValueError):
    pass


def normalize_email(raw: str) -> str:
    """Canonical form of an address for counting.

    Case-insensitive, ignores +tags ("ana+fest@x.ro" is "ana@x.ro"), and for
    Gmail ignores dots and treats googlemail.com as gmail.com, since all of
    those deliver to the same inbox.
    """
    email = unicodedata.normalize("NFKC", raw).strip().lower()
    if len(email) > 254 or not _SHAPE.match(email):
        raise InvalidEmailError("Enter a valid email address, for example ana@example.com.")
    local, domain = email.rsplit("@", 1)
    local = local.split("+", 1)[0]
    if domain in _GMAIL:
        domain = "gmail.com"
        local = local.replace(".", "")
    if not local:
        raise InvalidEmailError("Enter a valid email address, for example ana@example.com.")
    return f"{local}@{domain}"
