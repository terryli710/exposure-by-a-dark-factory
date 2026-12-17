"""Strict input validation (spec §3, §4). Every failure raises Invalid -> 422."""
import re

VERSION_RE = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
PACKAGE_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")


class Invalid(Exception):
    """A malformed body, missing field, wrong type or out-of-range value."""


def obj(value, required, optional=()):
    """A JSON object with exactly the named fields (all required ones present)."""
    if not isinstance(value, dict):
        raise Invalid("expected an object")
    allowed = set(required) | set(optional)
    for key in value:
        if key not in allowed:
            raise Invalid(f"unknown field {key!r}")
    for key in required:
        if key not in value:
            raise Invalid(f"missing field {key!r}")
    return value


def integer(value, lo=None, hi=None, name="value"):
    if type(value) is not int:
        raise Invalid(f"{name} must be an integer")
    if lo is not None and value < lo:
        raise Invalid(f"{name} out of range")
    if hi is not None and value > hi:
        raise Invalid(f"{name} out of range")
    return value


def day(value):
    return integer(value, 0, None, "day")


def string(value, name="value"):
    if not isinstance(value, str):
        raise Invalid(f"{name} must be a string")
    return value


def nonempty(value, name="value"):
    string(value, name)
    if not value:
        raise Invalid(f"{name} must be non-empty")
    return value


def ident(value, name="id"):
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise Invalid(f"{name} is not a valid id")
    return value


def is_ident(value):
    return isinstance(value, str) and ID_RE.fullmatch(value) is not None


def package(value):
    if not isinstance(value, str) or not PACKAGE_RE.fullmatch(value):
        raise Invalid("invalid package name")
    return value


def version(value):
    """Return the version as a tuple of three ints."""
    if not isinstance(value, str):
        raise Invalid("version must be a string")
    m = VERSION_RE.fullmatch(value)
    if not m:
        raise Invalid("invalid version")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def windows(value):
    if not isinstance(value, list) or not value:
        raise Invalid("windows must be a non-empty list")
    seen = set()
    for w in value:
        integer(w, 0, 6, "window")
        if w in seen:
            raise Invalid("windows must be distinct")
        seen.add(w)
    return value


def criticality(value):
    return integer(value, 1, 5, "criticality")


def ranges(value):
    """Return list of (introduced tuple|None, fixed tuple|None)."""
    if not isinstance(value, list) or not 1 <= len(value) <= 10:
        raise Invalid("ranges must hold 1 to 10 ranges")
    out = []
    for r in value:
        obj(r, ("introduced", "fixed"))
        intro = None if r["introduced"] is None else version(r["introduced"])
        fixed = None if r["fixed"] is None else version(r["fixed"])
        if intro is not None and fixed is not None and not intro < fixed:
            raise Invalid("introduced must be older than fixed")
        out.append((intro, fixed))
    return out


def vstr(v):
    return f"{v[0]}.{v[1]}.{v[2]}"
