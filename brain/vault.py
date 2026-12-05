"""Obsidian vault: plain Markdown file operations, no AI.

All paths are resolved inside the vault root; writes are guarded by one lock
because tool calls (SDK thread pool) and phone events (HTTP thread) can arrive
at the same time.
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

DAILY_SECTIONS = ("Log", "Phone", "Briefings")
_PHONE_LINE = re.compile(r"^- \d{2}:\d{2} Opened (.+?)\s*$")
_COMMITMENT_ID = re.compile(r"\^c(\d+)\s*$")
_COMMITMENT_LINE = re.compile(
    r"^- \[(?P<mark>[ xX])\] (?P<text>.*?)(?: \(due (?P<due>\d{4}-\d{2}-\d{2})\))? \^(?P<id>c\d+)\s*$"
)
_SNIPPET_MAX = 160
TRUNCATED = "\n…(truncated)"


@dataclass
class Commitment:
    id: str
    text: str
    due: str
    done: bool


@dataclass
class SearchHit:
    path: str
    snippet: str
    score: int


class VaultPathError(ValueError):
    """A path is absolute or resolves outside the vault."""


class Vault:
    def __init__(self, root: Path):
        self.root = Path(root)
        self._lock = threading.RLock()

    # ---- paths -----------------------------------------------------------

    def resolve(self, rel: str) -> Path:
        """Resolve `rel` inside the vault; refuse absolute paths and escapes."""
        if not isinstance(rel, str) or not rel.strip():
            raise VaultPathError("empty path")
        if Path(rel).is_absolute() or rel.startswith(("/", "\\", "~")):
            raise VaultPathError(f"path must be relative to the vault: {rel}")
        root = self.root.resolve()
        full = (root / rel).resolve()
        if not full.is_relative_to(root):
            raise VaultPathError(f"path escapes the vault: {rel}")
        return full

    def daily_path(self, d: date) -> Path:
        return self.root / "Daily" / f"{d.isoformat()}.md"

    # ---- daily notes -----------------------------------------------------

    @staticmethod
    def _template(d: date) -> str:
        head = f"# {d.strftime('%A')} {d.isoformat()}\n"
        return head + "".join(f"\n## {s}\n" for s in DAILY_SECTIONS)

    def ensure_daily(self, d: date) -> Path:
        """Create the daily note from the template if it is missing."""
        with self._lock:
            path = self.daily_path(d)
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(self._template(d), encoding="utf-8")
            return path

    def read_daily(self, d: date) -> str | None:
        path = self.daily_path(d)
        if not path.exists():
            return None
        return path.read_text(encoding="utf-8")

    def append_to_section(self, d: date, section: str, line: str) -> None:
        """Append `line` as the last line of `## {section}`.

        Recreates the section at the end of the file if it was deleted by hand.
        """
        with self._lock:
            path = self.ensure_daily(d)
            lines = path.read_text(encoding="utf-8").splitlines()
            heading = f"## {section}"
            start = next((i for i, ln in enumerate(lines) if ln.strip() == heading), None)
            if start is None:
                while lines and not lines[-1].strip():
                    lines.pop()
                lines += ["", heading, line]
            else:
                end = next(
                    (i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
                    len(lines),
                )
                insert_at = end
                while insert_at > start + 1 and not lines[insert_at - 1].strip():
                    insert_at -= 1
                lines.insert(insert_at, line)
                # keep a blank line before the next heading
                nxt = insert_at + 1
                if nxt < len(lines) and lines[nxt].startswith("## "):
                    lines.insert(nxt, "")
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def log(self, text: str, now: datetime) -> None:
        self.append_to_section(now.date(), "Log", f"- {now:%H:%M} {text}")

    def log_briefing(self, text: str, now: datetime) -> None:
        self.append_to_section(now.date(), "Briefings", f"- {now:%H:%M} {text}")

    def log_phone(self, app: str, now: datetime) -> int:
        """Log `Opened {app}`; return that app's open count today after logging."""
        with self._lock:
            self.append_to_section(now.date(), "Phone", f"- {now:%H:%M} Opened {app}")
            return self.phone_opens(now.date(), app)

    def phone_opens(self, d: date, app: str | None = None) -> int:
        if app is None:
            return sum(self.phone_counts(d).values())
        want = app.strip().casefold()
        return sum(n for name, n in self.phone_counts(d).items() if name.casefold() == want)

    def phone_counts(self, d: date) -> dict[str, int]:
        """App -> opens logged under `## Phone` on day `d`, in first-open order."""
        text = self.read_daily(d)
        counts: dict[str, int] = {}
        if text is None:
            return counts
        in_phone = False
        for ln in text.splitlines():
            if ln.startswith("## "):
                in_phone = ln.strip() == "## Phone"
                continue
            m = _PHONE_LINE.match(ln) if in_phone else None
            if m:
                counts[m.group(1)] = counts.get(m.group(1), 0) + 1
        return counts

    # ---- commitments -----------------------------------------------------

    @property
    def commitments_path(self) -> Path:
        return self.root / "Commitments.md"

    def _append_line(self, path: Path, line: str, header: str) -> None:
        """Append one line, creating the file with `header` if missing. Caller holds the lock."""
        if path.exists():
            text = path.read_text(encoding="utf-8")
            if text and not text.endswith("\n"):
                text += "\n"
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            text = header + "\n"
        path.write_text(text + line + "\n", encoding="utf-8")

    def add_commitment(self, text: str, due: date) -> str:
        """Append `- [ ] {text} (due YYYY-MM-DD) ^c{n}`; return `c{n}`."""
        text = " ".join(text.split())
        with self._lock:
            path = self.commitments_path
            existing = path.read_text(encoding="utf-8") if path.exists() else ""
            ids = [int(m.group(1)) for ln in existing.splitlines() if (m := _COMMITMENT_ID.search(ln))]
            cid = f"c{max(ids, default=0) + 1}"
            self._append_line(path, f"- [ ] {text} (due {due.isoformat()}) ^{cid}", "# Commitments")
            return cid

    def _parse_commitments(self) -> list[Commitment]:
        path = self.commitments_path
        if not path.exists():
            return []
        found = []
        for ln in path.read_text(encoding="utf-8").splitlines():
            m = _COMMITMENT_LINE.match(ln)
            if m:
                found.append(Commitment(m["id"], m["text"], m["due"] or "", m["mark"] != " "))
        return found

    def open_commitments(self) -> list[Commitment]:
        return [c for c in self._parse_commitments() if not c.done]

    def complete_commitment(self, cid: str) -> bool:
        """Tick the line for `cid`; False if not found or already done."""
        cid = cid.strip()
        with self._lock:
            path = self.commitments_path
            if not path.exists():
                return False
            lines = path.read_text(encoding="utf-8").splitlines()
            for i, ln in enumerate(lines):
                m = _COMMITMENT_LINE.match(ln)
                if m and m["id"] == cid and m["mark"] == " ":
                    lines[i] = "- [x]" + ln[len("- [ ]"):]
                    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    return True
            return False

    def reschedule_commitment(self, cid: str, due: date) -> bool:
        """Set a new due date on the open commitment `cid`; False if not found or already done."""
        cid = cid.strip()
        with self._lock:
            path = self.commitments_path
            if not path.exists():
                return False
            lines = path.read_text(encoding="utf-8").splitlines()
            for i, ln in enumerate(lines):
                m = _COMMITMENT_LINE.match(ln)
                if m and m["id"] == cid and m["mark"] == " ":
                    lines[i] = f"- [ ] {m['text']} (due {due.isoformat()}) ^{cid}"
                    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    return True
            return False

    # ---- profile ---------------------------------------------------------

    @property
    def profile_path(self) -> Path:
        return self.root / "Me.md"

    def read_profile(self) -> str:
        path = self.profile_path
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def append_profile(self, text: str, now: datetime) -> None:
        text = " ".join(text.split())
        with self._lock:
            self._append_line(self.profile_path, f"- {text} (added {now.date().isoformat()})", "# Me")

    # ---- search and read -------------------------------------------------

    def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        """Case-insensitive keyword search; score = occurrences of the query's words."""
        words = set(re.findall(r"\w{3,}", query.lower()))
        if not words:
            return []
        root = self.root.resolve()
        hits = []
        for path in root.rglob("*.md"):
            rel = path.relative_to(root)
            if any(part.startswith(".") for part in rel.parts) or not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            low = text.lower()
            score = sum(low.count(w) for w in words)
            if not score:
                continue
            snippet = next((ln.strip() for ln in text.splitlines() if any(w in ln.lower() for w in words)), "")
            hits.append(SearchHit(rel.as_posix(), snippet[:_SNIPPET_MAX], score))
        hits.sort(key=lambda h: (-h.score, h.path))
        return hits[:limit]

    def read(self, rel: str, max_chars: int = 4000) -> str:
        text = self.resolve(rel).read_text(encoding="utf-8")
        if len(text) > max_chars:
            return text[:max_chars] + TRUNCATED
        return text
