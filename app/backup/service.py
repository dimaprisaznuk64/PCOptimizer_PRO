"""Portable backup and safe restore for PCOptimizer PRO user data.

Archives contain ONLY an explicit allowlist of profile/settings/history files
placed flat in the zip root plus ``manifest.json`` (file sizes and SHA-256).

Deliberately excluded:
- ``system_changes.jsonl`` and its ``.tail`` anchor (hash-chain integrity is
  fail-closed; restoring it from another machine would lock the journal);
- ``optimizer_backup.json`` and its checksum sidecar (holds live registry state
  for revert; importing stale state could revert unrelated current settings);
- ``session.json`` (live crash-recovery marker of a running PID);
- ``startup_backup/``, ``backups/`` (anti-recursion), ``logs/``, ``updates/``;
- ``*.corrupt-*``, ``*.tmp``, ``*.bak``, ``*.unavailable`` and checksum files.

Encryption (opt-in via non-empty password) is stdlib-only:
PBKDF2-HMAC-SHA256 (high iteration count, random 16-byte salt) -> 64-byte master
split via HMAC into independent encryption and MAC keys; payload XORed with an
HMAC-SHA256 counter keystream; encrypt-then-MAC (HMAC-SHA256 over the full binary
header + ciphertext) verified with ``hmac.compare_digest`` before decryption.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import logging
import math
import os
import shutil
import stat
import struct
import time
import uuid
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app import __version__
from app.settings import SettingsError, SettingsService, data_root

log = logging.getLogger("pcoptimizer.backup")

FORMAT_VERSION = 1
MANIFEST_NAME = "manifest.json"

ALLOWED_FILES: tuple[str, ...] = (
    "settings.json",
    "gaming_custom.json",
    "gaming_profiles.json",
    "gaming_mode.json",
    "gaming_favorites.json",
    "gaming_history.json",
    "cleaner_whitelist.json",
    "cleaner_schedule.json",
    "network_history.json",
    "benchmark_history.json",
    "activity_read.json",
    "health_last.json",
    "performance_history.jsonl",
    "gaming_sessions.jsonl",
    "activity.jsonl",
)

_JSONL_FILES = frozenset(
    {"performance_history.jsonl", "gaming_sessions.jsonl", "activity.jsonl"}
)

# Envelope: MAGIC (5s) + version (B) + kdf_id (B) + iterations (I) +
#           salt_len (B) + nonce_len (B), followed by salt, nonce, ciphertext, tag.
_MAGIC = b"PCOBK"
_ENVELOPE_VERSION = 1
_KDF_PBKDF2_SHA256 = 1
_HEADER_STRUCT = struct.Struct(">5sBBIBB")
_PBKDF2_ITERATIONS = 240_000
_MIN_ITERATIONS = 10_000
_MAX_ITERATIONS = 2_000_000
_SALT_LEN = 16
_NONCE_LEN = 16
_TAG_LEN = 32

_MAX_ARCHIVE_BYTES = 32 * 1024 * 1024
_MAX_MEMBER_BYTES = 16 * 1024 * 1024
_MAX_TOTAL_UNCOMPRESSED = 64 * 1024 * 1024
_MAX_MEMBERS = 64
_MAX_COMPRESSION_RATIO = 200.0
_RATIO_MIN_SIZE = 4096


class BackupError(Exception):
    """User-facing backup/restore failure (nothing is partially restored)."""


@dataclass(frozen=True, slots=True)
class ExportResult:
    path: Path
    files: tuple[str, ...]
    encrypted: bool
    size_bytes: int


@dataclass(frozen=True, slots=True)
class RestoreResult:
    restored: tuple[str, ...]
    skipped: tuple[str, ...]
    pre_restore_dir: Path | None
    restart_required: bool


def _reject_constant(value: str) -> Any:
    raise ValueError(f"non-finite JSON constant is not allowed: {value}")


def _json_loads(raw: bytes | str) -> Any:
    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    return json.loads(text, parse_constant=_reject_constant)


def _json_bytes(data: Any) -> bytes:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _derive_keys(password: str, salt: bytes, iterations: int) -> tuple[bytes, bytes]:
    master = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=64)
    enc_key = hmac.new(master, b"pcobk-enc-key-v1", hashlib.sha256).digest()
    mac_key = hmac.new(master, b"pcobk-mac-key-v1", hashlib.sha256).digest()
    return enc_key, mac_key


def _xor_keystream(data: bytes, key: bytes, nonce: bytes) -> bytes:
    out = bytearray(len(data))
    view = memoryview(data)
    out_view = memoryview(out)
    offset = 0
    counter = 0
    while offset < len(data):
        block = hmac.new(key, nonce + struct.pack(">Q", counter), hashlib.sha256).digest()
        chunk = min(len(block), len(data) - offset)
        for i in range(chunk):
            out_view[offset + i] = view[offset + i] ^ block[i]
        offset += chunk
        counter += 1
    return bytes(out)


def _encrypt_payload(plaintext: bytes, password: str) -> bytes:
    salt = os.urandom(_SALT_LEN)
    nonce = os.urandom(_NONCE_LEN)
    header = (
        _HEADER_STRUCT.pack(
            _MAGIC, _ENVELOPE_VERSION, _KDF_PBKDF2_SHA256, _PBKDF2_ITERATIONS, _SALT_LEN, _NONCE_LEN
        )
        + salt
        + nonce
    )
    enc_key, mac_key = _derive_keys(password, salt, _PBKDF2_ITERATIONS)
    ciphertext = _xor_keystream(plaintext, enc_key, nonce)
    tag = hmac.new(mac_key, header + ciphertext, hashlib.sha256).digest()
    return header + ciphertext + tag


def _decrypt_payload(blob: bytes, password: str) -> bytes:
    if len(blob) < _HEADER_STRUCT.size + _SALT_LEN + _NONCE_LEN + _TAG_LEN:
        raise BackupError("encrypted backup file is truncated")
    magic, version, kdf_id, iterations, salt_len, nonce_len = _HEADER_STRUCT.unpack_from(blob, 0)
    if magic != _MAGIC or version != _ENVELOPE_VERSION:
        raise BackupError("unsupported backup encryption format version")
    if kdf_id != _KDF_PBKDF2_SHA256:
        raise BackupError("unsupported key derivation function")
    if salt_len != _SALT_LEN or nonce_len != _NONCE_LEN:
        raise BackupError("invalid encrypted backup header lengths")
    if not (_MIN_ITERATIONS <= iterations <= _MAX_ITERATIONS):
        raise BackupError("invalid key derivation iteration count")
    pos = _HEADER_STRUCT.size
    salt = blob[pos : pos + salt_len]
    pos += salt_len
    nonce = blob[pos : pos + nonce_len]
    pos += nonce_len
    tag = blob[-_TAG_LEN:]
    body = blob[pos:-_TAG_LEN]
    header = blob[:pos]
    enc_key, mac_key = _derive_keys(password, salt, iterations)
    expected = hmac.new(mac_key, header + body, hashlib.sha256).digest()
    if not hmac.compare_digest(expected, tag):
        raise BackupError("wrong password or backup file is corrupted")
    return _xor_keystream(body, enc_key, nonce)


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
    try:
        with open(tmp, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


class BackupService:
    """Export and restore allowlisted profile/history files from ``data_root``."""

    def __init__(
        self,
        root: Path | str | None = None,
        settings_path: Path | str | None = None,
    ) -> None:
        self.root = Path(root) if root is not None else data_root()
        self.settings_path = (
            Path(settings_path) if settings_path is not None else self.root / "settings.json"
        )

    def _target_path(self, name: str) -> Path:
        if name not in ALLOWED_FILES:
            raise BackupError(f"file is not allowed in backup: {name}")
        path = self.settings_path if name == "settings.json" else self.root / name
        base = self.settings_path.parent if name == "settings.json" else self.root
        if path.resolve().parent != base.resolve():
            raise BackupError(f"unsafe target path for {name}")
        return path

    # ---------- export ----------

    def export_backup(
        self, dest: Path | str, password: str | None = None
    ) -> ExportResult:
        target = Path(dest)
        encrypted = bool(password)
        files: dict[str, bytes] = {}
        manifest_files: dict[str, dict[str, Any]] = {}
        try:
            for name in ALLOWED_FILES:
                source = self._target_path(name)
                if not source.is_file() or source.is_symlink():
                    continue
                size = source.stat().st_size
                if size > _MAX_MEMBER_BYTES:
                    raise BackupError(f"{name} is too large to back up ({size} bytes)")
                raw = source.read_bytes()
                normalized = self._validate_and_normalize(name, raw)
                files[name] = normalized
                manifest_files[name] = {
                    "sha256": hashlib.sha256(normalized).hexdigest(),
                    "size": len(normalized),
                }
        except OSError as exc:
            raise BackupError(f"could not read files for backup: {exc}") from exc

        manifest = {
            "format_version": FORMAT_VERSION,
            "app_version": __version__,
            "created_utc": datetime.now(UTC).isoformat(),
            "encrypted": encrypted,
            "files": manifest_files,
        }

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(MANIFEST_NAME, _json_bytes(manifest))
            for name, payload in files.items():
                zf.writestr(name, payload)
        zip_bytes = buffer.getvalue()
        if len(zip_bytes) > _MAX_ARCHIVE_BYTES:
            raise BackupError("backup archive exceeds the maximum allowed size")

        payload = _encrypt_payload(zip_bytes, password) if encrypted and password else zip_bytes
        if len(payload) > _MAX_ARCHIVE_BYTES + 1024:
            raise BackupError("encrypted backup exceeds the maximum allowed size")
        try:
            _atomic_write(target, payload)
        except OSError as exc:
            raise BackupError(f"could not write backup file: {exc}") from exc

        log.info("backup exported to %s (%d files, encrypted=%s)", target, len(files), encrypted)
        return ExportResult(
            path=target,
            files=tuple(files.keys()),
            encrypted=encrypted,
            size_bytes=len(payload),
        )

    # ---------- restore ----------

    def restore_backup(
        self, src: Path | str, password: str | None = None
    ) -> RestoreResult:
        source = Path(src)
        try:
            size = source.stat().st_size
            if size <= 0 or size > _MAX_ARCHIVE_BYTES + 1024:
                raise BackupError("backup file size is invalid or exceeds the limit")
            raw = source.read_bytes()
        except OSError as exc:
            raise BackupError(f"could not read backup file: {exc}") from exc

        if raw.startswith(_MAGIC):
            if not password:
                raise BackupError("this backup is encrypted — enter its password")
            zip_bytes = _decrypt_payload(raw, password)
        else:
            if not raw.startswith(b"PK"):
                raise BackupError("selected file is not a PCOptimizer PRO backup archive")
            zip_bytes = raw

        validated = self._read_and_validate_zip(zip_bytes)
        present = set(validated)
        skipped = tuple(name for name in ALLOWED_FILES if name not in present)
        restored_names = tuple(name for name in ALLOWED_FILES if name in validated)
        if not restored_names:
            raise BackupError("backup archive does not contain any restorable files")

        pre_dir = self._create_pre_restore_backup(restored_names)
        try:
            for name in restored_names:
                _atomic_write(self._target_path(name), validated[name])
        except OSError as exc:
            raise BackupError(
                f"restore failed while writing files (previous versions are in {pre_dir}): {exc}"
            ) from exc

        if "cleaner_whitelist.json" in present:
            marker = self._target_path("cleaner_whitelist.json").with_name(
                "cleaner_whitelist.json.unavailable"
            )
            try:
                marker.unlink(missing_ok=True)
            except OSError as exc:
                log.warning("could not remove whitelist unavailable marker: %s", exc)

        log.info(
            "backup restored from %s (%d files, pre-restore=%s)",
            source,
            len(restored_names),
            pre_dir,
        )
        return RestoreResult(
            restored=restored_names,
            skipped=skipped,
            pre_restore_dir=pre_dir,
            restart_required=True,
        )

    def _create_pre_restore_backup(self, names: tuple[str, ...]) -> Path | None:
        existing = [(name, self._target_path(name)) for name in names]
        existing = [(name, path) for name, path in existing if path.is_file()]
        if not existing:
            return None
        base = self.root / "backups"
        stamp = time.strftime("%Y%m%d_%H%M%S")
        pre_dir = base / f"pre_restore_{stamp}"
        suffix = 1
        while pre_dir.exists():
            pre_dir = base / f"pre_restore_{stamp}_{suffix}"
            suffix += 1
        try:
            pre_dir.mkdir(parents=True, exist_ok=False)
            for name, path in existing:
                shutil.copy2(path, pre_dir / name)
        except OSError as exc:
            raise BackupError(f"could not create pre-restore backup, nothing changed: {exc}") from exc
        return pre_dir

    def _read_and_validate_zip(self, zip_bytes: bytes) -> dict[str, bytes]:
        buffer = io.BytesIO(zip_bytes)
        if not zipfile.is_zipfile(buffer):
            raise BackupError("backup archive is not a valid zip file")
        buffer.seek(0)
        try:
            with zipfile.ZipFile(buffer, "r") as zf:
                infos = zf.infolist()
                if len(infos) > _MAX_MEMBERS:
                    raise BackupError("backup archive contains too many entries")

                seen: set[str] = set()
                total_size = 0
                for info in infos:
                    name = self._check_member_name(info)
                    if name in seen:
                        raise BackupError(f"duplicate entry in backup archive: {name}")
                    seen.add(name)
                    if info.file_size < 0 or info.file_size > _MAX_MEMBER_BYTES:
                        raise BackupError(f"entry {name} exceeds the single-file size limit")
                    if (
                        info.file_size > _RATIO_MIN_SIZE
                        and info.file_size / max(info.compress_size, 1) > _MAX_COMPRESSION_RATIO
                    ):
                        raise BackupError(f"entry {name} has a suspicious compression ratio")
                    total_size += info.file_size
                    if total_size > _MAX_TOTAL_UNCOMPRESSED:
                        raise BackupError("backup archive uncompressed size exceeds the limit")

                if MANIFEST_NAME not in seen:
                    raise BackupError("backup archive is missing manifest.json")

                manifest_raw = self._read_member(zf, MANIFEST_NAME)
                try:
                    manifest = _json_loads(manifest_raw)
                except (ValueError, UnicodeDecodeError, RecursionError) as exc:
                    raise BackupError("manifest.json is not valid JSON") from exc
                if not isinstance(manifest, dict):
                    raise BackupError("manifest.json must be a JSON object")
                if manifest.get("format_version") != FORMAT_VERSION:
                    raise BackupError("unsupported backup format version")
                manifest_files = manifest.get("files")
                if not isinstance(manifest_files, dict):
                    raise BackupError("manifest.json has no files table")

                data_names = seen - {MANIFEST_NAME}
                if set(manifest_files.keys()) != data_names:
                    raise BackupError("manifest file list does not match archive contents")

                validated: dict[str, bytes] = {}
                for name in sorted(data_names):
                    meta = manifest_files[name]
                    if not isinstance(meta, dict):
                        raise BackupError(f"invalid manifest entry for {name}")
                    raw = self._read_member(zf, name)
                    digest = hashlib.sha256(raw).hexdigest()
                    expected_hash = meta.get("sha256")
                    expected_size = meta.get("size")
                    if not isinstance(expected_hash, str) or not hmac.compare_digest(
                        digest, expected_hash
                    ):
                        raise BackupError(f"checksum mismatch for {name}")
                    if (
                        not isinstance(expected_size, int)
                        or isinstance(expected_size, bool)
                        or expected_size != len(raw)
                    ):
                        raise BackupError(f"size mismatch for {name}")
                    validated[name] = self._validate_and_normalize(name, raw)
                return validated
        except BackupError:
            raise
        except (zipfile.BadZipFile, RuntimeError, EOFError, OSError) as exc:
            raise BackupError(f"could not read backup zip: {exc}") from exc

    @staticmethod
    def _check_member_name(info: zipfile.ZipInfo) -> str:
        name = info.filename
        if (
            not name
            or info.is_dir()
            or "/" in name
            or "\\" in name
            or ":" in name
            or name in (".", "..")
            or any(ord(ch) < 32 for ch in name)
        ):
            raise BackupError(f"unsafe or nested path in archive: {name!r}")
        mode = (info.external_attr >> 16) & 0xFFFF
        file_type = stat.S_IFMT(mode)
        if file_type not in (0, stat.S_IFREG):
            raise BackupError(f"non-regular file entry is not allowed: {name}")
        if name != MANIFEST_NAME and name not in ALLOWED_FILES:
            raise BackupError(f"file is not allowed in backup archive: {name}")
        return name

    @staticmethod
    def _read_member(zf: zipfile.ZipFile, name: str) -> bytes:
        chunks: list[bytes] = []
        total = 0
        with zf.open(name, "r") as handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > _MAX_MEMBER_BYTES:
                    raise BackupError(f"entry {name} exceeds the single-file size limit")
                chunks.append(chunk)
        return b"".join(chunks)

    # ---------- content validation ----------

    def _validate_and_normalize(self, name: str, raw: bytes) -> bytes:
        try:
            if name in _JSONL_FILES:
                text = raw.decode("utf-8")
                rows: list[Any] = []
                for lineno, line in enumerate(text.splitlines(), start=1):
                    if not line.strip():
                        continue
                    obj = json.loads(line, parse_constant=_reject_constant)
                    if not isinstance(obj, dict):
                        raise ValueError(f"line {lineno} is not a JSON object")
                    rows.append(obj)
                payload = "\n".join(
                    json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in rows
                )
                return (payload + "\n").encode("utf-8") if payload else b""

            data = _json_loads(raw)
        except (ValueError, UnicodeDecodeError, RecursionError) as exc:
            raise BackupError(f"{name} contains invalid JSON: {exc}") from exc

        if name == "settings.json":
            try:
                clean = SettingsService(path=self.settings_path, data=data).data if isinstance(data, dict) else None
            except SettingsError as exc:
                raise BackupError(f"settings.json has invalid values: {exc}") from exc
            if clean is None:
                raise BackupError("settings.json must be a JSON object")
            return _json_bytes(clean)

        if name == "gaming_custom.json":
            if not isinstance(data, list) or any(
                not isinstance(item, dict)
                or not all(isinstance(item.get(k), str) for k in ("id", "name", "exe"))
                for item in data
            ):
                raise BackupError("gaming_custom.json must be a list of game objects")
            return _json_bytes(data)

        if name == "gaming_profiles.json":
            if not isinstance(data, dict) or any(
                not isinstance(k, str) or not isinstance(v, str) for k, v in data.items()
            ):
                raise BackupError("gaming_profiles.json must map game ids to profile names")
            return _json_bytes(data)

        if name == "gaming_mode.json":
            if not isinstance(data, dict):
                raise BackupError("gaming_mode.json must be a JSON object")
            return _json_bytes(data)

        if name == "gaming_favorites.json":
            if not isinstance(data, list) or any(not isinstance(v, str) for v in data):
                raise BackupError("gaming_favorites.json must be a list of game ids")
            return _json_bytes(data)

        if name == "gaming_history.json":
            if not isinstance(data, list) or any(
                not isinstance(item, dict) or not {"id", "name", "exe", "when"} <= set(item)
                for item in data
            ):
                raise BackupError("gaming_history.json has invalid history entries")
            return _json_bytes(data)

        if name == "cleaner_whitelist.json":
            if isinstance(data, list):
                patterns: Any = data
            elif isinstance(data, dict):
                patterns = data.get("patterns")
            else:
                patterns = None
            if not isinstance(patterns, list) or any(
                not isinstance(p, str) for p in patterns
            ):
                raise BackupError("cleaner_whitelist.json must contain string patterns")
            return _json_bytes({"patterns": list(dict.fromkeys(patterns))})

        if name == "cleaner_schedule.json":
            self._validate_schedule(data)
            return _json_bytes(data)

        if name == "network_history.json":
            if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
                raise BackupError("network_history.json must be a list of session objects")
            return _json_bytes(data)

        if name == "benchmark_history.json":
            if not isinstance(data, list):
                raise BackupError("benchmark_history.json must be a list")
            for item in data:
                if not isinstance(item, dict) or not {
                    "when",
                    "metric",
                    "value",
                    "unit",
                } <= set(item):
                    raise BackupError("benchmark_history.json has invalid entries")
                value = item["value"]
                if isinstance(value, bool) or isinstance(value, (int, float)) and not math.isfinite(value):
                    raise BackupError("benchmark_history.json has non-numeric metric values")
                try:
                    number = float(value)
                except (TypeError, ValueError) as exc:
                    raise BackupError("benchmark_history.json has non-numeric metric values") from exc
                if not math.isfinite(number):
                    raise BackupError("benchmark_history.json has non-finite metric values")
            return _json_bytes(data)

        if name == "activity_read.json":
            if not isinstance(data, list) or any(not _is_number(v) for v in data):
                raise BackupError("activity_read.json must be a list of timestamps")
            return _json_bytes(data)

        if name == "health_last.json":
            if (
                not isinstance(data, dict)
                or not isinstance(data.get("score"), int)
                or isinstance(data.get("score"), bool)
                or not isinstance(data.get("grade"), str)
            ):
                raise BackupError("health_last.json must contain integer score and string grade")
            return _json_bytes(data)

        raise BackupError(f"unsupported backup file: {name}")

    @staticmethod
    def _validate_schedule(data: Any) -> None:
        if not isinstance(data, dict):
            raise BackupError("cleaner_schedule.json must be a JSON object")
        if "enabled" in data and not isinstance(data["enabled"], bool):
            raise BackupError("cleaner_schedule.json enabled must be a bool")
        if "cadence" in data and not isinstance(data["cadence"], str):
            raise BackupError("cleaner_schedule.json cadence must be a string")
        if "target_ids" in data and (
            not isinstance(data["target_ids"], list)
            or any(not isinstance(v, str) for v in data["target_ids"])
        ):
            raise BackupError("cleaner_schedule.json target_ids must be a list of strings")
        if "last_run" in data and not _is_number(data["last_run"]):
            raise BackupError("cleaner_schedule.json last_run must be a number")
