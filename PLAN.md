# Development Plan

## Status
- Released: **v2.5.5** (commit `afb5bbc`, tag `v2.5.5`, 2026-12-28; `main` and tag pushed). Ships the `2b6a3d7` reliability/security hardening (cleaner hardlink dedupe, uuid quarantine + `.unavailable` traversal guard, overlay save-failure guard, HWiNFO mapped-region bounds, `Task.cancelled` + MainWindow slot cleanup, CSV formula neutralization) with 8 regression tests; full-suite `1190 passed / 2 skipped`. See `CHANGELOG.md` `[2.5.5]`.
- Previous release: **v2.5.4** (tag `v2.5.4`, 2026-12-25, commit `fcf98a8`). Shipped Optimizer custom power-plan names from `powercfg /getactivescheme` (#1), Apply buttons enabled immediately after first load (#2), and theme-driven sidebar warn/danger status color.
- CI: Release workflow run `52356430456` success; CI run `52356424426` success. Release v2.5.5 assets: installer 43,508,690 B sha256 `4944fcd702028462cef7eee6a51dd8132f353857ce86f28d1f269579e95ce700`; portable 62,439,105 B sha256 `2083c11b55d7f0dd8083cf7bb68487b45b34705c629e620a462671263835bf7b`.
- Code health (local on v2.5.5): `pytest` **1190 passed / 2 skipped** (288.45s); `ruff check .` clean; `mypy app` clean (134 files); `compileall`/`git diff --check` clean.
- Four-item batch committed to `main` (source-only, version stays `2.5.5`; no installer/exe rebuild or release yet; 1303 passed / 2 skipped, `ruff` clean, `mypy` 137 files): (1) **Network 2.0 for gaming** DONE (new `app/network/monitor.py` `NetworkMonitor`/`compute_stats`/`validate_host`/presets, `network_history.json` session store, `NetworkPage` live chart/stats/interfaces/history via single-flight `Task` + opt-in timer, 24 `net_*` EN/UA keys, new `tests/test_network_monitor.py` + `tests/test_network_live.py`; verified 79 targeted tests passed, `ruff check .` clean, `mypy app` clean on 135 files); (2) **Profile backup** DONE (`app/backup/` `BackupService` export/restore into plain zip or PBKDF2-SHA256-240k + HMAC-SHA256 + SHA-256-CTR `PCOBK` encrypted archive; 15-file allowlist, manifest sha256/size checks, member count/size/ratio/nesting/symlink/hardlink guards, full validation before any write, `pre_restore_*` snapshot, `cleaner_whitelist` `.unavailable` cleanup, settings sanitized via `SettingsService.merge`; Settings page Backup card with password field, export/import async via single-flight `Task`, confirm dialog, post-restore live reload of settings/i18n/logs without `apply_theme`, search + retranslate; 13 `backup_*` EN/UA keys, parity 1452/1452; `tests/test_backup.py` 72 tests — full suite **1298 passed / 2 skipped** in 307.04s, `ruff check .` clean, `mypy app` clean on 137 files); (3) **Build & cold-start optimization** DONE (`PCOptimizer_PRO.spec` post-Analysis `_prune_unused_qt()`: drops 9 unused Qt DLLs (`opengl32sw`, `Qt6Quick/Qml/QmlModels/QmlMeta/QmlWorkerScript/OpenGL/Svg/VirtualKeyboard`), restricts plugins to 10 needed (`qwindows/qoffscreen/qminimal/qmodernwindowsstyle/qjpeg/qico/qschannelbackend/qopensslbackend/qcertonlybackend/qnetworklistmanager`), translations to `qtbase_en.qm` + `qtbase_uk.qm`; frozen `_internal` **120M → 77.6M**, `PySide6` **95M → 51.7M**, translations **7.0M / 99 qm → 158,307 B / 2 qm**, cold start **0.82s → 0.51s**; frozen offscreen smoke alive 10s with clean `starting PCOptimizer PRO 2.5.5` log, PYZ TOC retains `app.network.monitor`/`app.backup.service`/overlay/pdf/update/changes/recovery, `warn` has no Qt plugin issues; full suite **1298 passed / 2 skipped** in 235.06s, `ruff`, `mypy app` (137 files), `compileall`, `git diff --check` clean); (4) **Safe scheduled auto-actions** DONE (`CleanerSchedule.last_reminded` + `CleanerScheduler.mark_reminded()`/`reminder_due()` 7-day throttle; `MainWindow.schedule_cleaner_check()`/`_run_cleaner_schedule()` quiet due reminder by default with no deletion, opt-in `clean_auto_enabled=False` auto-clean with duplicate guards, `preview`/whitelist-block/empty-target handling, tray+Activity reporting; Settings General card rows 19-20 + status; 10 new EN/UA keys; `tests/test_cleaner_schedule.py` + `tests/test_cleaner.py` + `tests/test_settings_page.py` expectations; full suite **1303 passed / 2 skipped** in 329.02s, `ruff` clean, `mypy app` Success 137 files).
- Release/build: PyInstaller onedir + Inno Setup installer; GitHub Release published by CI on `v*` tags with SHA-256 digests; local `app_run` upgraded silently to **2.5.5.0** (installer exit 0, desktop shortcut → `app_run`), frozen + installed exe smoke OK (`starting PCOptimizer PRO 2.5.5`). Local artifacts: exe 2.5.5.0 (5,872,912 B), portable 54,422,042 B, installer 40,010,884 B, src zip 9,071,163 B; stale 2.5.4 artifacts removed from `dist/`.
- Issues #1 and #2 closed as fixed in v2.5.4.

### Post-release audit v2.5.5 (2026-12-28, PASS — no code changes)
- [x] Release/assets: `v2.5.5` published 2026-12-28T18:24:12Z; downloaded both CI assets to `%TEMP%\pcopt_audit_v255\` and verified exact size + SHA-256 (`4944fcd7…` installer, `2083c11b…` portable); portable zip 271 entries, `testzip` clean; installer `ProductVersion 2.5.5`, extracted portable exe `2.5.5.0`. (Audit script `PE=False` was a literal-escape false negative, not a defect.)
- [x] Tag/main/version: `HEAD`=`origin/main`=`3b87028`, tag `v2.5.5`=`afb5bbc` annotated `Release v2.5.5`, `git merge-base --is-ancestor v2.5.5 HEAD` yes; `app.__version__`, `assets/version_info.txt` (`2,5,5,0`), `installer/PCOptimizer_PRO.iss`, EN/UA `sidebar_user_sub`, README, landing, CHANGELOG, PLAN all `2.5.5`. CI runs `52356430456` / `52356424426` success.
- [x] Docs: 24 `docs/screenshots/v2.5.5_*.png`, all referenced files exist (`README` 18 refs, `landing` 4 refs, 0 missing); no stale `2.5.4`/`2.5.3` in README/landing (historical mentions in PLAN/CHANGELOG intentional).
- [x] Upgrade: downloaded CI installer clean install + re-run over preserved `data\sentinel.txt` → exit 0 both, version `2.5.5.0`, `data_preserved=True`; installed `app_run` 2.5.5.0, uninstall key `{7B4E2A1C-…}_is1` `PCOptimizer PRO 2.5.5`, desktop shortcut → `app_run`, data intact. Launched installed GUI PID `18216` (`Responding=True`). Standalone portable smoke hit expected single-instance exit (`another instance is already running`, `_SERVER_NAME = PCOptimizer_PRO_single_instance_v1` held by PID `18216`), not a release defect.

## Next
- Four-item batch shipped to `main` (source-only, no version bump/exe/installer/release; offscreen only, never steal focus):
  - [x] 1. Network 2.0 for gaming (ping/jitter/loss live chart, per-interface speed, session history + presets; `probe_once` banner-line filtering).
  - [x] 2. Profile backup — export/import settings, gaming profiles, cleaner whitelist and history into a single plain or encrypted zip archive with safe restore (`tests/test_backup.py` 72 tests).
  - [x] 3. Build & cold-start optimization — trimmed unused Qt binaries/translations/plugins in `PCOptimizer_PRO.spec` (`_prune_unused_qt`); `_internal` 120M → 77.6M, cold start 0.82s → 0.51s.
  - [x] 4. Scheduled auto-actions — quiet reminder by default, opt-in safe auto-clean with Settings UI and status (`clean_auto_enabled=False`).
- Next: release v2.6.0 (bump + 24 screenshots + rebuild exe/portable/installer + GitHub Release) only on explicit request.

### Done (this audit session, 2026-12-19)
- [x] Local verification on Windows/Python 3.13.17: `compileall` OK, `ruff` clean, `mypy` Success (129 files), `pytest` **1115 passed / 2 skipped** (exit 0, 189.01 s; +1 NVML regression test).
- [x] `assets/version_info.txt` filevers/prodvers aligned to 2.4.3 (`1793325`).
- [x] README: removed stale "Cyber HUD" + fixed typos ("Сталая/Гілкі/optimised"), design block updated to match v2.4.3 flat UI.
- [x] `.github/workflows/release.yml`: added `mypy app` step (parity with CI).
- [x] Removed stray `audit_ruff.log`.

### P0 — must verify before next release
- [x] Offscreen smoke 2026-12-19: 23 pages × EN/UA × 100/125/150% = 138 renders, 0 errors (6/6 parametrized tests).
- [x] Real Windows GUI smoke 2026-12-19: installed `app_run` 2.4.3.0 launched, visible window title `PCOptimizer PRO`, log `starting PCOptimizer PRO 2.4.3` + update check OK.
- [x] Live sensors/hardware 2026-12-19 (no-admin): backends `psutil/nvml/thermal`, `errors={}`; CPU 10% (6/12 cores), RAM 53.2% / 31.92 GB (commit 19.30/39.92 GB), GPU RTX 5060 util 0% / 40 °C / 10.6 W of 145 W / mem clock 405 MHz; `HardwareService` Ryzen 5 5600, 32 GB 2/2 slots, B550M K, BIOS F7, 1 disk, `errors=[]`.
- [x] No-GPU/no-admin honesty: `SensorManager([PsutilBackend()])` gave `gpus=0`, `snapshot.gpu=None`, `errors={}`; CPU/board temps stay `—` with notes (ACPI access denied, HWiNFO shared memory unavailable, LHM CPU 0 °C, LHM WMI COM `0x8004100e`); GPU temp comes from LHM Python-net zone `Відеокарта`.
- [x] NVML throttle reason `0x400` resolved: NVIDIA header maps it to `nvmlClocksEventReasonReliability` (real clock limit, not thermal/idle); UI already says "clock limited"/"обмеження частот" + `reason 0x...`, so no behavior change; added regression test in `tests/test_sensors.py`.
- [x] Safe-system-actions E2E 2026-12-19: targeted 208 tests over Optimizer backup→apply→revert/checksum/tamper, Startup toggle/remove/undo/checksum/tasks, Restore statuses/UAC/protection, Cleaner partial/safe-root, ChangeJournal, update check/download/SHA-256/installer relaunch. Actual destructive Cleaner/restore/UAC still require manual confirmation.
- [x] Long-run stability 2026-12-19: installed GUI PID 2988 monitored 30 min — alive, window present, WS 261.9→268.9 MB (+7), handles 1439→1432 (−7), threads 12→11 (−1), CPU +218 s, no new log lines/errors. Test GUI was closed before the full suite.

### P1 — release hygiene / trust
- [x] README: added compact "Permissions & sensors" subsection (UAC points, LHM/HWiNFO admin note) and code-signing/SignPath note; SmartScreen note already present.
- [x] PLAN.md cleanup: keep concise current status + next; move historical per-release hashes to Releases/CHANGELOG only.
- [x] Confirm next tag includes `1793325` (v2.4.4 tag is after the filevers alignment).
- [x] Consider dynamic tests badge (or remove hardcoded count).

### P2 — maintainability (separate commits)
- [x] Narrow/log `except Exception` in critical paths (update/restore/optimizer/cleaner/sensors) — shipped in v2.4.5 (`d2ecea5`).
- [x] Remove `globals().update(PALETTES[…])` in `theme.py` → explicit tokens + `_sync_palette()`; per-file F821 ignore removed (source-only, pending push).
- [x] Split `app/i18n/translations.py` into `en.py`/`uk.py` (shipped in v2.4.4, parity test kept).
- [x] Split large UI files (`components.py`/`dashboard.py`) into `cards.py`, `charts.py`, `dashboard_widgets.py` (working tree, pending commit).
- [x] Review/reduce `# type: ignore` (0 remaining; mypy clean on 134 files).

> Historical release hashes/details: see GitHub Releases and `CHANGELOG.md`.
