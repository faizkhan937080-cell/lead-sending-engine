"""Fake IMAP server: just the imaplib calls the watcher uses (select, uid SEARCH/FETCH, append, response)."""
import re


class FakeImap:
    """Acts as factory AND connection. folders: {name: [(uid, raw_bytes, labels_tuple)]}."""

    def __init__(self, folders=None, validity=1):
        self.folders = {k: list(v) for k, v in (folders or {}).items()}
        self.validity, self.cur, self.fetches, self.appended, self.logged_in = validity, None, [], [], 0
        self.max_body = []

    def __call__(self, host, port, timeout=None):
        return self

    def add(self, folder, uid, raw, labels=()):
        self.folders.setdefault(folder, []).append((uid, raw, tuple(labels)))

    def login(self, user, password):
        self.logged_in += 1
        return "OK", [b"ok"]

    def logout(self):
        return "BYE", []

    def select(self, mailbox, readonly=False):
        name = mailbox.strip('"')
        if name not in self.folders:
            return "NO", [b"no such folder"]
        self.cur = name
        return "OK", [str(len(self.folders[name])).encode()]

    def response(self, code):
        return code, [str(self.validity).encode()]

    def _msgs(self):
        return self.folders[self.cur]

    def uid(self, cmd, *args):
        if cmd == "COPY":
            return self._copy(int(args[0]), args[1].strip('"'))
        if cmd == "STORE":
            if "Deleted" in args[-1]:
                self.deleted = getattr(self, "deleted", set()) | {(self.cur, int(args[0]))}
            else:
                self.flags = getattr(self, "flags", {})
                self.flags.setdefault((self.cur, int(args[0])), set()).update(re.findall(r"\\(\w+)", args[-1]))
            return "OK", [b""]
        return self._search(*args) if cmd == "SEARCH" else self._fetch(*args)

    def _copy(self, uid, folder):
        raw, labels = next((r, lab) for u, r, lab in self._msgs() if u == uid)
        self.add(folder, max([u for u, _, _ in self.folders.get(folder, [])] + [0]) + 1, raw, labels)
        return "OK", [b""]

    def expunge(self):
        gone = getattr(self, "deleted", set())
        self.folders[self.cur] = [m for m in self._msgs() if (self.cur, m[0]) not in gone]
        self.deleted = set()
        return "OK", [b""]

    def _search(self, _charset, criteria):
        uids = [m[0] for m in self._msgs()]
        if criteria.startswith("UID "):
            low = int(criteria.split()[1].split(":")[0])
            hit = [u for u in uids if u >= low] or uids[-1:]
        elif criteria.startswith("HEADER "):
            name, value = re.match(r'HEADER (\S+) "(.*)"', criteria).groups()
            hit = [u for u, raw, _ in self._msgs() if f"{name.lower()}: {value.lower()}" in raw.decode("utf-8", "replace").lower()]
        else:
            hit = uids
        return "OK", [" ".join(map(str, hit)).encode()]

    def _fetch(self, uid, items):
        uid = int(uid)
        raw, labels = next((r, lab) for u, r, lab in self._msgs() if u == uid)
        self.fetches.append((self.cur, uid, "HEADER" if "HEADER" in items else "BODY"))
        meta = f"{uid} (UID {uid}".encode()
        if labels and "X-GM-LABELS" in items:
            meta += b" X-GM-LABELS (" + " ".join(f'"{x}"' for x in labels).encode() + b")"
        if "HEADER.FIELDS" in items:
            return "OK", [(meta + b" BODY[HEADER.FIELDS] {1}", raw.split(b"\n\n", 1)[0] + b"\r\n\r\n"), b")"]
        limit = int(re.search(r"<0\.(\d+)>", items).group(1))
        self.max_body.append(limit)
        return "OK", [(meta + b" BODY[]<0> {1}", raw[:limit]), b")"]

    def append(self, mailbox, flags, date, raw):
        self.appended.append((mailbox.strip('"'), flags, raw))
        return "OK", [f"[APPENDUID 1 {len(self.appended) + 100}] Append completed".encode()]
