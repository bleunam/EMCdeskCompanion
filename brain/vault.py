"""Obsidian vault: plain Markdown file operations, no AI.

All paths are resolved inside the vault root; writes are guarded by one lock
because tool calls (SDK thread pool) and phone events (HTTP thread) can arrive
at the same time.
"""
from __future__ import annotations

import re
import threading
from datetime import date, datetime
from pathlib import Path

DAILY_SECTIONS = ("Log", "Phone", "Briefings")
_PHONE_LINE = re.compile(r"^- \d{2}:\d{2} Opened (.+?)\s*$")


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

    def log_phone(self, app: str, now: datetime) -> int:
        """Log `Opened {app}`; return that app's open count today after logging."""
        with self._lock:
            self.append_to_section(now.date(), "Phone", f"- {now:%H:%M} Opened {app}")
            return self.phone_opens(now.date(), app)

    def phone_opens(self, d: date, app: str | None = None) -> int:
        text = self.read_daily(d)
        if text is None:
            return 0
        in_phone = False
        count = 0
        for ln in text.splitlines():
            if ln.startswith("## "):
                in_phone = ln.strip() == "## Phone"
                continue
            if not in_phone:
                continue
            m = _PHONE_LINE.match(ln)
            if m and (app is None or m.group(1).casefold() == app.strip().casefold()):
                count += 1
        return count
