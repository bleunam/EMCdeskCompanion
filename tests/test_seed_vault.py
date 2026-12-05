"""vault_seed/ must be readable by brain.vault, and reset_vault must copy it safely."""
import importlib.util
from datetime import date
from pathlib import Path

import pytest

from brain.vault import Vault

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "vault_seed"

spec = importlib.util.spec_from_file_location("reset_vault", ROOT / "scripts" / "reset_vault.py")
reset_vault = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reset_vault)

SEED_TODAY = reset_vault.SEED_TODAY
DEMO_DAY = date(2027, 1, 13)  # a Wednesday, far from the seed dates


@pytest.fixture
def seed():
    return Vault(SEED)


def test_seed_profile_has_goals(seed):
    profile = seed.read_profile().lower()
    assert "robot" in profile and "gym" in profile and "instagram" in profile


def test_seed_commitments_two_done_two_open_one_overdue(seed):
    text = (SEED / "Commitments.md").read_text()
    assert text.startswith("# Commitments\n")
    assert text.count("- [x] ") == 2
    open_ = seed.open_commitments()
    assert len(open_) == 2
    assert sum(date.fromisoformat(c.due) < SEED_TODAY for c in open_) == 1


def test_seed_has_three_days_before_demo_day_with_instagram(seed):
    days = sorted(p.stem for p in (SEED / "Daily").glob("*.md"))
    assert len(days) == 3
    assert all(date.fromisoformat(d) < SEED_TODAY for d in days)
    for d in days:
        day = date.fromisoformat(d)
        text = seed.read_daily(day)
        assert text.startswith(f"# {day:%A} {day.isoformat()}\n")
        for section in ("## Log", "## Phone", "## Briefings"):
            assert section in text
        assert seed.phone_opens(day, "Instagram") >= 1
    assert seed.read_daily(SEED_TODAY) is None  # demo day starts empty


def test_seed_notes_link_to_each_other():
    linked = [p for p in SEED.rglob("*.md") if "[[" in p.read_text()]
    assert len(linked) >= 3


def test_reset_shifts_dates_and_weekdays(tmp_path):
    reset_vault.reset(SEED, tmp_path, as_of=DEMO_DAY)
    v = Vault(tmp_path)
    days = sorted(p.stem for p in (tmp_path / "Daily").glob("*.md"))
    shift = DEMO_DAY - SEED_TODAY
    expected = sorted((date.fromisoformat(p.stem) + shift).isoformat() for p in (SEED / "Daily").glob("*.md"))
    assert days == expected
    yesterday = date.fromisoformat(days[-1])
    assert v.read_daily(yesterday).startswith(f"# {yesterday:%A} {yesterday.isoformat()}\n")
    assert sum(date.fromisoformat(c.due) < DEMO_DAY for c in v.open_commitments()) == 1
    assert v.phone_opens(yesterday, "Instagram") >= 1


def test_reset_keeps_obsidian_and_removes_old_notes(tmp_path):
    (tmp_path / ".obsidian").mkdir()
    (tmp_path / ".obsidian" / "app.json").write_text("{}")
    (tmp_path / "Daily").mkdir()
    (tmp_path / "Daily" / "1999-01-01.md").write_text("old")
    (tmp_path / "Scratch.md").write_text("old")
    reset_vault.reset(SEED, tmp_path, as_of=DEMO_DAY)
    assert (tmp_path / ".obsidian" / "app.json").read_text() == "{}"
    assert not (tmp_path / "Scratch.md").exists()
    assert not (tmp_path / "Daily" / "1999-01-01.md").exists()
    assert (tmp_path / "Me.md").exists() and (tmp_path / "Commitments.md").exists()


def test_reset_creates_missing_target(tmp_path):
    target = tmp_path / "new" / "vault"
    reset_vault.reset(SEED, target, as_of=SEED_TODAY)
    assert (target / "Me.md").read_text() == (SEED / "Me.md").read_text()


@pytest.mark.parametrize("bad", [Path("/"), Path.home(), ROOT, SEED])
def test_reset_refuses_dangerous_targets(bad):
    with pytest.raises(ValueError):
        reset_vault.check_target(bad)


def test_main_asks_and_aborts_without_yes(tmp_path, monkeypatch, capsys):
    (tmp_path / "Keep.md").write_text("mine")
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")
    assert reset_vault.main(["--vault", str(tmp_path)]) == 1
    assert (tmp_path / "Keep.md").exists()
    assert str(tmp_path) in capsys.readouterr().out


def test_main_yes_skips_prompt(tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt="": pytest.fail("asked"))
    assert reset_vault.main(["--vault", str(tmp_path), "--yes", "--as-of", DEMO_DAY.isoformat()]) == 0
    assert (tmp_path / "Commitments.md").exists()
