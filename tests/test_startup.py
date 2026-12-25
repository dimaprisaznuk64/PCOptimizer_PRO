from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication

from app.changes import ChangeJournal, checksum_path, write_checksum
from app.i18n import tr
from app.startup import StartupError, StartupItem, StartupService
from app.startup.service import (
    DISABLED_FLAG,
    approved_enabled,
    impact_of,
)
from app.ui.startup import StartupPage

# ---------- pure helpers ----------


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (None, True),
        (b"", True),
        (DISABLED_FLAG, False),
        (bytes([0x03]) + bytes(15), False),
        (bytes([0x06]) + bytes(15), True),
    ],
)
def test_approved_enabled(data, expected) -> None:
    assert approved_enabled(data) is expected


def test_impact_large_target_is_high() -> None:
    impact, reason = impact_of("Whatever", 200 * 1024**2)
    assert impact == "High"
    assert "MB" in reason


def test_impact_known_heavyweight() -> None:
    impact, reason = impact_of("Steam", None)
    assert impact == "High"
    assert "heavyweight" in reason


def test_impact_medium_by_size_and_keyword() -> None:
    assert impact_of("x", 50 * 1024**2)[0] == "Medium"
    assert impact_of("Foo Helper", None)[0] == "Medium"


def test_impact_low() -> None:
    impact, reason = impact_of("tiny", 1024)
    assert impact == "Low"
    assert "KB" in reason
    assert impact_of("unknown", None)[0] == "Low"


# ---------- fake registry service ----------


class FakeRegistryService(StartupService):
    """StartupService backed by in-memory dict instead of winreg."""

    def __init__(self, tmp_path, values: dict | None = None, *, journal=None) -> None:
        super().__init__(
            backup_dir=tmp_path / "backup",
            run_sources=(("HKCU", RUN_KEY, "HKCU Run"),),
            journal=journal,
        )
        self.reg: dict[tuple[str, str, str], tuple[object, int]] = dict(values or {})

    def _reg_enum_values(self, hive: str, key_path: str) -> list[tuple[str, object, int]]:
        out = []
        for (h, k, name), (data, vtype) in self.reg.items():
            if h == hive and k == key_path:
                out.append((name, data, vtype))
        if not out and not any(k == key_path for (_h, k, _n) in self.reg):
            raise FileNotFoundError(key_path)
        return out

    def _reg_query(self, hive: str, key_path: str, name: str) -> tuple[object, int]:
        try:
            return self.reg[(hive, key_path, name)]
        except KeyError:
            raise FileNotFoundError(name) from None

    def _reg_set(self, hive: str, key_path: str, name: str, value_type: int, data: object) -> None:
        self.reg[(hive, key_path, name)] = (data, value_type)

    def _reg_delete(self, hive: str, key_path: str, name: str) -> None:
        try:
            del self.reg[(hive, key_path, name)]
        except KeyError:
            raise FileNotFoundError(name) from None


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_RUN = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


def test_registry_list_and_toggle(tmp_path) -> None:
    service = FakeRegistryService(tmp_path, {("HKCU", RUN_KEY, "MyApp"): (r"C:\bin\app.exe", 1)})
    items, errors = service.list_items()
    assert errors == []
    item = next(i for i in items if i.name == "MyApp")
    assert item.enabled is True
    assert item.kind == "registry"

    service.set_enabled(item, False)
    assert ( "HKCU", APPROVED_RUN, "MyApp") in service.reg
    items, _ = service.list_items()
    assert next(i for i in items if i.name == "MyApp").enabled is False

    service.set_enabled(item, True)
    assert ( "HKCU", APPROVED_RUN, "MyApp") not in service.reg
    items, _ = service.list_items()
    assert next(i for i in items if i.name == "MyApp").enabled is True


def test_registry_remove_and_undo(tmp_path) -> None:
    service = FakeRegistryService(tmp_path, {("HKCU", RUN_KEY, "Doomed"): (r"C:\bin\doomed.exe", 1)})
    items, _ = service.list_items()
    item = next(i for i in items if i.name == "Doomed")

    result = service.remove(item)
    assert "backup" in result
    assert ("HKCU", RUN_KEY, "Doomed") not in service.reg
    history = service.backup_dir / "history.jsonl"
    assert history.exists() and history.read_text(encoding="utf-8").strip()

    description = service.undo_last()
    assert "doomed" in description.lower() or "registry" in description.lower()
    assert service.reg[("HKCU", RUN_KEY, "Doomed")] == (r"C:\bin\doomed.exe", 1)
    assert not history.read_text(encoding="utf-8").strip()

    with pytest.raises(StartupError):
        service.undo_last()


def test_registry_remove_and_undo_restores_disabled_state(tmp_path) -> None:
    service = FakeRegistryService(tmp_path, {("HKCU", RUN_KEY, "Doomed"): (r"C:\bin\doomed.exe", 1)})
    items, _ = service.list_items()
    item = next(i for i in items if i.name == "Doomed")

    service.set_enabled(item, False)
    assert service.reg[("HKCU", APPROVED_RUN, "Doomed")][0] == DISABLED_FLAG

    service.remove(item)
    service.undo_last()

    assert service.reg[("HKCU", RUN_KEY, "Doomed")] == (r"C:\bin\doomed.exe", 1)
    assert service.reg[("HKCU", APPROVED_RUN, "Doomed")][0] == DISABLED_FLAG


def test_corrupt_last_journal_line_keeps_older_entries_undoable(tmp_path) -> None:
    service = FakeRegistryService(tmp_path, {("HKCU", RUN_KEY, "Doomed"): (r"C:\bin\doomed.exe", 1)})
    items, _ = service.list_items()
    item = next(i for i in items if i.name == "Doomed")
    service.remove(item)

    history = service.backup_dir / "history.jsonl"
    with history.open("a", encoding="utf-8") as f:
        f.write("{ broken\n")
    write_checksum(history)

    with pytest.raises(StartupError, match="corrupt"):
        service.undo_last()

    service.undo_last()
    assert service.reg[("HKCU", RUN_KEY, "Doomed")] == (r"C:\bin\doomed.exe", 1)


def test_history_checksum_mismatch_is_quarantined(tmp_path) -> None:
    service = FakeRegistryService(tmp_path, {("HKCU", RUN_KEY, "Doomed"): (r"C:\bin\doomed.exe", 1)})
    items, _ = service.list_items()
    service.remove(next(i for i in items if i.name == "Doomed"))

    history = service.backup_dir / "history.jsonl"
    history.write_text(history.read_text(encoding="utf-8").replace("registry", "registrX"))
    assert checksum_path(history).exists()

    with pytest.raises(StartupError, match="checksum"):
        service.undo_last()
    assert list(service.backup_dir.glob("history.jsonl.corrupt-*"))
    assert ("HKCU", RUN_KEY, "Doomed") not in service.reg


def test_startup_operations_are_journalled(tmp_path) -> None:
    journal = ChangeJournal(store=tmp_path / "changes.jsonl")
    service = FakeRegistryService(
        tmp_path,
        {("HKCU", RUN_KEY, "Doomed"): (r"C:\bin\doomed.exe", 1)},
        journal=journal,
    )
    items, _ = service.list_items()
    item = next(i for i in items if i.name == "Doomed")

    service.set_enabled(item, False)
    service.remove(item)
    service.undo_last()

    operations = [entry.operation for entry in journal.entries()]
    assert operations == [
        "startup.undo",
        "startup.remove",
        "startup.disable",
    ]


def test_registry_remove_rollback_when_delete_fails(tmp_path) -> None:
    service = FakeRegistryService(tmp_path, {("HKCU", RUN_KEY, "Doomed"): (r"C:\bin\doomed.exe", 1)})

    def refuse_delete(hive, key_path, name):
        raise OSError("access denied")

    service._reg_delete = refuse_delete  # type: ignore[method-assign]
    items, _ = service.list_items()
    item = next(i for i in items if i.name == "Doomed")

    with pytest.raises(StartupError):
        service.remove(item)

    # Nothing changed, and no bogus undo entry was left behind.
    assert ("HKCU", RUN_KEY, "Doomed") in service.reg
    history = service.backup_dir / "history.jsonl"
    assert not history.exists() or not history.read_text(encoding="utf-8").strip()


# ---------- folder service ----------


def _make_folder_service(tmp_path):
    startup = tmp_path / "startup"
    startup.mkdir()
    (startup / "helper.lnk").write_bytes(b"fake")
    return (
        StartupService(
            user_startup_dir=str(startup),
            common_startup_dir=str(tmp_path / "missing"),
            backup_dir=tmp_path / "backup",
            run_sources=(),
        ),
        startup,
    )


def test_folder_items_and_remove_undo(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("app.startup.service._resolve_lnk", lambda p: p)
    service, startup = _make_folder_service(tmp_path)

    items = service._folder_items(str(startup), "Startup folder")
    assert len(items) == 1
    item = items[0]
    assert item.kind == "folder"
    assert item.name == "helper.lnk"

    result = service.remove(item)
    assert "backup" in result
    assert not (startup / "helper.lnk").exists()

    service.undo_last()
    assert (startup / "helper.lnk").exists()


def test_folder_undo_refuses_to_overwrite_existing_shortcut(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("app.startup.service._resolve_lnk", lambda p: p)
    service, startup = _make_folder_service(tmp_path)
    item = service._folder_items(str(startup), "Startup folder")[0]
    service.remove(item)

    new_content = b"new shortcut installed after removal"
    (startup / "helper.lnk").write_bytes(new_content)

    with pytest.raises(StartupError, match="already exists"):
        service.undo_last()

    assert (startup / "helper.lnk").read_bytes() == new_content
    history = service.backup_dir / "history.jsonl"
    assert history.read_text(encoding="utf-8").strip()
    entry = json.loads(history.read_text(encoding="utf-8").splitlines()[-1])
    assert Path(entry["stored"]).exists()


def test_folder_toggle_uses_approved(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("app.startup.service._resolve_lnk", lambda p: p)
    service, startup = _make_folder_service(tmp_path)
    item = service._folder_items(str(startup), "Startup folder")[0]

    from app.startup.service import APPROVED_FOLDER

    calls: list[tuple] = []
    monkeypatch.setattr(
        service, "_approved_set",
        lambda h, k, n, d: calls.append(("set", h, k, n, bytes(d))),
    )
    monkeypatch.setattr(
        service, "_approved_delete",
        lambda h, k, n: calls.append(("del", h, k, n)),
    )

    service.set_enabled(item, False)
    assert calls[-1] == ("set", "HKCU", APPROVED_FOLDER, "helper.lnk", DISABLED_FLAG)
    service.set_enabled(item, True)
    assert calls[-1] == ("del", "HKCU", APPROVED_FOLDER, "helper.lnk")


def test_remove_task_raises(tmp_path) -> None:
    item = StartupItem(
        id="task:\\x", name="X", source="Task Scheduler", kind="task",
        command="", location="\\X", enabled=True, impact="Low", impact_reason="",
        task_path="\\X",
    )
    with pytest.raises(StartupError):
        StartupService(backup_dir=tmp_path / "b", run_sources=()).remove(item)


def test_folder_remove_rollback_when_move_fails(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("app.startup.service._resolve_lnk", lambda p: p)
    service, startup = _make_folder_service(tmp_path)
    item = service._folder_items(str(startup), "Startup folder")[0]

    original_replace = Path.replace

    def refuse_move(src, dst):
        if src.name == "helper.lnk":
            raise OSError("sharing violation")
        return original_replace(src, dst)

    monkeypatch.setattr("pathlib.Path.replace", refuse_move)
    with pytest.raises(StartupError):
        service.remove(item)

    # The shortcut is still in place and no bogus undo entry was left behind.
    assert (startup / "helper.lnk").exists()
    history = service.backup_dir / "history.jsonl"
    assert not history.exists() or not history.read_text(encoding="utf-8").strip()


def test_folder_remove_copies_across_volumes(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("app.startup.service._resolve_lnk", lambda p: p)
    service, startup = _make_folder_service(tmp_path)
    item = service._folder_items(str(startup), "Startup folder")[0]

    original_replace = Path.replace

    def cross_volume(src, dst):
        if src.name != "helper.lnk":
            return original_replace(src, dst)
        error = OSError(18, "cross-device link")
        error.winerror = 17
        raise error

    monkeypatch.setattr("pathlib.Path.replace", cross_volume)
    assert "backup saved" in service.remove(item)

    assert not (startup / "helper.lnk").exists()
    entry = json.loads(
        (service.backup_dir / "history.jsonl").read_text(encoding="utf-8").splitlines()[-1]
    )
    stored = Path(entry["stored"])
    assert stored.exists()
    assert stored.read_text(encoding="utf-8")


def test_task_items_walks_subfolders(tmp_path, monkeypatch) -> None:
    import sys
    import types as _types

    class FakeTrigger:
        def __init__(self, type_):
            self.Type = type_

    class FakeTriggers:
        def __init__(self, types_):
            self._items = [FakeTrigger(t) for t in types_]
            self.Count = len(self._items)

        def Item(self, i):
            return self._items[i - 1]

    class FakeAction:
        def __init__(self, path):
            self.Path = path
            self.Arguments = ""

    class FakeActions:
        def __init__(self, actions):
            self._items = actions
            self.Count = len(actions)

        def Item(self, i):
            return self._items[i - 1]

    class FakeDefinition:
        def __init__(self, types_, actions):
            self.Triggers = FakeTriggers(types_)
            self.Actions = FakeActions(actions)

    class FakeTask:
        def __init__(self, name, path, types_, actions):
            self.Name = name
            self.Path = path
            self.Enabled = True
            self.Definition = FakeDefinition(types_, actions)

    class FakeTasks:
        def __init__(self, tasks):
            self._items = tasks
            self.Count = len(tasks)

        def Item(self, i):
            return self._items[i - 1]

    class _Folders:
        def __init__(self, folders):
            self._items = folders
            self.Count = len(folders)

        def Item(self, i):
            return self._items[i - 1]

    class FakeFolder:
        def __init__(self, tasks=(), folders=()):
            self._tasks = FakeTasks(tasks)
            self._folders = list(folders)

        def GetTasks(self, flags):
            return self._tasks

        def GetFolders(self, flags):
            return _Folders(self._folders)

    root_task = FakeTask("RootTask", r"\RootTask", [8], [FakeAction(r"C:\root.exe")])
    sub_task = FakeTask("SubTask", r"\Folder\SubTask", [9], [FakeAction(r"C:\sub.exe")])
    root = FakeFolder(tasks=[root_task], folders=[FakeFolder(tasks=[sub_task])])

    fake_pythoncom = _types.ModuleType("pythoncom")
    fake_pythoncom.CoInitialize = lambda: None
    fake_pythoncom.CoUninitialize = lambda: None

    class FakeDispatch:
        def __init__(self, name):
            pass

        def Connect(self):
            pass

        def GetFolder(self, path):
            return root

    fake_client = _types.ModuleType("win32com.client")
    fake_client.Dispatch = FakeDispatch
    fake_win32com = _types.ModuleType("win32com")
    fake_win32com.client = fake_client

    monkeypatch.setitem(sys.modules, "pythoncom", fake_pythoncom)
    monkeypatch.setitem(sys.modules, "win32com", fake_win32com)
    monkeypatch.setitem(sys.modules, "win32com.client", fake_client)

    service = StartupService(
        user_startup_dir=str(tmp_path / "missing"),
        common_startup_dir=str(tmp_path / "missing2"),
        backup_dir=tmp_path / "backup",
        run_sources=(),
    )
    items, errors = service._task_items()
    assert errors == []
    names = {i.name for i in items}
    assert {"RootTask", "SubTask"} <= names

# ---------- live smoke ----------


def test_live_list_items_no_mutation() -> None:
    service = StartupService()
    items, errors = service.list_items()
    assert isinstance(items, list) and isinstance(errors, list)
    ids = [i.id for i in items]
    assert len(ids) == len(set(ids))
    for item in items:
        assert item.impact in ("High", "Medium", "Low")
        assert item.kind in ("registry", "folder", "task")


def test_com_teardown_does_not_crash() -> None:
    """COM objects must not outlive their apartment (regression: access violation)."""
    code = (
        "from app.startup.service import StartupService\n"
        "for _ in range(2):\n"
        "    StartupService().list_items()\n"
        "print('OK')\n"
    )
    env = os.environ.copy()
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    proc = subprocess.run(
        [sys.executable, "-X", "faulthandler", "-c", code],
        capture_output=True,
        text=True,
        env=env,
    )
    output = proc.stdout + proc.stderr
    assert proc.returncode == 0, output
    assert "access violation" not in output.lower(), output
    assert "Win32 exception occurred releasing IUnknown" not in output, output
    assert "OK" in proc.stdout


# ---------- UI ----------


def _wait_until(qapp, cond, timeout: float = 8.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def _item(name="Discord", enabled=True, kind="registry", impact="High") -> StartupItem:
    return StartupItem(
        id=f"id:{name}", name=name, source="HKCU Run", kind=kind,
        command=r"C:\bin\app.exe", location="HKCU\\Run", enabled=enabled,
        impact=impact, impact_reason="known heavyweight app",
        hive="HKCU", key_path=RUN_KEY, approved_name=name,
    )


class CannedService(StartupService):
    def __init__(self, items: list[StartupItem]) -> None:
        import tempfile

        super().__init__(backup_dir=tempfile.mkdtemp(), run_sources=())
        self.items = items
        self.calls: list[str] = []

    def list_items(self):
        return list(self.items), []

    def set_enabled(self, item, enabled):
        self.calls.append(f"set_enabled:{item.name}:{enabled}")

    def remove(self, item):
        self.calls.append(f"remove:{item.name}")
        return f"removed {item.name}"


class InteractivePage(StartupPage):
    def __init__(self, service):
        super().__init__(service=service)
        self.confirm = True

    def _ask_confirm(self, question, item):
        return self.confirm


def _select_by_name(page, name: str) -> int:
    for row in range(page.table.rowCount()):
        if page.table.item(row, 0).text() == name:
            page.table.selectRow(row)
            return row
    raise AssertionError(f"{name} not in table")


def test_startup_page_loads_and_shows_details(qapp) -> None:
    service = CannedService([_item(), _item("Zoom", impact="Medium")])
    page = InteractivePage(service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page.table.rowCount() == 2)
    assert page.status_label.text().startswith("2 startup")

    _select_by_name(page, "Discord")
    assert page.detail_name.text() == "Discord"
    assert "High" in page.detail_rows["impact"].text()


def test_startup_page_context_menu_copies_command(qapp) -> None:
    service = CannedService([_item()])
    page = InteractivePage(service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page.table.rowCount() == 1)

    actions = page._context_menu.build_menu(0).actions()
    assert tr("ctx_toggle") in [action.text() for action in actions]
    next(action for action in actions if action.text() == tr("ctx_copy_command")).trigger()
    assert QGuiApplication.clipboard().text() == r"C:\bin\app.exe"


def test_startup_page_toggle_calls_service(qapp) -> None:
    item = _item()
    service = CannedService([item])
    page = InteractivePage(service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page.table.rowCount() == 1)

    _select_by_name(page, "Discord")
    assert page.toggle_button.isEnabled()
    page.start_toggle()
    assert _wait_until(qapp, lambda: any(c.startswith("set_enabled:") for c in service.calls))
    assert service.calls[0] == "set_enabled:Discord:False"
    assert _wait_until(qapp, lambda: page._task is None and page.table.rowCount() == 1)


def test_startup_page_remove_calls_service(qapp) -> None:
    service = CannedService([_item()])
    page = InteractivePage(service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page.table.rowCount() == 1)

    _select_by_name(page, "Discord")
    assert page.remove_button.isEnabled()
    page.start_remove()
    assert _wait_until(qapp, lambda: "remove:Discord" in service.calls)
    assert _wait_until(qapp, lambda: page._task is None)


def test_startup_page_refuses_remove_for_task(qapp) -> None:
    service = CannedService([_item(kind="task")])
    page = InteractivePage(service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page.table.rowCount() == 1)

    _select_by_name(page, "Discord")
    assert not page.remove_button.isEnabled()
    assert page.toggle_button.isEnabled()


def test_task_items_connect_failure_is_reported(tmp_path, monkeypatch) -> None:
    import sys
    import types as _types

    fake_pythoncom = _types.ModuleType("pythoncom")
    fake_pythoncom.CoInitialize = lambda: None
    fake_pythoncom.CoUninitialize = lambda: None

    class BadDispatch:
        def __init__(self, name):
            pass

        def Connect(self):
            raise OSError("scheduler unavailable")

        def GetFolder(self, path):
            return None

    fake_client = _types.ModuleType("win32com.client")
    fake_client.Dispatch = BadDispatch
    fake_win32com = _types.ModuleType("win32com")
    fake_win32com.client = fake_client

    monkeypatch.setitem(sys.modules, "pythoncom", fake_pythoncom)
    monkeypatch.setitem(sys.modules, "win32com", fake_win32com)
    monkeypatch.setitem(sys.modules, "win32com.client", fake_client)

    service = StartupService(
        user_startup_dir=str(tmp_path / "missing"),
        common_startup_dir=str(tmp_path / "missing2"),
        backup_dir=tmp_path / "backup",
        run_sources=(),
    )
    items, errors = service.list_items()
    assert items == []
    assert any("Task Scheduler" in e for e in errors)


def test_task_items_partial_collection_reports_error(tmp_path, monkeypatch) -> None:
    import sys
    import types as _types

    class FakeTrigger:
        def __init__(self, type_):
            self.Type = type_

    class FakeTriggers:
        def __init__(self, types_):
            self._items = [FakeTrigger(t) for t in types_]
            self.Count = len(self._items)

        def Item(self, i):
            return self._items[i - 1]

    class FakeAction:
        def __init__(self, path):
            self.Path = path
            self.Arguments = ""

    class FakeActions:
        def __init__(self, actions):
            self._items = actions
            self.Count = len(actions)

        def Item(self, i):
            return self._items[i - 1]

    class FakeDefinition:
        def __init__(self, types_, actions):
            self.Triggers = FakeTriggers(types_)
            self.Actions = FakeActions(actions)

    class GoodTask:
        def __init__(self):
            self.Name = "GoodTask"
            self.Path = r"\GoodTask"
            self.Enabled = True
            self.Definition = FakeDefinition([8], [FakeAction(r"C:\good.exe")])

    class BadTask:
        @property
        def Name(self):
            raise RuntimeError("broken task")

    class FakeTasks:
        def __init__(self, tasks):
            self._items = tasks
            self.Count = len(tasks)

        def Item(self, i):
            return self._items[i - 1]

    class _Folders:
        Count = 0

        def Item(self, i):
            raise IndexError

    class FakeFolder:
        def GetTasks(self, flags):
            return FakeTasks([BadTask(), GoodTask()])

        def GetFolders(self, flags):
            return _Folders()

    fake_pythoncom = _types.ModuleType("pythoncom")
    fake_pythoncom.CoInitialize = lambda: None
    fake_pythoncom.CoUninitialize = lambda: None

    class FakeDispatch:
        def __init__(self, name):
            pass

        def Connect(self):
            pass

        def GetFolder(self, path):
            return FakeFolder()

    fake_client = _types.ModuleType("win32com.client")
    fake_client.Dispatch = FakeDispatch
    fake_win32com = _types.ModuleType("win32com")
    fake_win32com.client = fake_client

    monkeypatch.setitem(sys.modules, "pythoncom", fake_pythoncom)
    monkeypatch.setitem(sys.modules, "win32com", fake_win32com)
    monkeypatch.setitem(sys.modules, "win32com.client", fake_client)

    service = StartupService(
        user_startup_dir=str(tmp_path / "missing"),
        common_startup_dir=str(tmp_path / "missing2"),
        backup_dir=tmp_path / "backup",
        run_sources=(),
    )
    items, errors = service.list_items()
    assert {i.name for i in items} == {"GoodTask"}
    assert any("Task Scheduler" in e for e in errors)


# ---------- undo entry validation ----------


def _registry_undo_entry(**overrides) -> dict:
    entry = {
        "action": "registry",
        "ts": 1.0,
        "hive": "HKCU",
        "key_path": RUN_KEY,
        "name": "Evil",
        "type": 1,
        "data": r"C:\evil.exe",
        "data_hex": None,
        "approved_hive": "HKCU",
        "approved_key": APPROVED_RUN,
        "approved_name": "Evil",
        "approved_data": None,
        "description": "evil entry",
    }
    entry.update(overrides)
    return entry


def test_undo_rejects_registry_entry_outside_run_sources(tmp_path) -> None:
    service = FakeRegistryService(tmp_path)
    service._append_history(
        _registry_undo_entry(
            key_path=r"Software\Microsoft\Windows\CurrentVersion\RunOnce"
        )
    )

    with pytest.raises(StartupError, match="unexpected registry key"):
        service.undo_last()

    assert ("HKCU", RUN_KEY, "Evil") not in service.reg
    history = service.backup_dir / "history.jsonl"
    assert not history.read_text(encoding="utf-8").strip()


def test_undo_rejects_registry_entry_with_foreign_approved_key(tmp_path) -> None:
    service = FakeRegistryService(tmp_path)
    service._append_history(
        _registry_undo_entry(
            approved_key=r"Software\Microsoft\Windows\CurrentVersion\Explorer"
            r"\StartupApproved\StartupFolder"
        )
    )

    with pytest.raises(StartupError, match="unexpected enabled-state key"):
        service.undo_last()

    assert ("HKCU", RUN_KEY, "Evil") not in service.reg


def test_undo_rejects_folder_entry_stored_outside_backup(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("app.startup.service._resolve_lnk", lambda p: p)
    service, startup = _make_folder_service(tmp_path)
    outside = tmp_path / "outside.lnk"
    outside.write_bytes(b"payload")
    original = startup / "helper.lnk"
    service._append_history(
        {
            "action": "folder",
            "ts": 1.0,
            "original": str(original),
            "stored": str(outside),
            "approved_hive": "HKCU",
            "approved_key": r"Software\Microsoft\Windows\CurrentVersion\Explorer"
            r"\StartupApproved\StartupFolder",
            "approved_name": "helper.lnk",
            "approved_data": None,
            "description": "shortcut",
        }
    )

    with pytest.raises(StartupError, match="outside the backup folder"):
        service.undo_last()

    assert outside.exists()
    assert original.exists()


def test_undo_rejects_folder_entry_original_outside_startup(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("app.startup.service._resolve_lnk", lambda p: p)
    service, _startup = _make_folder_service(tmp_path)
    removed = service.backup_dir / "removed"
    removed.mkdir(parents=True)
    stored = removed / "stolen.lnk"
    stored.write_bytes(b"payload")
    original = tmp_path / "outside-target.lnk"
    service._append_history(
        {
            "action": "folder",
            "ts": 1.0,
            "original": str(original),
            "stored": str(stored),
            "approved_hive": "HKCU",
            "approved_key": r"Software\Microsoft\Windows\CurrentVersion\Explorer"
            r"\StartupApproved\StartupFolder",
            "approved_name": "stolen.lnk",
            "approved_data": None,
            "description": "shortcut",
        }
    )

    with pytest.raises(StartupError, match="outside the Startup folders"):
        service.undo_last()

    assert stored.exists()
    assert not original.exists()
