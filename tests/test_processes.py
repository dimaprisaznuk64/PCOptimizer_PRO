from __future__ import annotations

import os
import subprocess
import sys
import time

import psutil
import pytest
from PySide6.QtGui import QGuiApplication

from app.i18n import tr
from app.processes import (
    ProcessNotFound,
    ProcessService,
    ProtectedProcessError,
    protection_reason,
)
from app.processes.service import ProcessInfo
from app.ui.processes import ProcessPage


def test_list_includes_own_process() -> None:
    processes = ProcessService().list()
    assert processes
    pids = {p.pid for p in processes}
    assert os.getpid() in pids
    assert all(p.pid >= 0 and p.name for p in processes)


def test_top_by_memory_sorts_and_limits(monkeypatch) -> None:
    class FakeProc:
        def __init__(self, info):
            self.info = info

    infos = [
        {"pid": 1, "name": "small.exe", "memory_percent": 1.0, "memory_info": type("M", (), {"rss": 100})()},
        {"pid": 2, "name": "big.exe", "memory_percent": 9.0, "memory_info": type("M", (), {"rss": 900})()},
        {"pid": 0, "name": "System Idle Process", "memory_percent": 0.0, "memory_info": None},
    ]
    monkeypatch.setattr(psutil, "process_iter", lambda attrs, ad_value=None: [FakeProc(i) for i in infos])
    result = ProcessService().top_by_memory(2)
    assert [p.name for p in result] == ["big.exe", "small.exe"]


def test_details_of_own_process() -> None:
    info = ProcessService().details(os.getpid())
    assert info.pid == os.getpid()
    assert info.username
    assert info.exe
    assert info.protected_reason == "PCOptimizer PRO itself"
    assert info.uptime_seconds is not None


def test_protection_reason_rules() -> None:
    own = os.getpid()
    assert protection_reason(4, "", own)
    assert protection_reason(0, "", own)
    assert protection_reason(1234, "csrss.exe", own)
    assert protection_reason(1234, "System", own)
    assert protection_reason(own, "python.exe", own)
    assert protection_reason(1234, "chrome.exe", own) is None


def test_terminate_own_process_is_blocked() -> None:
    with pytest.raises(ProtectedProcessError):
        ProcessService().terminate(os.getpid())


def test_terminate_system_process_is_blocked() -> None:
    with pytest.raises(ProtectedProcessError):
        ProcessService().terminate(4)


def test_terminate_missing_pid_raises() -> None:
    with pytest.raises(ProcessNotFound):
        ProcessService().terminate(999_999)


def test_terminate_real_subprocess() -> None:
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        created = psutil.Process(child.pid).create_time()
        assert ProcessService().terminate(child.pid, create_time=created) is True
        child.wait(timeout=5)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)


def test_terminate_refuses_when_pid_was_reused(monkeypatch: pytest.MonkeyPatch) -> None:
    killed: list[str] = []

    class FakeProc:
        def create_time(self) -> float:
            return 200.0

        def name(self) -> str:
            return "other.exe"

        def exe(self) -> str:
            return r"C:\other.exe"

        def terminate(self) -> None:
            killed.append("terminate")

        def kill(self) -> None:
            killed.append("kill")

        def wait(self, timeout=None) -> None:
            return None

        def is_running(self) -> bool:
            return False

    monkeypatch.setattr("app.processes.service.psutil.Process", lambda pid: FakeProc())
    with pytest.raises(ProcessNotFound, match="replaced"):
        ProcessService().terminate(4242, create_time=100.0)
    assert killed == []


def test_terminate_returns_false_when_process_does_not_exit_in_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Regression: the handler used the non-existent psutil.TimeoutOccurred, so a
    # slow-to-exit process raised AttributeError instead of returning False.
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:

        def _never_exits(self, timeout=None):
            raise psutil.TimeoutExpired(timeout or 0, pid=self.pid)

        monkeypatch.setattr(psutil.Process, "wait", _never_exits)
        assert ProcessService().terminate(child.pid) is False
    finally:
        monkeypatch.undo()
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)


def _info(pid: int, name: str, protected: str | None = None, **overrides) -> ProcessInfo:
    values = dict(
        pid=pid,
        ppid=1,
        name=name,
        username="DIMAS\\user",
        status="running",
        cpu_percent=1.5,
        memory_percent=0.5,
        memory_bytes=10 * 1024**2,
        create_time=time.time() - 60,
        num_threads=4,
        exe="C:\\app\\app.exe",
        cmdline="C:\\app\\app.exe --flag",
        protected_reason=protected,
    )
    values.update(overrides)
    return ProcessInfo(**values)


class StubService:
    def __init__(self, rows: list[ProcessInfo]) -> None:
        self.rows = rows
        self.terminated: list[int] = []
        self.terminated_create_times: list[float | None] = []

    def list(self) -> list[ProcessInfo]:
        return list(self.rows)

    def details(self, pid: int) -> ProcessInfo:
        return next(r for r in self.rows if r.pid == pid)

    def terminate(
        self, pid: int, force: bool = False, *, create_time: float | None = None
    ) -> bool:
        info = self.details(pid)
        if info.protected_reason:
            raise ProtectedProcessError(info.protected_reason)
        self.terminated.append(pid)
        self.terminated_create_times.append(create_time)
        return True


class InteractivePage(ProcessPage):
    def __init__(self, service) -> None:
        super().__init__(service=service)
        self.warns: list[tuple[str, str]] = []

    def _ask_confirm(self, info: ProcessInfo) -> bool:
        return True

    def _warn(self, title: str, message: str) -> None:
        self.warns.append((title, message))


def _stub_page(qapp) -> tuple[InteractivePage, StubService]:
    service = StubService(
        [
            _info(500, "app.exe"),
            _info(4, "System", protected="Windows system process"),
            _info(600, "helper.exe"),
        ]
    )
    return InteractivePage(service), service


def test_page_refresh_populates_table(qapp) -> None:
    page, _service = _stub_page(qapp)
    page.refresh()
    assert page.table.rowCount() == 3
    assert page.count_label.text().startswith("3 processes")


def test_page_filter_narrows_rows(qapp) -> None:
    page, _service = _stub_page(qapp)
    page.refresh()
    page.filter.setText("app")
    assert page.table.rowCount() == 1
    page.filter.setText("no-such-thing")
    assert page.table.rowCount() == 0
    page.filter.setText("")
    assert page.table.rowCount() == 3


def test_page_context_menu_copies_process_name(qapp) -> None:
    page, _service = _stub_page(qapp)
    page.refresh()
    actions = page._context_menu.build_menu(0).actions()
    assert [action.text() for action in actions] == [
        tr("ctx_end"), tr("ctx_copy_name"), tr("ctx_copy_pid"), tr("ctx_copy_command")
    ]
    next(action for action in actions if action.text() == tr("ctx_copy_name")).trigger()
    assert QGuiApplication.clipboard().text() == "app.exe"


def test_page_selection_shows_details(qapp) -> None:
    page, _service = _stub_page(qapp)
    page.refresh()
    page._select_pid(500)
    assert "app.exe" in page.detail_name.text()
    assert "PID  500" == page.detail_rows["pid"].text()
    assert page.end_button.isEnabled()
    assert page.protected_badge.isHidden()


def test_page_protected_badge_and_blocked_end(qapp) -> None:
    page, service = _stub_page(qapp)
    page.refresh()
    page._select_pid(4)
    assert "PROTECTED" in page.protected_badge.text()
    page.end_selected()
    assert service.terminated == []
    assert page.warns


def test_page_end_process_flow(qapp) -> None:
    page, service = _stub_page(qapp)
    page.refresh()
    page._select_pid(600)
    page.end_selected()
    assert service.terminated == [600]
    assert service.terminated_create_times == [service.details(600).create_time]
    assert "Ended helper.exe" in page.status_label.text()


def test_page_detail_hint_fits_at_high_scale(qapp) -> None:
    from app.i18n.service import I18nService
    from app.ui import theme

    language = I18nService.instance()
    previous_language = language.current_language
    previous_scale = theme.UI_SCALE
    language.set_language("UA", emit=False)
    theme.set_ui_scale(150)
    try:
        page, _service = _stub_page(qapp)
        page.resize(1120, 680)
        page.show()
        qapp.processEvents()
        label = page.detail_name
        needed = label.heightForWidth(label.width())
        assert needed > 0
        assert label.height() >= needed
    finally:
        theme.set_ui_scale(previous_scale)
        language.set_language(previous_language, emit=False)


def test_real_service_page_lists_processes(qapp) -> None:
    page = ProcessPage()
    page.refresh()
    assert page.table.rowCount() > 0
    assert "processes" in page.count_label.text()


def test_details_request_last_selection_wins(qapp) -> None:
    service = StubService(
        [
            _info(500, "app.exe", cmdline="app first"),
            _info(600, "helper.exe", cmdline="helper second"),
        ]
    )
    page = InteractivePage(service)
    page.refresh()

    page._select_pid(500)
    assert page._want_pid == 500
    assert page._details_pid == 500
    first_task = page._details_task
    assert first_task is not None

    # While first details request is still in flight, switch selection.
    page._select_pid(600)
    assert page._want_pid == 600
    # A slow response for the old selection must not overwrite the new one.
    page._apply_details(_info(500, "app.exe", cmdline="app first"))
    assert "helper.exe" in page.detail_name.text()
    assert "PID  600" == page.detail_rows["pid"].text()

    # After the old task finishes, the page should fetch the latest selection.
    if page._details_task is not None:
        page._details_task.wait(2000)
    assert page._want_pid == 600
    page._apply_details(_info(600, "helper.exe", cmdline="helper second"))
    assert "helper.exe" in page.detail_name.text()
    assert "PID  600" == page.detail_rows["pid"].text()
    if page._details_task is not None:
        page._details_task.wait(2000)
