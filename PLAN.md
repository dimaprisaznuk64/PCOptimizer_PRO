# Development Plan

## Status
- In progress: **v2.5.5** (bump and `CHANGELOG.md` `[2.5.5] — 2026-12-28` applied in the working tree; not committed, tagged, built or released yet). Ships the `2b6a3d7` reliability/security WIP (cleaner hardlink dedupe, uuid quarantine + `.unavailable` traversal guard, overlay save-failure guard, HWiNFO mapped-region bounds, `Task.cancelled` + MainWindow slot cleanup, CSV formula neutralization) with 8 regression tests; full-suite baseline `1190 passed / 2 skipped`.
- Latest published release: **v2.5.4** (tag `v2.5.4`, 2026-12-25, commit `fcf98a8`, `main` pushed; GitHub Release published by CI with installer + portable zip). v2.5.4 shipped Optimizer custom power-plan names from `powercfg /getactivescheme` (#1), Apply buttons enabled immediately after first load (#2), and theme-driven sidebar warn/danger status color. See `CHANGELOG.md` `[2.5.4]`.
- CI: Release workflow run `51780724642` success; CI run `51780720741` success. Release assets: installer 43,499,963 B sha256 `31ffbbab4f8a2316319244b497b82e01e6e59cffe396d7f9da1c53e80835d48e`; portable 62,438,297 B sha256 `c4e8ba153b74ca22eb29d9d71119fe92367f77b527abd7d52cc2ae9c96b9cf20`.
- Code health (local, 2026-12-28, post-v2.5.4 WIP): `pytest` **1190 passed / 2 skipped** (242.89s); `ruff check .` clean; `mypy app` clean (134 files); `compileall`/`git diff --check` clean.
- Release/build: PyInstaller onedir + Inno Setup installer; GitHub Release published by CI on `v*` tags with SHA-256 digests; local `app_run` at **2.5.4.0**; local artifacts: exe 2.5.4.0 (5,871,741 B), portable 54,422,040 B, installer 40,019,142 B, src zip 9,517,644 B.
- Issues #1 and #2 closed as fixed in v2.5.4.

## Next (v2.5.5 release checklist, 2026-12-28)
- [x] Verify `2b6a3d7` commit and version consistency (`app/__init__.py`, `assets/version_info.txt` all four fields, `.iss`, EN/UA `sidebar_user_sub` → 2.5.5).
- [x] Write `CHANGELOG.md` `[2.5.5] — 2026-12-28`.
- [x] Update documentation for v2.5.5 (`README.md`, `PLAN.md`, `docs/landing.html`) without global replace of historical mentions.
- [ ] Regenerate 24 offscreen screenshots `docs/screenshots/v2.5.5_*` (23 pages + overlay) and remove stale v2.5.4 set.
- [ ] Full verification: `pytest`, `ruff check .`, `mypy app`, `compileall`, `git diff --check`.
- [ ] Commit + build (exe, portable, installer), verify SHA-256/launch, CI, tag `v2.5.5` and publish GitHub Release only after final check.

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
