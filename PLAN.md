# Development Plan

## Status
- Latest release: **v2.4.5** (tag `v2.4.5`, 2026-12-22; commit `9e7506f`). GitHub Release published by CI run `51006298029` (success) with installer + portable zip.
- Code health (local, 2026-12-23, Windows/Python 3.13): `pytest` **1144 passed / 2 skipped** (212.06s); `ruff check .` clean; `mypy app` clean (134 files); `compileall`/`git diff --check` clean.
- Branch `stability/2.5.0` (unpushed, ahead of `origin/main` by `0c394b7`): PCO-AUD reliability fixes (restore/update/journal/settings), UI split into `cards.py`/`charts.py`/`dashboard_widgets.py`, Optimizer HAGS backup re-read, Cleaner recycle-bin size fallback, and full Settings migration recovery hardening (`.bak` fallback, shape validation, fail-closed quarantine, orphan marker cleanup).
- Working tree (uncommitted, post-`0c394b7`): `RestorePointService` hardening — label normalization/cap (`_normalize_label`), narrow UAC-cancel handler (`Win32Exception.NativeErrorCode`/`$ex.HResult` = 1223), combined create script explicitly tracks `$created` and reports a new point only after `Checkpoint-Computer` succeeds, `_list_script` fail-closed (`ErrorActionPreference='Stop'`); `tests/test_restore.py` updated (31 pass).
- `app/ui/theme.py` uses explicit palette tokens + `_sync_palette()` (no `globals().update`), Ruff `F821` enabled globally.
- Release/build: PyInstaller onedir + Inno Setup installer; CI runs ruff + mypy + pytest and builds on `v*` tags. See [GitHub Releases](https://github.com/dimaprisaznuk64/PCOptimizer_PRO/releases/tag/v2.4.5) and `CHANGELOG.md` for shipped artifacts/history.

Release v2.4.5 assets (CI, verified via GitHub API + downloaded hash match):
- `PCOptimizer_PRO_Setup_2.4.5.exe` — 43,491,291 B, sha256 `e6766b18c4ab9d3e1ce1056b86bf9f3a07f35d717078c6a7bd695590a067df00`
- `PCOptimizer_PRO_2.4.5_portable.zip` — 62,423,730 B, sha256 `908e1e51e622b4bb9f4ba3f2f7f31379df432fff8d76eadf66505385b525f024`

Local artifacts (built from `9e7506f` HEAD):
- exe `dist/PCOptimizer_PRO/PCOptimizer_PRO.exe` — 5,857,628 B, sha256 `d98e7662aad670ff726422fc060eaeb7ba3c0becd16099d6d3fb3eade9598215`
- portable `dist/PCOptimizer_PRO_2.4.5_portable.zip` — 54,406,839 B, sha256 `1d5cbc82b3ab75ac23ccbefee452ec3bbed763a49c103fc84361fa787000aab2`
- installer `dist/installer/PCOptimizer_PRO_Setup_2.4.5.exe` — 39,993,086 B, sha256 `cea068e2e314dbf38065db8cdad8d114f7e975012731dc0c6f04171d2f9f12c6`
- source `dist/PCOptimizer_PRO_src_v2.4.5.zip` — 9,347,833 B, sha256 `c6b5c447672513c6487f68e030c9c48c3448f969562b38030e67feab2f3a882e`
- CI installer downloaded, hash-verified, silently upgraded `app_run` 2.4.4.0 → 2.4.5.0 (`installer_exit=0`); installed exe smoke: alive, log `starting PCOptimizer PRO 2.4.5`; desktop/start-menu shortcuts → `app_run`; portable zip smoke OK. Stale 2.4.4 artifacts removed from `dist/`.

## Next (v2.5.0 backlog, updated 2026-12-22)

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
