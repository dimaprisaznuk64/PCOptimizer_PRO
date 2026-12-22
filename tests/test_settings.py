from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

import app.settings.service as settings_service
from app.settings import DEFAULTS, SettingsError, SettingsService, data_root


def test_defaults_when_file_missing(tmp_path) -> None:
    svc = SettingsService(tmp_path / "settings.json")
    assert svc.get("sample_interval_ms") == DEFAULTS["sample_interval_ms"]
    assert svc.get("minimize_to_tray") is True
    assert svc.get("log_level") == "INFO"


def test_save_and_reload(tmp_path) -> None:
    path = tmp_path / "settings.json"
    svc = SettingsService(path)
    svc.set("sample_interval_ms", 2000)
    svc.set("minimize_to_tray", False)
    svc.set("log_level", "debug")
    svc.save()

    assert path.exists()
    reloaded = SettingsService(path)
    assert reloaded.get("sample_interval_ms") == 2000
    assert reloaded.get("minimize_to_tray") is False
    assert reloaded.get("log_level") == "DEBUG"


def test_save_is_valid_json(tmp_path) -> None:
    path = tmp_path / "settings.json"
    svc = SettingsService(path)
    svc.set("start_minimized", True)
    svc.save()
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["start_minimized"] is True
    assert set(DEFAULTS) <= set(raw)


def test_unknown_key_raises(tmp_path) -> None:
    svc = SettingsService(tmp_path / "settings.json")
    with pytest.raises(SettingsError):
        svc.get("nope")
    with pytest.raises(SettingsError):
        svc.set("nope", 1)


@pytest.mark.parametrize(
    "key,value",
    [
        ("sample_interval_ms", 100),
        ("sample_interval_ms", 99999),
        ("sample_interval_ms", "fast"),
        ("sample_interval_ms", True),
        ("minimize_to_tray", "yes"),
        ("log_level", "LOUD"),
        (42, "x"),
    ],
)
def test_invalid_values_raise(tmp_path, key, value) -> None:
    svc = SettingsService(tmp_path / "settings.json")
    with pytest.raises(SettingsError):
        svc.set(key, value)


def test_load_ignores_corrupt_json(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{ not json", encoding="utf-8")
    svc = SettingsService(path)
    assert svc.get("log_level") == "INFO"


def test_load_ignores_invalid_utf8(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_bytes(b'{"language":"UA",\xff}')
    svc = SettingsService(path)
    assert svc.get("log_level") == "INFO"
    assert svc.load_error is not None
    assert "UTF-8" in svc.load_error


def test_load_ignores_invalid_entries(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps({"log_level": "LOUD", "sample_interval_ms": 5, "unknown": 1}),
        encoding="utf-8",
    )
    svc = SettingsService(path)
    assert svc.get("log_level") == "INFO"
    assert svc.get("sample_interval_ms") == DEFAULTS["sample_interval_ms"]


def test_legacy_alert_thresholds_are_ignored(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "temp_alert_celsius": 77,
                "temp_alert_cpu": 88,
                "alert_cpu_percent": 99,
                "alert_cooldown_s": 1,
            }
        ),
        encoding="utf-8",
    )
    svc = SettingsService(path)
    assert "temp_alert_cpu" not in svc.data
    assert "alert_cpu_percent" not in svc.data
    assert svc.get("usage_alerts_enabled") is True
    with pytest.raises(SettingsError):
        svc.get("alert_cooldown_s")


def test_reset_restores_defaults(tmp_path) -> None:
    svc = SettingsService(tmp_path / "settings.json")
    svc.set("sample_interval_ms", 5000)
    svc.set("tray_metrics", False)
    assert svc.is_customized()
    svc.reset()
    assert svc.get("sample_interval_ms") == DEFAULTS["sample_interval_ms"]
    assert svc.get("tray_metrics") is True
    assert not svc.is_customized()


def test_data_is_a_copy(tmp_path) -> None:
    svc = SettingsService(tmp_path / "settings.json")
    data = svc.data
    data["log_level"] = "ERROR"
    assert svc.get("log_level") == "INFO"


def test_data_root_env_override_wins(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys.executable", str(tmp_path / "app" / "PCOptimizer_PRO.exe"))
    monkeypatch.delenv("PCOPTIMIZER_DATA", raising=False)
    assert data_root() == tmp_path / "app" / "data"
    target = tmp_path / "custom_data"
    monkeypatch.setenv("PCOPTIMIZER_DATA", str(target))
    assert data_root() == target


def test_data_root_source_default(monkeypatch) -> None:
    monkeypatch.setattr("sys.frozen", False, raising=False)
    monkeypatch.delenv("PCOPTIMIZER_DATA", raising=False)
    expected = Path(data_root.__globals__["__file__"]).resolve().parents[2] / "data"
    assert data_root() == expected


def test_migrate_legacy_localappdata(tmp_path, monkeypatch) -> None:
    legacy = tmp_path / "legacy" / "PCOptimizer_PRO"
    (legacy / "logs").mkdir(parents=True)
    (legacy / "settings.json").write_text(
        json.dumps({"theme": "CYBER", "language": "UA", "log_level": "DEBUG"}),
        encoding="utf-8",
    )
    (legacy / "logs" / "PCOptimizer_PRO.log").write_text("old log line\n", encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))

    root = tmp_path / "new_data"
    monkeypatch.setenv("PCOPTIMIZER_DATA", str(root))

    stored = data_root()
    assert stored == root
    assert (root / "settings.json").exists()
    assert (root / "logs" / "PCOptimizer_PRO.log").exists()
    svc = SettingsService()
    assert svc.get("theme") == "CYBER"


def test_migrate_copies_optimizer_startup_gaming_state(tmp_path, monkeypatch) -> None:
    legacy = tmp_path / "legacy" / "PCOptimizer_PRO"
    legacy.mkdir(parents=True)
    (legacy / "optimizer_backup.json").write_text("{}", encoding="utf-8")
    (legacy / "gaming_custom.json").write_text("[]", encoding="utf-8")
    (legacy / "startup_backup").mkdir()
    (legacy / "startup_backup" / "history.jsonl").write_text("{}\n", encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))

    root = tmp_path / "new_data"
    monkeypatch.setenv("PCOPTIMIZER_DATA", str(root))

    data_root()
    assert (root / "optimizer_backup.json").exists()
    assert (root / "gaming_custom.json").exists()
    assert (root / "startup_backup" / "history.jsonl").exists()


def test_migrate_does_not_overwrite_existing(tmp_path, monkeypatch) -> None:
    legacy = tmp_path / "legacy" / "PCOptimizer_PRO"
    legacy.mkdir(parents=True)
    (legacy / "settings.json").write_text(json.dumps({"theme": "ARCTIC"}), encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))

    root = tmp_path / "new_data"
    root.mkdir(parents=True)
    (root / "settings.json").write_text(json.dumps({"theme": "AUBERGINE"}), encoding="utf-8")
    monkeypatch.setenv("PCOPTIMIZER_DATA", str(root))

    data_root()
    svc = SettingsService()
    assert svc.get("theme") == "AUBERGINE"


def test_corrupt_settings_reports_load_error(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{ not json", encoding="utf-8")
    svc = SettingsService(path)
    # Defaults are still usable, but the problem is surfaced, not swallowed.
    assert svc.get("theme") == DEFAULTS["theme"]
    assert svc.load_error is not None
    assert "corrupt" in svc.load_error


def test_load_error_is_none_for_good_file(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"theme": "ARCTIC"}), encoding="utf-8")
    svc = SettingsService(path)
    assert svc.get("theme") == "ARCTIC"
    assert svc.load_error is None


def test_migration_retries_after_failed_copy(tmp_path, monkeypatch) -> None:
    legacy = tmp_path / "legacy" / "PCOptimizer_PRO"
    legacy.mkdir(parents=True)
    (legacy / "settings.json").write_text(json.dumps({"theme": "CYBER"}), encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    monkeypatch.setenv("PCOPTIMIZER_DATA", str(root))

    real_copy = settings_service._atomic_copy_file

    def fail_copy(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(settings_service, "_atomic_copy_file", fail_copy)
    data_root()
    assert not (root / "settings.json").exists()

    monkeypatch.setattr(settings_service, "_atomic_copy_file", real_copy)
    data_root()
    assert json.loads((root / "settings.json").read_text(encoding="utf-8"))["theme"] == "CYBER"


def test_migration_replaces_non_utf8_destination(tmp_path, monkeypatch) -> None:
    legacy = tmp_path / "legacy" / "PCOptimizer_PRO"
    legacy.mkdir(parents=True)
    (legacy / "settings.json").write_text(json.dumps({"theme": "TITANIUM"}), encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))

    root = tmp_path / "new_data"
    root.mkdir()
    (root / "settings.json").write_bytes(b'{"theme":"CYBER",\xff}')
    monkeypatch.setenv("PCOPTIMIZER_DATA", str(root))

    data_root()
    assert json.loads((root / "settings.json").read_text(encoding="utf-8"))["theme"] == "TITANIUM"
    assert list(root.glob("settings.json.corrupt-*"))


def test_migration_replaces_corrupt_destination(tmp_path, monkeypatch) -> None:
    legacy = tmp_path / "legacy" / "PCOptimizer_PRO"
    legacy.mkdir(parents=True)
    (legacy / "optimizer_backup.json").write_text('{"profile":"GAMING"}', encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    root.mkdir()
    (root / "optimizer_backup.json").write_text("{ broken", encoding="utf-8")
    monkeypatch.setenv("PCOPTIMIZER_DATA", str(root))

    data_root()
    restored = json.loads((root / "optimizer_backup.json").read_text(encoding="utf-8"))
    assert restored["profile"] == "GAMING"
    assert list(root.glob("optimizer_backup.json.corrupt-*"))


def test_migration_recovers_directory_backup_after_interrupted_swap(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    root.mkdir()
    (root / ".logs.123.bak").mkdir()
    (root / ".logs.123.bak" / "old.log").write_text("old", encoding="utf-8")
    (root / ".logs.123.tmp").mkdir()
    (root / ".logs.123.tmp" / "new.log").write_text("new", encoding="utf-8")

    assert settings_service._migrate_legacy(root) == root
    assert (root / "logs" / "old.log").read_text(encoding="utf-8") == "old"
    assert not list(root.glob(".logs.*"))


def test_migration_promotes_complete_ready_directory_temp(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    root.mkdir()
    (root / ".startup_backup.555.tmp").mkdir()
    (root / ".startup_backup.555.tmp" / "history.jsonl").write_text("{}\n", encoding="utf-8")
    (root / ".startup_backup.555.tmp.ready").write_text("ready\n", encoding="ascii")

    settings_service._migrate_legacy(root)
    assert (root / "startup_backup" / "history.jsonl").exists()
    assert not list(root.glob(".startup_backup.*"))


def test_migration_discards_incomplete_directory_temp(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    root.mkdir()
    (root / ".logs.777.tmp").mkdir()
    (root / ".logs.777.tmp" / "partial.log").write_text("part", encoding="utf-8")

    settings_service._migrate_legacy(root)
    assert not (root / "logs").exists()
    assert not list(root.glob(".logs.*"))


def test_migration_cleans_leftovers_without_touching_existing_dir(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    (root / "logs").mkdir(parents=True)
    (root / "logs" / "current.log").write_text("keep", encoding="utf-8")
    (root / ".logs.1.bak").mkdir()
    (root / ".logs.2.tmp").mkdir()

    settings_service._migrate_legacy(root)
    assert (root / "logs" / "current.log").read_text(encoding="utf-8") == "keep"
    assert not list(root.glob(".logs.*"))


def test_migration_recovers_valid_file_temp_and_discards_invalid(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    root.mkdir()
    (root / ".settings.json.42.tmp").write_text(
        json.dumps({"theme": "CYBER"}), encoding="utf-8"
    )
    (root / ".optimizer_backup.json.43.tmp").write_text("{ broken", encoding="utf-8")

    settings_service._migrate_legacy(root)
    assert json.loads((root / "settings.json").read_text(encoding="utf-8"))["theme"] == "CYBER"
    assert not (root / "optimizer_backup.json").exists()
    assert not list(root.glob(".*.tmp"))


def test_migration_recovers_file_from_valid_backup_without_target(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    root.mkdir()
    (root / ".settings.json.1.bak").write_text(
        json.dumps({"theme": "ARCTIC"}), encoding="utf-8"
    )

    assert settings_service._migrate_legacy(root) == root
    assert json.loads((root / "settings.json").read_text(encoding="utf-8"))["theme"] == "ARCTIC"
    assert not list(root.glob(".settings.json.*"))


def test_migration_recovers_valid_backup_over_corrupt_target_and_bad_temp(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    root.mkdir()
    (root / "settings.json").write_text("{ broken", encoding="utf-8")
    (root / ".settings.json.1.tmp").write_text("{ also broken", encoding="utf-8")
    (root / ".settings.json.2.bak").write_text(
        json.dumps({"theme": "TITANIUM"}), encoding="utf-8"
    )

    assert settings_service._migrate_legacy(root) == root
    assert json.loads((root / "settings.json").read_text(encoding="utf-8"))["theme"] == "TITANIUM"
    assert list(root.glob("settings.json.corrupt-*"))
    assert not list(root.glob(".settings.json.*"))


def test_migration_picks_newest_valid_candidate_and_ignores_invalid(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    root.mkdir()
    old_tmp = root / ".settings.json.1.tmp"
    old_tmp.write_text(json.dumps({"theme": "CYBER"}), encoding="utf-8")
    new_bak = root / ".settings.json.2.bak"
    new_bak.write_text(json.dumps({"theme": "TITANIUM"}), encoding="utf-8")
    invalid = root / ".settings.json.3.tmp"
    invalid.write_text("{ broken", encoding="utf-8")
    os.utime(old_tmp, (100, 100))
    os.utime(new_bak, (200, 200))
    os.utime(invalid, (300, 300))

    assert settings_service._recover_staged_migration(root)
    assert json.loads((root / "settings.json").read_text(encoding="utf-8"))["theme"] == "TITANIUM"
    assert not list(root.glob(".settings.json.*"))


def test_migration_rejects_json_with_wrong_shape(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    root.mkdir()
    (root / ".settings.json.1.tmp").write_text("[]", encoding="utf-8")
    (root / ".settings.json.2.bak").write_text(
        json.dumps({"theme": "TITANIUM"}), encoding="utf-8"
    )

    assert settings_service._recover_staged_migration(root)
    restored = json.loads((root / "settings.json").read_text(encoding="utf-8"))
    assert restored["theme"] == "TITANIUM"


def test_recovery_replace_failure_keeps_candidates_and_retries(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    root.mkdir()
    candidate = root / ".settings.json.1.bak"
    candidate.write_text(json.dumps({"theme": "ARCTIC"}), encoding="utf-8")
    real_replace = os.replace

    def fail_replace(src, dst):
        raise OSError("disk busy")

    monkeypatch.setattr(settings_service.os, "replace", fail_replace)
    settings_service._migrate_legacy(root)
    assert candidate.exists()
    assert not (root / "settings.json").exists()
    assert str(root) not in settings_service._migrated_roots

    monkeypatch.setattr(settings_service.os, "replace", real_replace)
    settings_service._migrate_legacy(root)
    assert json.loads((root / "settings.json").read_text(encoding="utf-8"))["theme"] == "ARCTIC"
    assert not candidate.exists()


def test_recovery_fails_closed_when_corrupt_target_cannot_be_quarantined(
    tmp_path, monkeypatch
) -> None:
    root = tmp_path / "new_data"
    root.mkdir()
    target = root / "settings.json"
    target.write_text("{ broken", encoding="utf-8")
    candidate = root / ".settings.json.1.bak"
    candidate.write_text(json.dumps({"theme": "ARCTIC"}), encoding="utf-8")
    monkeypatch.setattr(settings_service, "_quarantine_file", lambda path: None)

    assert not settings_service._recover_staged_migration(root)
    assert target.read_text(encoding="utf-8") == "{ broken"
    assert candidate.exists()


def test_recovery_is_idempotent_and_removes_orphan_ready_marker(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    root.mkdir()
    candidate = root / ".settings.json.1.bak"
    candidate.write_text(json.dumps({"theme": "TITANIUM"}), encoding="utf-8")
    orphan = root / ".logs.123.tmp.ready"
    orphan.write_text("ready\n", encoding="ascii")

    assert settings_service._recover_staged_migration(root)
    assert settings_service._recover_staged_migration(root)
    assert json.loads((root / "settings.json").read_text(encoding="utf-8"))["theme"] == "TITANIUM"
    assert not orphan.exists()


def test_directory_recovery_prefers_rollback_backup_and_cleans_ready_temp(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "legacy"))
    root = tmp_path / "new_data"
    root.mkdir()
    backup = root / ".logs.1.bak"
    backup.mkdir()
    (backup / "old.log").write_text("old", encoding="utf-8")
    ready = root / ".logs.2.tmp"
    ready.mkdir()
    (ready / "new.log").write_text("new", encoding="utf-8")
    (root / ".logs.2.tmp.ready").write_text("ready\n", encoding="ascii")

    assert settings_service._recover_staged_migration(root)
    assert (root / "logs" / "old.log").read_text(encoding="utf-8") == "old"
    assert not list(root.glob(".logs.*"))


def test_atomic_copytree_leaves_no_staging_artifacts(tmp_path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "file.txt").write_text("data", encoding="utf-8")
    dst = tmp_path / "dst"
    settings_service._atomic_copytree(src, dst)
    assert (dst / "file.txt").read_text(encoding="utf-8") == "data"
    assert not list(tmp_path.glob(".dst.*"))
