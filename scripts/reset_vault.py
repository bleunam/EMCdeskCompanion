"""Reset the demo vault: copy vault_seed/ over VAULT_PATH, shifted to today.

Usage:
    python scripts/reset_vault.py                 # asks y/N, then resets VAULT_PATH from .env
    python scripts/reset_vault.py --yes           # no question (before a rehearsal or the demo)
    python scripts/reset_vault.py --as-of 2026-12-06 --vault /tmp/vault

Everything in the target except `.obsidian/` (Obsidian's settings) is deleted,
then the seed is copied in. The seed is written as if the demo day were
SEED_TODAY; every YYYY-MM-DD date (in file names and in note text) is shifted
by (as-of - SEED_TODAY), and "# Weekday YYYY-MM-DD" headings get the right
weekday, so the history always ends yesterday and today starts empty.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED_DIR = ROOT / "vault_seed"
SEED_TODAY = date(2026, 12, 5)  # the demo day the seed notes were written for
KEEP = {".obsidian"}

_DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_DAILY_HEADING = re.compile(
    r"^# (?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) (\d{4}-\d{2}-\d{2})$", re.M
)


def shift_dates(text: str, shift: timedelta) -> str:
    def move(m: re.Match) -> str:
        try:
            return (date.fromisoformat(m.group(1)) + shift).isoformat()
        except ValueError:
            return m.group(1)

    text = _DATE.sub(move, text)
    return _DAILY_HEADING.sub(lambda m: f"# {date.fromisoformat(m.group(1)):%A} {m.group(1)}", text)


def check_target(target: Path) -> Path:
    """Refuse targets where a wipe would hurt: /, home, the repo or anything inside it."""
    t = Path(target).expanduser().resolve()
    home = Path.home().resolve()
    if t == Path(t.anchor) or t == home or t in home.parents:
        raise ValueError(f"refusing to reset {t}: too broad")
    if t == ROOT or t.is_relative_to(ROOT) or ROOT.is_relative_to(t):
        raise ValueError(f"refusing to reset {t}: it overlaps the repository")
    if (t / ".git").exists():
        raise ValueError(f"refusing to reset {t}: it is a git repository")
    return t


def to_delete(target: Path) -> list[Path]:
    if not target.exists():
        return []
    return sorted(p for p in target.iterdir() if p.name not in KEEP)


def reset(seed: Path, target: Path, as_of: date) -> list[Path]:
    """Wipe `target` (except .obsidian/) and copy `seed` into it, dates shifted to `as_of`."""
    target = check_target(target)
    shift = as_of - SEED_TODAY
    target.mkdir(parents=True, exist_ok=True)
    for p in to_delete(target):
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p)
        else:
            p.unlink()

    written = []
    for src in sorted(seed.rglob("*")):
        rel = src.relative_to(seed)
        if src.is_dir() or any(part.startswith(".") for part in rel.parts):
            continue
        dest = target / shift_dates(rel.as_posix(), shift)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix == ".md":
            dest.write_text(shift_dates(src.read_text(encoding="utf-8"), shift), encoding="utf-8")
        else:
            shutil.copy2(src, dest)
        written.append(dest)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reset the demo vault from vault_seed/.")
    parser.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    parser.add_argument("--vault", help="target folder (default: VAULT_PATH from .env)")
    parser.add_argument("--as-of", type=date.fromisoformat, default=None, help="demo day, YYYY-MM-DD (default: today)")
    args = parser.parse_args(argv)

    raw = args.vault
    if raw is None:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
        raw = os.environ.get("VAULT_PATH", "").strip()
    if not raw or "<you>" in raw:
        print("Set VAULT_PATH in .env (or pass --vault) first.", file=sys.stderr)
        return 2

    as_of = args.as_of or date.today()
    try:
        target = check_target(Path(raw))
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2

    doomed = to_delete(target)
    print(f"Target vault: {raw}")
    print(f"Demo day:     {as_of.isoformat()} (seed history ends {(as_of - timedelta(days=1)).isoformat()})")
    print(f"Will delete {len(doomed)} item(s) there (keeping .obsidian/): {', '.join(p.name for p in doomed) or 'none'}")
    if not args.yes and input("Reset this vault? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Aborted, nothing changed.")
        return 1

    written = reset(SEED_DIR, target, as_of)
    print(f"Reset done: {len(written)} notes written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
