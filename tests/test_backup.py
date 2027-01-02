from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import time
import warnings
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.backup import ALLOWED_FILES, BackupError, BackupService, ExportResult, RestoreResult
from app.backup.service import (
    _HEADER_STRUCT,
    _MAGIC,
    _MAX_ITERATIONS,
    _MIN_ITERATIONS,
    FORMAT_VERSION,
    MANIFEST_NAME,
)
from app.i18n import I18nService
from app.settings import DEFAULTS, SettingsService
from app.ui.settings import SettingsPage


def _service(root: Path, settings_path: Path | None = None) -> BackupService:
    return BackupService(root=root, settings_path=settings_path or root / "settings.json")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _manifest_for(files: dict[str, bytes]) -> dict[str, Any]:
    return {
        "format_version": FORMAT_VERSION,
        "app_version": "test",
        "created_utc": "2026-12-28T00:00:00+00:00",
        "encrypted": False,
        "files": {
            name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
            for name, data in files.items()
        },
    }


def _pack_zip(
    files: dict[str, bytes],
    *,
    manifest: dict[str, Any] | None = None,
    omit_manifest: bool = False,
    raw_entries: list[tuple[str, bytes, int]] | None = None,
    compression: int = zipfile.ZIP_DEFLATED,
) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=compression) as zf:
        if raw_entries is not None:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                for name, data, attr in raw_entries:
                    info = zipfile.ZipInfo(name)
                    info.external_attr = attr
                    zf.writestr(info, data, compress_type=compression)
        else:
            for name, data in files.items():
                zf.writestr(name, data)
            if not omit_manifest:
                meta = manifest if manifest is not None else _manifest_for(files)
                zf.writestr(MANIFEST_NAME, json.dumps(meta).encode("utf-8"))
    return buf.getvalue()


def _restore_bytes(service: BackupService, zip_bytes: bytes, password: str | None = None) -> RestoreResult:
    archive = service.root / "_inbox_test_archive.bin"
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(zip_bytes)
    return service.restore_backup(archive, password=password)


def _valid_settings(**overrides: Any) -> dict[str, Any]:
    data = dict(DEFAULTS)
    data.update(overrides)
    return data


def _sample_payloads() -> dict[str, Any]:
    return {
        "settings.json": _valid_settings(language="UA", theme="ARCTIC"),
        "gaming_custom.json": [{"id": "g1", "name": "Custom", "exe": "C:/g.exe"}],
        "gaming_profiles.json": {"pubg": "PERFORMANCE"},
        "gaming_mode.json": {"active": False},
        "gaming_favorites.json": ["pubg", "cs2"],
        "gaming_history.json": [
            {"id": "pubg", "name": "PUBG", "exe": "C:/pubg.exe", "when": "2026-12-28"}
        ],
        "cleaner_whitelist.json": ["*.log", "keep.txt"],
        "cleaner_schedule.json": {"enabled": True, "cadence": "weekly", "target_ids": ["temp"]},
        "network_history.json": [{"ts": 1.5, "rtt": 12.0}],
        "benchmark_history.json": [
            {"when": "2026-12-28", "metric": "cpu", "value": 1234.5, "unit": "MB/s"}
        ],
        "activity_read.json": [1, 2, 3],
        "health_last.json": {"score": 92, "grade": "Excellent"},
        "performance_history.jsonl": [{"ts": 1.0, "cpu": 10.0}, {"ts": 2.0, "cpu": 12.0}],
        "gaming_sessions.jsonl": [{"game": "pubg", "fps": 120.0}],
        "activity.jsonl": [{"ts": 1.0, "text": "Привіт"}],
    }


def _json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def _wait_until(qapp: Any, cond: Any, timeout: float = 20.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    qapp.processEvents()
    return bool(cond())


# ---------- service: happy paths & encryption ----------


def test_plain_roundtrip_all_allowlisted_files(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    samples = _sample_payloads()
    for name, payload in samples.items():
        target = root / name
        if name.endswith(".jsonl"):
            target.write_text("".join(json.dumps(r) + "\n" for r in payload), encoding="utf-8")
        else:
            _write_json(target, payload)

    dest = tmp_path / "out" / "backup.zip"
    exported = _service(root).export_backup(dest)
    assert isinstance(exported, ExportResult)
    assert exported.encrypted is False
    assert tuple(exported.files) == ALLOWED_FILES
    assert dest.read_bytes().startswith(b"PK")
    assert exported.size_bytes == dest.stat().st_size

    dst_root = tmp_path / "dst"
    dst_root.mkdir()
    restored = _service(dst_root).restore_backup(dest)
    assert isinstance(restored, RestoreResult)
    assert set(restored.restored) == set(ALLOWED_FILES)
    assert restored.skipped == ()
    assert restored.restart_required is True
    assert restored.pre_restore_dir is None

    loaded_settings = json.loads((dst_root / "settings.json").read_text(encoding="utf-8"))
    assert loaded_settings["language"] == "UA"
    assert loaded_settings["theme"] == "ARCTIC"
    assert json.loads((dst_root / "cleaner_whitelist.json").read_text(encoding="utf-8")) == {
        "patterns": ["*.log", "keep.txt"]
    }
    for line_name in (
        "performance_history.jsonl",
        "gaming_sessions.jsonl",
        "activity.jsonl",
    ):
        raw_lines = (dst_root / line_name).read_text(encoding="utf-8").splitlines()
        assert len(raw_lines) == len(samples[line_name])


def test_password_empty_string_exports_plain_zip(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    _write_json(root / "gaming_mode.json", {"active": True})
    dest = tmp_path / "b.zip"
    res = _service(root).export_backup(dest, password="")
    assert res.encrypted is False
    assert dest.read_bytes().startswith(b"PK")
    _service(tmp_path / "dst").restore_backup(dest, password="any-password")


def test_encrypted_roundtrip_and_plain_opens_with_password(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    _write_json(root / "settings.json", _valid_settings(language="UA"))
    _write_json(root / "gaming_mode.json", {"active": True, "profile": "GAMING"})
    dest = tmp_path / "secret.pcobk"
    exported = _service(root).export_backup(dest, password="pw-12345")
    assert exported.encrypted is True
    raw = dest.read_bytes()
    assert raw.startswith(_MAGIC)
    assert b"gaming_mode.json" not in raw

    dst_root = tmp_path / "dst"
    res = _service(dst_root).restore_backup(dest, password="pw-12345")
    assert "gaming_mode.json" in res.restored
    assert json.loads((dst_root / "gaming_mode.json").read_text(encoding="utf-8"))["profile"] == "GAMING"

    plain = tmp_path / "plain.zip"
    _service(root).export_backup(plain)
    dst2 = tmp_path / "dst2"
    _service(dst2).restore_backup(plain, password="ignored")
    assert (dst2 / "settings.json").is_file()


def test_encrypted_restore_requires_password(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    _write_json(root / "gaming_mode.json", {"active": True})
    dest = tmp_path / "secret.pcobk"
    _service(root).export_backup(dest, password="pw-12345")
    with pytest.raises(BackupError, match="password"):
        _service(tmp_path / "dst").restore_backup(dest)


def test_wrong_password_and_tampering_fail_closed_without_touching_files(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    _write_json(root / "gaming_mode.json", {"active": True})
    dest = tmp_path / "secret.pcobk"
    _service(root).export_backup(dest, password="correct-horse")
    raw = dest.read_bytes()

    dst_root = tmp_path / "dst"
    dst_root.mkdir()
    marker = dst_root / "gaming_mode.json"
    marker.write_text('{"active": false, "keep": 1}', encoding="utf-8")

    tampered_body = bytearray(raw)
    tampered_body[_HEADER_STRUCT.size + 32 + 2] ^= 0x01
    tampered_tag = bytearray(raw)
    tampered_tag[-1] ^= 0x80
    bad_version = bytearray(raw)
    bad_version[5] = 99

    def _with_iterations(value: int) -> bytes:
        header = _HEADER_STRUCT.pack(
            _MAGIC, 1, 1, value, 16, 16
        )
        return header + raw[_HEADER_STRUCT.size :]

    cases: list[tuple[str, bytes, str | None]] = [
        ("wrong-pass", raw, "wrong-password"),
        ("body", bytes(tampered_body), "correct-horse"),
        ("tag", bytes(tampered_tag), "correct-horse"),
        ("version", bytes(bad_version), "correct-horse"),
        ("iter-low", _with_iterations(_MIN_ITERATIONS - 1), "correct-horse"),
        ("iter-high", _with_iterations(_MAX_ITERATIONS + 1), "correct-horse"),
        ("truncated", raw[:20], "correct-horse"),
        ("magic-only", _MAGIC, "correct-horse"),
    ]
    service = _service(dst_root)
    for label, blob, pw in cases:
        archive = tmp_path / f"{label}.pcobk"
        archive.write_bytes(blob)
        with pytest.raises(BackupError):
            service.restore_backup(archive, password=pw)
        assert json.loads(marker.read_text(encoding="utf-8"))["keep"] == 1
    assert not (dst_root / "backups").exists()


def test_plain_zip_skips_absent_files_and_custom_settings_path(tmp_path: Path) -> None:
    root = tmp_path / "src"
    root.mkdir()
    custom_settings = tmp_path / "cfg" / "my_settings.json"
    custom_settings.parent.mkdir()
    _write_json(custom_settings, _valid_settings(language="UA"))
    _write_json(root / "gaming_mode.json", {"active": True})
    # Excluded names must never enter the archive even if present on disk.
    _write_json(root / "session.json", {"pid": 1})
    _write_json(root / "optimizer_backup.json", {"x": 1})
    (root / "system_changes.jsonl").write_text("{}\n", encoding="utf-8")

    src = _service(root, custom_settings)
    dest = tmp_path / "b.zip"
    exported = src.export_backup(dest)
    assert set(exported.files) == {"settings.json", "gaming_mode.json"}
    with zipfile.ZipFile(dest) as zf:
        names = set(zf.namelist())
    assert "session.json" not in names
    assert "optimizer_backup.json" not in names
    assert "system_changes.jsonl" not in names

    dst_root = tmp_path / "dst"
    dst_settings = tmp_path / "cfg_dst" / "s.json"
    result = _service(dst_root, dst_settings).restore_backup(dest)
    assert set(result.restored) == {"settings.json", "gaming_mode.json"}
    assert set(result.skipped) == set(ALLOWED_FILES) - {"settings.json", "gaming_mode.json"}
    assert dst_settings.is_file()
    assert not (dst_root / "settings.json").exists()
    assert not (dst_root / "session.json").exists()


def test_export_skips_symlink_sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "src"
    root.mkdir()
    link = root / "gaming_mode.json"
    _write_json(link, {"active": True})
    real_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        return self == link or real_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    _write_json(root / "gaming_favorites.json", ["cs2"])
    res = _service(root).export_backup(tmp_path / "b.zip")
    assert "gaming_mode.json" not in res.files
    assert "gaming_favorites.json" in res.files


# ---------- archive structure / manifest validation ----------


def test_restore_rejects_non_zip_missing_and_manifest_only(tmp_path: Path) -> None:
    service = _service(tmp_path / "dst")
    bad = tmp_path / "bad.bin"
    bad.write_bytes(b"hello world, not a zip")
    with pytest.raises(BackupError, match="not a PCOptimizer PRO backup"):
        service.restore_backup(bad)

    with pytest.raises(BackupError):
        service.restore_backup(tmp_path / "does_not_exist.zip")

    with pytest.raises(BackupError, match="not a valid zip"):
        _restore_bytes(service, b"PK" + b"\x00" * 64)

    only_manifest = _pack_zip({}, omit_manifest=False)
    with pytest.raises(BackupError, match="restorable files"):
        _restore_bytes(service, only_manifest)


@pytest.mark.parametrize(
    "member_name",
    [
        "../evil.json",
        "sub/inner.json",
        "sub\\inner.json",
        "C:\\evil.json",
        "/abs.json",
        "ads.json:stream",
        ".",
        "..",
        "bad\x01name.json",
    ],
)
def test_zip_slip_and_unsafe_member_names_rejected(tmp_path: Path, member_name: str) -> None:
    attr = 0o600 << 16
    blob = _pack_zip({}, raw_entries=[(member_name, b"{}", attr)])
    with pytest.raises(BackupError):
        _restore_bytes(_service(tmp_path / "dst"), blob)


def test_unsafe_member_names_on_directory_and_symlink_entries(tmp_path: Path) -> None:
    service = _service(tmp_path / "dst")
    dir_blob = _pack_zip({}, raw_entries=[("gaming_mode.json/", b"", 0o40755 << 16)])
    with pytest.raises(BackupError):
        _restore_bytes(service, dir_blob)

    link_blob = _pack_zip(
        {}, raw_entries=[("gaming_mode.json", b"/etc/passwd", (0o120777 << 16) | 0o777)]
    )
    with pytest.raises(BackupError, match="non-regular"):
        _restore_bytes(service, link_blob)


def test_non_allowlisted_and_duplicate_entries_rejected(tmp_path: Path) -> None:
    service = _service(tmp_path / "dst")
    extra = _pack_zip({}, raw_entries=[("evil.txt", b"hi", 0o600 << 16)])
    with pytest.raises(BackupError, match="not allowed"):
        _restore_bytes(service, extra)

    dup = _pack_zip(
        {},
        raw_entries=[
            ("gaming_mode.json", b"{}", 0o600 << 16),
            ("gaming_mode.json", b"{}", 0o600 << 16),
        ],
    )
    with pytest.raises(BackupError, match="duplicate"):
        _restore_bytes(service, dup)


def test_size_count_and_compression_ratio_limits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.backup import service as mod

    service = _service(tmp_path / "dst")

    monkeypatch.setattr(mod, "_MAX_MEMBERS", 2)
    blob = _pack_zip({"gaming_mode.json": b"{}", "gaming_favorites.json": b"[]"})
    with pytest.raises(BackupError, match="too many entries"):
        _restore_bytes(service, blob)
    monkeypatch.undo()

    service = _service(tmp_path / "dst")
    monkeypatch.setattr(mod, "_MAX_MEMBER_BYTES", 128)
    big = _pack_zip({"gaming_mode.json": _json_bytes({"pad": "x" * 4000})})
    with pytest.raises(BackupError, match="size limit"):
        _restore_bytes(service, big)
    monkeypatch.undo()

    service = _service(tmp_path / "dst")
    huge_pad = json.dumps({"pad": "A" * 200_000}).encode("utf-8")
    ratio_blob = _pack_zip({"gaming_mode.json": huge_pad})
    with pytest.raises(BackupError, match="compression ratio"):
        _restore_bytes(service, ratio_blob)

    monkeypatch.setattr(mod, "_MAX_TOTAL_UNCOMPRESSED", 100)
    total_blob = _pack_zip({"gaming_mode.json": b"{" + b'"a":1' * 30 + b"}"})
    with pytest.raises(BackupError):
        _restore_bytes(service, total_blob)


def test_archive_size_limit_on_export_and_restore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.backup import service as mod

    root = tmp_path / "src"
    root.mkdir()
    noise = base64.b64encode(os.urandom(4000)).decode("ascii")
    _write_json(root / "gaming_mode.json", {"noise": noise})

    monkeypatch.setattr(mod, "_MAX_ARCHIVE_BYTES", 500)
    with pytest.raises(BackupError):
        _service(root).export_backup(tmp_path / "too_big.zip")

    monkeypatch.undo()
    src = tmp_path / "big.bin"
    src.write_bytes(b"PK" + b"\x00" * 4000)
    monkeypatch.setattr(mod, "_MAX_ARCHIVE_BYTES", 1000)
    with pytest.raises(BackupError, match="size is invalid"):
        _service(tmp_path / "dst").restore_backup(src)


def test_member_size_limit_enforced_on_export(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.backup import service as mod

    root = tmp_path / "src"
    root.mkdir()
    _write_json(root / "gaming_mode.json", {"pad": "x" * 5000})
    monkeypatch.setattr(mod, "_MAX_MEMBER_BYTES", 1024)
    with pytest.raises(BackupError, match="too large"):
        _service(root).export_backup(tmp_path / "b.zip")


@pytest.mark.parametrize(
    "case",
    ["no_manifest", "manifest_bad_json", "manifest_not_dict", "version", "files_not_dict", "keys_mismatch", "sha", "size", "size_bool"],
)
def test_manifest_integrity_failures_leave_target_untouched(tmp_path: Path, case: str) -> None:
    dst_root = tmp_path / "dst"
    dst_root.mkdir()
    target = dst_root / "gaming_mode.json"
    target.write_text('{"active": false, "untouched": true}', encoding="utf-8")

    files = {"gaming_mode.json": b'{"active": true}'}
    manifest = _manifest_for(files)
    omit = False

    if case == "no_manifest":
        omit = True
    elif case == "manifest_not_dict":
        manifest = [1, 2]  # type: ignore[assignment]
    elif case == "version":
        manifest["format_version"] = 999
    elif case == "files_not_dict":
        manifest["files"] = []
    elif case == "keys_mismatch":
        manifest["files"]["ghost.json"] = {"sha256": "0" * 64, "size": 1}
    elif case == "sha":
        manifest["files"]["gaming_mode.json"]["sha256"] = "0" * 64
    elif case == "size":
        manifest["files"]["gaming_mode.json"]["size"] = 999
    elif case == "size_bool":
        manifest["files"]["gaming_mode.json"]["size"] = True

    if case == "manifest_bad_json":
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("gaming_mode.json", files["gaming_mode.json"])
            zf.writestr(MANIFEST_NAME, b"{not-json")
        blob = buf.getvalue()
    else:
        blob = _pack_zip(files, manifest=manifest, omit_manifest=omit)

    with pytest.raises(BackupError):
        _restore_bytes(_service(dst_root), blob)
    assert json.loads(target.read_text(encoding="utf-8"))["untouched"] is True
    assert not (dst_root / "backups").exists()


# ---------- per-file content validators ----------


@pytest.mark.parametrize(
    ("name", "bad_payload"),
    [
        ("settings.json", [1, 2]),
        ("settings.json", "string"),
        ("gaming_custom.json", {"id": "x"}),
        ("gaming_custom.json", [{"id": "x", "name": "y"}]),
        ("gaming_profiles.json", {"pubg": 123}),
        ("gaming_profiles.json", ["pubg"]),
        ("gaming_mode.json", ["active"]),
        ("gaming_favorites.json", [42]),
        ("gaming_history.json", [{"id": "a", "name": "b", "exe": "c"}]),
        ("cleaner_whitelist.json", {"patterns": "all"}),
        ("cleaner_whitelist.json", [True]),
        ("cleaner_schedule.json", {"enabled": "yes"}),
        ("cleaner_schedule.json", {"cadence": 7}),
        ("cleaner_schedule.json", {"target_ids": [1]}),
        ("network_history.json", [1, 2]),
        ("benchmark_history.json", [{"when": "t", "metric": "m", "unit": "u"}]),
        ("benchmark_history.json", [{"when": "t", "metric": "m", "value": True, "unit": "u"}]),
        ("benchmark_history.json", [{"when": "t", "metric": "m", "value": "abc", "unit": "u"}]),
        ("activity_read.json", ["a"]),
        ("health_last.json", {"score": True, "grade": "A"}),
        ("health_last.json", {"score": 50}),
        ("health_last.json", {"score": 50, "grade": 5}),
    ],
)
def test_invalid_json_shapes_rejected_atomically(
    tmp_path: Path, name: str, bad_payload: Any
) -> None:
    dst_root = tmp_path / "dst"
    dst_root.mkdir()
    sentinel = dst_root / "gaming_mode.json"
    sentinel.write_text('{"active": "original"}', encoding="utf-8")

    files = {
        "gaming_mode.json": b'{"active": "replaced"}',
        name: _json_bytes(bad_payload),
    }
    blob = _pack_zip(files)
    with pytest.raises(BackupError):
        _restore_bytes(_service(dst_root), blob)
    assert json.loads(sentinel.read_text(encoding="utf-8"))["active"] == "original"
    assert not (dst_root / "backups").exists()


@pytest.mark.parametrize(
    "raw",
    [
        b"{broken json",
        b'{"x": NaN}',
        b'{"x": Infinity}',
        b"\xff\xfe\x80",
    ],
)
def test_corrupt_json_bytes_rejected(tmp_path: Path, raw: bytes) -> None:
    with pytest.raises(BackupError, match="invalid JSON"):
        _restore_bytes(_service(tmp_path / "dst"), _pack_zip({"gaming_mode.json": raw}))


@pytest.mark.parametrize(
    "raw",
    [
        b'{"ok": 1}\n{not json}\n',
        b'{"ok": 1}\n[1, 2]\n',
        b'{"ok": NaN}\n',
        b"\xff\xfe\n",
    ],
)
def test_corrupt_jsonl_rejected(tmp_path: Path, raw: bytes) -> None:
    with pytest.raises(BackupError):
        _restore_bytes(
            _service(tmp_path / "dst"),
            _pack_zip({"performance_history.jsonl": raw}),
        )


def test_normalization_dedupes_whitelist_sanitizes_settings_and_jsonl(tmp_path: Path) -> None:
    dst_root = tmp_path / "dst"
    settings = _valid_settings(language="UA")
    settings["definitely_unknown_setting"] = 12345
    files = {
        "settings.json": _json_bytes(settings),
        "cleaner_whitelist.json": _json_bytes(["*.tmp", "*.log", "*.tmp"]),
        "performance_history.jsonl": b'\n{ "ts" : 1.0 } \n\n{"ts":2.0,"v":"\xd0\x9f"}\n',
    }
    _restore_bytes(_service(dst_root), _pack_zip(files))

    saved_settings = json.loads((dst_root / "settings.json").read_text(encoding="utf-8"))
    assert "definitely_unknown_setting" not in saved_settings
    assert saved_settings["language"] == "UA"
    whitelist = json.loads((dst_root / "cleaner_whitelist.json").read_text(encoding="utf-8"))
    assert whitelist == {"patterns": ["*.tmp", "*.log"]}
    lines = (dst_root / "performance_history.jsonl").read_text(encoding="utf-8").split("\n")
    assert lines[-1] == ""
    assert lines[:-1] == ['{"ts":1.0}', '{"ts":2.0,"v":"П"}']


def test_whitelist_dict_form_and_unavailable_marker_cleared(tmp_path: Path) -> None:
    dst_root = tmp_path / "dst"
    dst_root.mkdir()
    marker = dst_root / "cleaner_whitelist.json.unavailable"
    marker.write_text("corrupt", encoding="utf-8")

    files = {"cleaner_whitelist.json": _json_bytes({"patterns": ["a", "b", "a"], "extra": 1})}
    _restore_bytes(_service(dst_root), _pack_zip(files))
    assert not marker.exists()
    assert json.loads((dst_root / "cleaner_whitelist.json").read_text(encoding="utf-8")) == {
        "patterns": ["a", "b"]
    }

    # Without whitelist in the archive the marker must remain untouched.
    marker.write_text("still-corrupt", encoding="utf-8")
    _restore_bytes(
        _service(dst_root), _pack_zip({"gaming_mode.json": b'{"active": false}'})
    )
    assert marker.read_text(encoding="utf-8") == "still-corrupt"


def test_invalid_settings_values_sanitized_to_defaults(tmp_path: Path) -> None:
    bad = _valid_settings(
        sample_interval_ms=5,
        language=123,
        theme="NO_SUCH_THEME",
        overlay_enabled="yes",
        tray_metrics=False,
    )
    dst = tmp_path / "dst"
    result = _restore_bytes(
        _service(dst),
        _pack_zip({"settings.json": _json_bytes(bad)}),
    )
    assert "settings.json" in result.restored
    restored = json.loads((dst / "settings.json").read_text(encoding="utf-8"))
    assert restored["sample_interval_ms"] == DEFAULTS["sample_interval_ms"]
    assert restored["language"] == DEFAULTS["language"]
    assert restored["theme"] == DEFAULTS["theme"]
    assert restored["overlay_enabled"] == DEFAULTS["overlay_enabled"]
    assert restored["tray_metrics"] is False
    assert "definitely_not_a_setting" not in restored


# ---------- pre-restore snapshots & backup dir ----------


def test_pre_restore_backup_copies_only_existing_files_and_handles_collision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.backup import service as mod

    root = tmp_path / "dst"
    root.mkdir()
    old_gaming = b'{"active": false, "tag": "OLD"}'
    (root / "gaming_mode.json").write_bytes(old_gaming)

    blob = _pack_zip(
        {
            "gaming_mode.json": b'{"active": true, "tag": "NEW"}',
            "gaming_favorites.json": b'["cs2"]',
        }
    )
    monkeypatch.setattr(mod, "time", SimpleNamespace(strftime=lambda _fmt: "20261228_120000"))

    first = _restore_bytes(_service(root), blob)
    assert first.pre_restore_dir is not None
    assert first.pre_restore_dir.name == "pre_restore_20261228_120000"
    assert first.pre_restore_dir.parent == root / "backups"
    assert (first.pre_restore_dir / "gaming_mode.json").read_bytes() == old_gaming
    assert not (first.pre_restore_dir / "gaming_favorites.json").exists()
    assert json.loads((root / "gaming_favorites.json").read_text(encoding="utf-8")) == ["cs2"]

    second = _restore_bytes(_service(root), blob)
    assert second.pre_restore_dir is not None
    assert second.pre_restore_dir.name.endswith("_1")
    assert second.pre_restore_dir != first.pre_restore_dir


# ---------- UI integration ----------


def _ui_page(qapp: Any, tmp_path: Path) -> SettingsPage:
    service = SettingsService(tmp_path / "ui_settings.json")
    page = SettingsPage(service, log_directory=tmp_path / "ui_logs")
    page.show()
    qapp.processEvents()
    return page


def _close_page(qapp: Any, page: SettingsPage) -> None:
    assert _wait_until(qapp, lambda: page._backup_task is None)
    page.close()
    page.deleteLater()
    qapp.processEvents()


def test_ui_export_plain_and_password_default_extension(
    qapp: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_root = Path(os.environ["PCOPTIMIZER_DATA"])
    data_root.mkdir(parents=True, exist_ok=True)
    _write_json(data_root / "gaming_mode.json", {"active": True, "from": "ui"})

    page = _ui_page(qapp, tmp_path)
    try:
        status_before = page.status_label.text()
        plain_target = tmp_path / "exports" / "manual_backup"
        monkeypatch.setattr(page, "_ask_save_backup_path", lambda: str(plain_target))
        page.backup_password_edit.setText("")
        page.start_backup_export()
        assert _wait_until(qapp, lambda: page._backup_task is None)
        assert plain_target.with_suffix(".zip").is_file()
        assert page.backup_status_label.objectName() == "cardSub"
        assert not page.backup_status_label.isHidden()
        assert page.backup_export_button.isEnabled()
        assert page.backup_import_button.isEnabled()
        assert page.status_label.text() == status_before

        enc_target = tmp_path / "exports" / "secret_copy"
        monkeypatch.setattr(page, "_ask_save_backup_path", lambda: str(enc_target))
        page.backup_password_edit.setText("topsecret")
        page.start_backup_export()
        assert _wait_until(qapp, lambda: page._backup_task is None)
        enc_file = enc_target.with_suffix(".pcobk")
        assert enc_file.is_file()
        assert enc_file.read_bytes().startswith(_MAGIC)
        assert page.backup_status_label.objectName() == "cardSub"
        assert page.status_label.text() == status_before
    finally:
        _close_page(qapp, page)


def test_ui_restore_updates_settings_widgets_i18n_and_preserves_status(
    qapp: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_root = Path(os.environ["PCOPTIMIZER_DATA"])
    data_root.mkdir(parents=True, exist_ok=True)
    _write_json(data_root / "gaming_mode.json", {"active": True, "tag": "OLD"})

    src_root = tmp_path / "src_root"
    src_root.mkdir()
    src_service = SettingsService(src_root / "settings.json")
    src_service.set("language", "UA")
    src_service.set("theme", "ARCTIC")
    src_service.save()
    _write_json(src_root / "gaming_mode.json", {"active": False, "tag": "RESTORED"})

    archive = tmp_path / "restore_me.pcobk"
    BackupService(root=src_root, settings_path=src_root / "settings.json").export_backup(
        archive, password="restore-pw"
    )

    page = _ui_page(qapp, tmp_path)
    try:
        page.theme_combo.setCurrentIndex(page.theme_combo.findData("GRAPHITE"))
        status_before = page.status_label.text()
        page.backup_password_edit.setText("restore-pw")
        monkeypatch.setattr(page, "_ask_open_backup_path", lambda: str(archive))
        monkeypatch.setattr(page, "_ask_restore_confirm", lambda: True)

        page.start_backup_restore()
        assert _wait_until(qapp, lambda: page._backup_task is None)

        assert page._service.get("language") == "UA"
        assert page._service.get("theme") == "ARCTIC"
        assert page.language_combo.currentData() == "UA"
        assert page.theme_combo.currentData() == "ARCTIC"
        assert I18nService.instance().current_language == "UA"
        assert json.loads((data_root / "gaming_mode.json").read_text(encoding="utf-8"))["tag"] == "RESTORED"

        pre_dirs = list((data_root / "backups").glob("pre_restore_*"))
        assert len(pre_dirs) == 1
        assert "OLD" in (pre_dirs[0] / "gaming_mode.json").read_text(encoding="utf-8")

        assert page.backup_status_label.objectName() == "cardSub"
        assert not page.backup_status_label.isHidden()
        assert page.status_label.text() == status_before
        assert page.backup_password_edit.text() == "restore-pw"
    finally:
        I18nService.instance().set_language("EN")
        _close_page(qapp, page)


def test_ui_restore_failure_reports_error_line_without_touching_status(
    qapp: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src_root = tmp_path / "src_root"
    src_root.mkdir()
    _write_json(src_root / "gaming_mode.json", {"active": True})
    archive = tmp_path / "enc.pcobk"
    BackupService(root=src_root, settings_path=src_root / "settings.json").export_backup(
        archive, password="right-password"
    )

    page = _ui_page(qapp, tmp_path)
    try:
        status_before = page.status_label.text()
        page.backup_password_edit.setText("wrong-password")
        monkeypatch.setattr(page, "_ask_open_backup_path", lambda: str(archive))
        monkeypatch.setattr(page, "_ask_restore_confirm", lambda: True)

        page.start_backup_restore()
        assert _wait_until(qapp, lambda: page._backup_task is None)

        assert page.backup_status_label.objectName() == "errorLine"
        assert not page.backup_status_label.isHidden()
        assert page.backup_status_label.text()
        assert page.backup_export_button.isEnabled()
        assert page.backup_import_button.isEnabled()
        assert page.status_label.text() == status_before
    finally:
        _close_page(qapp, page)


def test_ui_cancel_dialogs_and_confirm_and_single_flight(
    qapp: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _ui_page(qapp, tmp_path)
    try:
        monkeypatch.setattr(page, "_ask_save_backup_path", lambda: "")
        page.start_backup_export()
        assert page._backup_task is None

        monkeypatch.setattr(page, "_ask_open_backup_path", lambda: "")
        page.start_backup_restore()
        assert page._backup_task is None

        archive = tmp_path / "dummy.zip"
        archive.write_bytes(b"PK")
        monkeypatch.setattr(page, "_ask_open_backup_path", lambda: str(archive))
        monkeypatch.setattr(page, "_ask_restore_confirm", lambda: False)
        page.start_backup_restore()
        assert page._backup_task is None

        calls: list[str] = []

        def _forbidden() -> str:
            calls.append("asked")
            return ""

        sentinel = object()
        page._backup_task = sentinel  # type: ignore[assignment]
        monkeypatch.setattr(page, "_ask_save_backup_path", _forbidden)
        monkeypatch.setattr(page, "_ask_open_backup_path", _forbidden)
        page.start_backup_export()
        page.start_backup_restore()
        assert calls == []
        assert page._backup_task is sentinel
        page._backup_task = None
    finally:
        _close_page(qapp, page)


def test_ui_search_and_retranslate_cover_backup_card(qapp: Any, tmp_path: Path) -> None:
    page = _ui_page(qapp, tmp_path)
    try:
        assert not page.backup_card.isHidden()
        assert page.backup_export_button.property("secondary") is True
        assert page.backup_import_button.property("secondary") is True

        page.retranslate()
        en_export = page.backup_export_button.text()
        assert en_export

        I18nService.instance().set_language("UA")
        page.retranslate()
        qapp.processEvents()
        assert page.backup_export_button.text() != en_export
        assert page._backup_heading.text() != ""

        page._apply_search("zzzz_no_such_setting")
        assert page.backup_card.isHidden()
        page._apply_search("backup")
        assert not page.backup_card.isHidden()
        page._apply_search("")
        assert not page.backup_card.isHidden()
    finally:
        I18nService.instance().set_language("EN")
        _close_page(qapp, page)


def test_ui_page_retranslate_keeps_password_untouched(qapp: Any, tmp_path: Path) -> None:
    page = _ui_page(qapp, tmp_path)
    try:
        page.backup_password_edit.setText("keep-me")
        page.retranslate()
        assert page.backup_password_edit.text() == "keep-me"
    finally:
        _close_page(qapp, page)


def test_all_allowed_files_have_validators(tmp_path: Path) -> None:
    for name in ALLOWED_FILES:
        validator = _service(tmp_path / "dst")._validate_and_normalize
        if name in _sample_payloads():
            payload = _sample_payloads()[name]
            if name.endswith(".jsonl"):
                raw = "".join(json.dumps(r) + "\n" for r in payload).encode("utf-8")
            else:
                raw = _json_bytes(payload)
            assert validator(name, raw)
