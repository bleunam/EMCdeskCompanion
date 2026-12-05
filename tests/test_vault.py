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


# ---- Task A2: commitments, profile, search, read ---------------------------

from brain.vault import Commitment, SearchHit  # noqa: E402

DUE = date(2026, 12, 6)


def test_add_commitment_ids_increment(vault):
    assert vault.add_commitment("Order servo", DUE) == "c1"
    assert vault.add_commitment("Call Thomas", DUE) == "c2"
    lines = (vault.root / "Commitments.md").read_text().splitlines()
    assert "- [ ] Order servo (due 2026-12-06) ^c1" in lines


def test_add_commitment_creates_file(vault):
    vault.add_commitment("Order servo", DUE)
    assert (vault.root / "Commitments.md").read_text().startswith("# Commitments\n")


def test_add_commitment_id_is_max_plus_one_even_with_gaps(vault):
    (vault.root / "Commitments.md").write_text(
        "# Commitments\n- [x] Old (due 2026-12-01) ^c7\n- [ ] Other (due 2026-12-02) ^c3", encoding="utf-8"
    )
    assert vault.add_commitment("New", DUE) == "c8"
    assert vault.open_commitments()[-1] == Commitment("c8", "New", "2026-12-06", False)


def test_add_commitment_flattens_newlines(vault):
    vault.add_commitment("line one\nline two", DUE)
    assert len(vault.open_commitments()) == 1


def test_complete_commitment(vault):
    vault.add_commitment("Order servo", DUE)
    vault.add_commitment("Call Thomas", DUE)
    assert vault.complete_commitment("c1") is True
    text = (vault.root / "Commitments.md").read_text()
    assert "- [x] Order servo (due 2026-12-06) ^c1" in text.splitlines()
    assert [c.id for c in vault.open_commitments()] == ["c2"]
    assert vault.complete_commitment("c1") is False
    assert vault.complete_commitment("c99") is False


def test_complete_commitment_does_not_match_id_prefix(vault):
    for i in range(10):
        vault.add_commitment(f"task {i}", DUE)
    assert vault.complete_commitment("c1") is True
    open_ids = [c.id for c in vault.open_commitments()]
    assert "c10" in open_ids and "c1" not in open_ids


def test_commitments_file_missing_is_empty(vault):
    assert vault.open_commitments() == []
    assert vault.complete_commitment("c1") is False


def test_open_commitments_parses_fields(vault):
    vault.add_commitment("Order servo", DUE)
    assert vault.open_commitments() == [Commitment("c1", "Order servo", "2026-12-06", False)]


def test_profile_missing_is_empty_and_append_creates(vault):
    assert vault.read_profile() == ""
    vault.append_profile("Wants to go to the gym 3x a week", NOW)
    assert "- Wants to go to the gym 3x a week (added 2026-12-05)" in vault.read_profile().splitlines()


def test_profile_append_keeps_existing_content(vault):
    (vault.root / "Me.md").write_text("# Me\n- goal: ship", encoding="utf-8")
    vault.append_profile("less TikTok", NOW)
    assert vault.read_profile().splitlines() == ["# Me", "- goal: ship", "- less TikTok (added 2026-12-05)"]


def test_search_ranks_by_occurrences(vault):
    (vault.root / "A.md").write_text("servo one\nthe servo is weak\nservo again", encoding="utf-8")
    (vault.root / "B.md").write_text("ordered a servo", encoding="utf-8")
    (vault.root / ".obsidian").mkdir()
    (vault.root / ".obsidian" / "x.md").write_text("servo servo servo servo", encoding="utf-8")
    hits = vault.search("Servo")
    assert [h.path for h in hits] == ["A.md", "B.md"]
    assert hits[0].score == 3 and hits[1].score == 1
    assert hits[0].snippet == "servo one"
    assert all(isinstance(h, SearchHit) for h in hits)
    assert vault.search("") == []
    assert vault.search("ab") == []
    assert vault.search("zzzzz") == []


def test_search_uses_relative_paths_and_limit_and_long_snippet(vault):
    (vault.root / "Daily").mkdir()
    (vault.root / "Daily" / "d.md").write_text("thomas " + "x" * 400, encoding="utf-8")
    for i in range(6):
        (vault.root / f"n{i}.md").write_text("thomas", encoding="utf-8")
    hits = vault.search("thomas", limit=5)
    assert len(hits) == 5
    assert hits[0].path == "Daily/d.md" and len(hits[0].snippet) <= 160


def test_read_truncates_and_refuses_escape(vault):
    (vault.root / "big.md").write_text("a" * 5000, encoding="utf-8")
    out = vault.read("big.md")
    assert out.endswith("…(truncated)") and len(out) < 4100
    assert vault.read("big.md", max_chars=10000) == "a" * 5000
    with pytest.raises(VaultPathError):
        vault.read("../x")


def test_reschedule_commitment_keeps_id_and_text(vault):
    from datetime import date
    vault.add_commitment("Order servo", date(2026, 12, 6))
    assert vault.reschedule_commitment("c1", date(2026, 12, 7))
    assert vault.commitments_path.read_text(encoding="utf-8").splitlines()[-1] == "- [ ] Order servo (due 2026-12-07) ^c1"
    assert not vault.reschedule_commitment("c2", date(2026, 12, 7))
