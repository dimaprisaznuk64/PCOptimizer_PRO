# Development Plan

## Status
- Latest release: **v2.5.0** (tag `v2.5.0`, 2026-12-23, commit `e4296b3`, `main` pushed). GitHub Release published by CI Release run `51303672735` (success; CI run `51303672148` also success) with installer + portable zip.
- Shipped in v2.5.0: `stability/2.5.0` merged to `main` (`0c394b7`, `7d48bf1`) — restore/update/journal/settings reliability hardening, UI split into `cards.py`/`charts.py`/`dashboard_widgets.py`, Optimizer HAGS backup re-read, Cleaner recycle-bin fallback, restore script label/UAC/`$created` hardening, full Settings migration recovery, and tests/mypy cleanup (0 `# type: ignore`).
- Code health (local, 2026-12-23, post-bump): `pytest` **1144 passed / 2 skipped** (218.92s); `ruff check .` clean; `mypy app` clean (134 files); `compileall`/`git diff --check` clean.
- Release/build: PyInstaller onedir + Inno Setup installer; GitHub Release assets downloaded and SHA-256 matched against API digests; CI installer silently upgraded `app_run` to **2.5.0.0** (`installer_exit=0`); desktop shortcut → `app_run`; frozen exe + installed exe smoke alive/title `PCOptimizer PRO`; portable zip smoke alive (isolated `PCOPTIMIZER_DATA`). Stale 2.4.5 local artifacts removed.

Release v2.5.0 CI assets (verified against GitHub `digest`):
- `PCOptimizer_PRO_Setup_2.5.0.exe` — 43,514,272 B, sha256 `83624b899192357d9684e58afc62f0826eb4e65584529df0e6392e98cc60f68f`
- `PCOptimizer_PRO_2.5.0_portable.zip` — 62,435,593 B, sha256 `a45e82d80e6385949697895a7d7dc45e35ec16b9f3bc0d9fcdf1183d2601ffc2`

Local artifacts (built from `e4296b3` / HEAD):
- exe `dist/PCOptimizer_PRO/PCOptimizer_PRO.exe` (2.5.0.0) — 5,869,005 B, sha256 `2db173cc7adb18ba31834186fa6890c19eecd953ac610572c70dfedd3a36f988`
- portable `dist/PCOptimizer_PRO_2.5.0_portable.zip` — 54,419,237 B, sha256 `3375ad1c76e453cc9bc07da04c193b764c3613732315b0266290e84546191fe1`
- installer `dist/installer/PCOptimizer_PRO_Setup_2.5.0.exe` — 40,009,093 B, sha256 `e96485be4800ee317e1a820f5ab7a22043b01650595423e2b75e1e8a6b78c021`
- source `dist/PCOptimizer_PRO_src_v2.5.0.zip` — 9,003,680 B (330 entries), sha256 `41b79633b4c85f97a6b136a967c5ca85813a45d566a37873a44f55b34e6fa15d`

## Next (post-v2.5.0 backlog, updated 2026-12-23)
- [ ] Next feature/audit to be chosen by the user; no open release blockers.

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
