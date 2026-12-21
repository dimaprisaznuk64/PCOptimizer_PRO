# Development Plan

## Status
- Latest release: **v2.4.4** (tag `v2.4.4`, 2026-12-21; commit `f94c4be`). GitHub Release published by CI run `50769026388` (success) with installer + portable zip.
- Code health (local, 2026-12-21, Windows/Python 3.13): `pytest` **1115 passed / 2 skipped** (195.37s); `ruff check .` clean with `F821` enabled globally; `mypy app` clean (131 files).
- P0 audit closed (R140): live sensors/hardware OK without admin (`psutil/nvml/thermal`, no errors); honest no-GPU/no-admin behavior confirmed; NVML `0x400` = `nvmlClocksEventReasonReliability` (real clock limit) — UI already reports it honestly, regression test added.
- v2.4.4 contains: version bump, 24 refreshed screenshots (23 pages + overlay), i18n catalogs split into `en.py`/`uk.py`, cleaner PLAN.md, dynamic tests badge.
- Source-only after v2.4.4: `app/ui/theme.py` no longer uses `globals().update(PALETTES[...])`; all 34 palette tokens are explicitly initialized and refreshed via `_sync_palette()`, so Ruff `F821` stays enabled without a per-file ignore.
- Release/build: PyInstaller onedir + Inno Setup installer; CI runs ruff + mypy + pytest and builds on `v*` tags. See [GitHub Releases](https://github.com/dimaprisaznuk64/PCOptimizer_PRO/releases/tag/v2.4.4) and `CHANGELOG.md` for shipped artifacts/history.

Release v2.4.4 assets (CI, verified via GitHub API):
- `PCOptimizer_PRO_Setup_2.4.4.exe` — 43,483,404 B, sha256 `50996754fb4706864b3bc0e52d08631c7b78bb520d9405fab6a33459eda507b1`
- `PCOptimizer_PRO_2.4.4_portable.zip` — 62,422,546 B, sha256 `d0b78014d915a3e00a8b6c82a938285176137dd0a1c8ab987b1d844447c48a4f`

Local artifacts (built from `f94c4be`/docs HEAD):
- exe `dist/PCOptimizer_PRO/PCOptimizer_PRO.exe` — 5,855,886 B, sha256 `a7fb5332a58adf63cca5adcccef1294104c1cd5c53edc3b2a8706b818ddc3763`
- portable `dist/PCOptimizer_PRO_2.4.4_portable.zip` — 54,406,170 B, sha256 `68c69495f35d061fe52b7a020dae55978ffd82dcfb91b07b1cdd5f396458d727`
- installer `dist/installer/PCOptimizer_PRO_Setup_2.4.4.exe` — 39,995,945 B, sha256 `bcb0eaa1c499f88e8fea73d9af009e220182d6a3fa783737446ce5fc6eb09d28`
- source `dist/PCOptimizer_PRO_src_v2.4.4.zip` — 8,766,878 B, sha256 `902b689c03a3b63f4aeea37eb06339fd35bd2082413bbe544ab57f09f253f5b6`
- CI installer downloaded, hash-verified, silently upgraded `app_run` 2.4.3.0 → 2.4.4.0 (`installer_exit=0`); installed exe smoke: alive, log `starting PCOptimizer PRO 2.4.4`. Stale 2.4.3 artifacts removed from `dist/`.

## Next (v2.5.0 backlog, updated 2026-12-21)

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
- [ ] Narrow/log `except Exception` in critical paths (update/restore/optimizer/cleaner/sensors).
- [x] Remove `globals().update(PALETTES[…])` in `theme.py` → explicit tokens + `_sync_palette()`; per-file F821 ignore removed (source-only, pending push).
- [x] Split `app/i18n/translations.py` into `en.py`/`uk.py` (shipped in v2.4.4, parity test kept).
- [ ] Gradually split large UI files (`components.py`/`dashboard.py`).
- [ ] Review/reduce `# type: ignore` (34).

> Historical release hashes/details: see GitHub Releases and `CHANGELOG.md`.
