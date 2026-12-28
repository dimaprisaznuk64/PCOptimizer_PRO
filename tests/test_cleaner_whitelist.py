from __future__ import annotations

import json
import os
from pathlib import Path

from app.cleaner import CleanerWhitelist


def test_default_store_uses_data_root() -> None:
    root = Path(os.environ["PCOPTIMIZER_DATA"])

    whitelist = CleanerWhitelist()

    assert whitelist.store == root / "cleaner_whitelist.json"


def test_add_remove_persists_atomically(tmp_path) -> None:
    store = tmp_path / "whitelist.json"
    whitelist = CleanerWhitelist(store)

    assert whitelist.add("keep.bin") is True
    assert whitelist.add("keep.bin") is False
    assert json.loads(store.read_text(encoding="utf-8"))["patterns"] == [
        os.path.normcase(os.path.normpath("keep.bin"))
    ]
    assert not store.with_name("whitelist.json.tmp").exists()
    assert CleanerWhitelist(store).patterns == whitelist.patterns

    reloaded = CleanerWhitelist(store)
    assert reloaded.remove("keep.bin") is True
    assert reloaded.remove("keep.bin") is False
    assert reloaded.patterns == ()


def test_is_excluded_normalizes_paths_and_fnmatch(tmp_path) -> None:
    root = tmp_path / "Cache"
    nested = root / "nested"
    nested.mkdir(parents=True)
    whitelist = CleanerWhitelist(tmp_path / "whitelist.json")
    whitelist.add(str(root / "exact.bin"))
    whitelist.add(str(root / "skip_*.tmp"))
    whitelist.add("blocked.log")
    whitelist.add(str(nested))

    assert whitelist.is_excluded(root / "exact.bin")
    assert whitelist.is_excluded(str(nested).replace(os.sep, "/"))
    assert whitelist.is_excluded(root / "skip_12.tmp")
    assert whitelist.is_excluded(tmp_path / "blocked.log")
    assert whitelist.is_excluded(nested / "any.bin")
    assert not whitelist.is_excluded(root / "other.bin")


def test_corrupt_store_starts_empty_and_reports_error(tmp_path) -> None:
    store = tmp_path / "whitelist.json"
    store.write_text("{not-json", encoding="utf-8")

    whitelist = CleanerWhitelist(store)

    assert whitelist.patterns == ()
    assert whitelist.load_error and "corrupt" in whitelist.load_error
    assert not store.exists()
    quarantined = list(tmp_path.glob("whitelist.json.corrupt-*"))
    assert len(quarantined) == 1
    assert quarantined[0].read_text(encoding="utf-8") == "{not-json"


def test_corrupt_quarantine_keeps_cleaning_blocked_after_restart(tmp_path) -> None:
    store = tmp_path / "whitelist.json"
    store.write_text("{not-json", encoding="utf-8")
    first = CleanerWhitelist(store)
    assert first.load_error and "corrupt" in first.load_error
    marker = tmp_path / "whitelist.json.unavailable"
    assert marker.exists()
    assert len(list(tmp_path.glob("whitelist.json.corrupt-*"))) == 1

    second = CleanerWhitelist(store)
    assert second.patterns == ()
    assert second.load_error and "corrupt" in second.load_error
    assert len(list(tmp_path.glob("whitelist.json.corrupt-*"))) == 1

    assert second.add("keep.bin") is True
    assert second.load_error is None
    assert not marker.exists()
    assert CleanerWhitelist(store).load_error is None


def test_quarantine_keeps_store_when_marker_cannot_be_written(tmp_path) -> None:
    store = tmp_path / "whitelist.json"
    store.write_text("{not-json", encoding="utf-8")
    (tmp_path / "whitelist.json.unavailable").mkdir()

    whitelist = CleanerWhitelist(store)

    assert whitelist.load_error and "corrupt" in whitelist.load_error
    assert store.exists()
    assert not list(tmp_path.glob("whitelist.json.corrupt-*"))
    assert CleanerWhitelist(store).load_error


def test_valid_store_clears_stale_unavailable_marker(tmp_path) -> None:
    store = tmp_path / "whitelist.json"
    marker = tmp_path / "whitelist.json.unavailable"
    marker.write_text('{"quarantined": "whitelist.json.corrupt-old"}', encoding="utf-8")

    whitelist = CleanerWhitelist(store)
    assert whitelist.load_error and "corrupt" in whitelist.load_error
    assert marker.exists()

    store.write_text('{"patterns": []}', encoding="utf-8")
    restored = CleanerWhitelist(store)
    assert restored.load_error is None
    assert not marker.exists()


def test_invalid_format_is_reported_and_recoverable(tmp_path) -> None:
    store = tmp_path / "whitelist.json"
    store.write_text('{"patterns": "keep.bin"}', encoding="utf-8")

    whitelist = CleanerWhitelist(store)
    assert whitelist.load_error and "invalid format" in whitelist.load_error

    assert whitelist.add("keep.bin") is True
    assert whitelist.load_error is None
    assert CleanerWhitelist(store).patterns == whitelist.patterns


def test_quarantine_names_are_unique_within_same_second(tmp_path) -> None:
    store = tmp_path / "whitelist.json"
    first = CleanerWhitelist(store)
    store.write_text("{not-json", encoding="utf-8")
    quarantined = first._quarantine()
    assert quarantined

    second = CleanerWhitelist(store)
    store.write_text("{not-json", encoding="utf-8")
    quarantined2 = second._quarantine()
    assert quarantined2 and quarantined2 != quarantined


def test_unavailable_marker_rejects_traversal_in_quarantined_name(tmp_path) -> None:
    store = tmp_path / "whitelist.json"
    marker = tmp_path / "whitelist.json.unavailable"
    marker.write_text(
        json.dumps({"quarantined": "../../outside.json"}),
        encoding="utf-8",
    )
    whitelist = CleanerWhitelist(store)
    assert whitelist.load_error and "corrupt" in whitelist.load_error
    assert "outside.json" not in whitelist.load_error
