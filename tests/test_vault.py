from datetime import date, datetime

import pytest

from brain.vault import Vault, VaultPathError

NOW = datetime(2026, 12, 5, 9, 12)
TODAY = NOW.date()


@pytest.fixture
def vault(tmp_path):
    return Vault(tmp_path)


def section(text: str, name: str) -> str:
    """Body of `## name` up to the next `## ` heading."""
    parts = text.split(f"## {name}\n", 1)[1]
    return parts.split("\n## ", 1)[0]


def test_log_creates_daily_from_template(vault):
    vault.log("Plan vault tools", NOW)
    text = vault.daily_path(TODAY).read_text()
    assert text.startswith("# Saturday 2026-12-05")
    assert "- 09:12 Plan vault tools" in section(text, "Log")


def test_log_appends_in_order(vault):
    vault.log("first", NOW)
    vault.log("second", datetime(2026, 12, 5, 9, 30))
    text = vault.daily_path(TODAY).read_text()
    assert text.index("- 09:12 first") < text.index("- 09:30 second") < text.index("## Phone")


def test_log_phone_counts_per_app(vault):
    assert vault.log_phone("TikTok", NOW) == 1
    assert vault.log_phone("Instagram", NOW) == 1
    assert vault.log_phone("TikTok", NOW) == 2
    assert vault.phone_opens(TODAY) == 3
    assert vault.phone_opens(TODAY, "TikTok") == 2
    assert vault.phone_opens(TODAY, "Mail") == 0


def test_missing_section_is_recreated(vault):
    vault.log("hello", NOW)
    path = vault.daily_path(TODAY)
    path.write_text(path.read_text().replace("## Phone\n", ""))
    assert vault.log_phone("TikTok", NOW) == 1
    text = path.read_text()
    assert "## Phone" in text
    assert "- 09:12 Opened TikTok" in section(text, "Phone")


def test_resolve_refuses_escape(vault, tmp_path):
    with pytest.raises(VaultPathError):
        vault.resolve("../x.md")
    with pytest.raises(VaultPathError):
        vault.resolve("/etc/passwd")
    with pytest.raises(VaultPathError):
        vault.resolve("Daily/../../x.md")
    inside = vault.resolve("Daily/a.md")
    assert inside.is_relative_to(tmp_path.resolve())


def test_resolve_refuses_symlink_escape(vault, tmp_path):
    outside = tmp_path.parent / "outside_secret"
    outside.mkdir(exist_ok=True)
    (tmp_path / "link").symlink_to(outside)
    with pytest.raises(VaultPathError):
        vault.resolve("link/secret.md")


def test_read_daily_missing_returns_none(vault):
    assert vault.read_daily(TODAY) is None


def test_read_daily_returns_text(vault):
    vault.log("x", NOW)
    assert "- 09:12 x" in vault.read_daily(TODAY)


def test_section_without_trailing_newline_and_blank_lines(vault):
    path = vault.ensure_daily(TODAY)
    path.write_text("# Saturday 2026-12-05\n\n## Log\n- 08:00 a\n\n\n## Phone\n")
    vault.log("b", NOW)
    text = path.read_text()
    assert "- 08:00 a\n- 09:12 b\n" in text
    assert text.index("- 09:12 b") < text.index("## Phone")


def test_section_at_eof_without_newline(vault):
    path = vault.ensure_daily(TODAY)
    path.write_text("# Saturday 2026-12-05\n\n## Log")
    vault.log("b", NOW)
    assert path.read_text().endswith("## Log\n- 09:12 b\n")
