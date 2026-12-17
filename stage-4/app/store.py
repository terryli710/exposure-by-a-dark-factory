"""Durable append-only log (spec §2 restart, §12 retries, §13 transfer).

The log is a file of JSON lines. Line 1 is the base (a validated reset body);
every later line is one remembered request. A line is fsynced before the
response that it produced is sent. A torn last line (kill during write) was never
answered and is dropped at start.
"""
import hashlib
import hmac
import json
import os

EXPORT_FORMAT = "exposure-export-4"
_SECRET = b"exposure-s4-log"
# Documents exported by the stage-1, 2 and 3 services (accepted folders stage-1/ to
# stage-3/): same layout, each with its own format name and digest key. On import their
# request lines are marked LEGACY with the stage that answered them (1, 2 or 3), unless
# the document already marks a line as answered by an earlier stage.
EARLIER_FORMATS = {"exposure-export-1": (b"exposure-s1-log", 1),
                   "exposure-export-2": (b"exposure-s2-log", 2),
                   "exposure-export-3": (b"exposure-s3-log", 3)}
LEGACY = "l"


def dumps(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True)


class Log:
    def __init__(self, directory):
        self.dir = directory
        os.makedirs(directory, exist_ok=True)
        self.path = os.path.join(directory, "log.jsonl")
        self.lines = []
        self.fd = None
        self.mac = None

    # ---- reading ---------------------------------------------------------------
    def load(self):
        """Return the list of stored lines (strings), dropping a torn tail."""
        if not os.path.exists(self.path):
            return None
        with open(self.path, "rb") as f:
            data = f.read()
        lines = []
        good_end = 0
        pos = 0
        while pos < len(data):
            nl = data.find(b"\n", pos)
            if nl < 0:
                break
            raw = data[pos:nl]
            try:
                json.loads(raw)
            except ValueError:
                break
            lines.append(raw.decode("ascii"))
            pos = nl + 1
            good_end = pos
        if good_end != len(data):
            with open(self.path, "r+b") as f:
                f.truncate(good_end)
                f.flush()
                os.fsync(f.fileno())
        return lines

    # ---- writing ---------------------------------------------------------------
    def open_existing(self, lines):
        self.lines = list(lines)
        self.mac = hmac.new(_SECRET, digestmod=hashlib.sha256)
        for line in self.lines:
            self.mac.update(line.encode("ascii") + b"\n")
        self.fd = os.open(self.path, os.O_WRONLY | os.O_APPEND)

    def replace(self, lines):
        """Atomically replace the whole log with the given lines."""
        tmp = self.path + ".tmp"
        with open(tmp, "wb") as f:
            for line in lines:
                f.write(line.encode("ascii") + b"\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)
        dfd = os.open(self.dir, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
        if self.fd is not None:
            os.close(self.fd)
        self.open_existing(lines)

    def append(self, line):
        data = line.encode("ascii") + b"\n"
        written = 0
        while written < len(data):
            written += os.write(self.fd, data[written:])
        os.fsync(self.fd)
        self.lines.append(line)
        self.mac.update(data)

    # ---- transfer --------------------------------------------------------------
    def export_text(self):
        return ('{"format":"' + EXPORT_FORMAT + '","digest":"' + self.mac.hexdigest()
                + '","lines":' + json.dumps(self.lines) + "}")


def _digest_ok(lines, secret, digest):
    mac = hmac.new(secret, digestmod=hashlib.sha256)
    for line in lines:
        if not isinstance(line, str) or "\n" in line:
            return False
        try:
            mac.update(line.encode("ascii") + b"\n")
        except UnicodeEncodeError:
            return False
    return hmac.compare_digest(mac.hexdigest(), digest)


def verify_export(doc):
    """Return (log lines, stage level) of a document this service (level 0) or the
    stage-1, 2 or 3 service exported, else None. Request lines of earlier stages come
    back marked LEGACY with the stage that answered them."""
    if not isinstance(doc, dict) or set(doc) != {"format", "digest", "lines"}:
        return None
    fmt, digest, lines = doc["format"], doc["digest"], doc["lines"]
    if not isinstance(fmt, str) or not isinstance(digest, str):
        return None
    if not isinstance(lines, list) or not lines:
        return None
    if fmt == EXPORT_FORMAT:
        return (lines, 0) if _digest_ok(lines, _SECRET, digest) else None
    if fmt not in EARLIER_FORMATS:
        return None
    secret, level = EARLIER_FORMATS[fmt]
    if not _digest_ok(lines, secret, digest):
        return None
    out = [lines[0]]
    for line in lines[1:]:
        entry = json.loads(line)
        if not isinstance(entry, dict):
            return None
        entry[LEGACY] = entry.get(LEGACY, level)
        out.append(dumps(entry))
    return out, level
