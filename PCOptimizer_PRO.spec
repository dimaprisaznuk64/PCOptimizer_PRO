# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

root = Path(SPECPATH)
lhm_dlls = sorted((root / "assets" / "lib" / "lhm").glob("*.dll"))

a = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    binaries=[(str(dll), "lib/lhm") for dll in lhm_dlls],
    datas=[
        (str(root / "assets" / "fonts"), "assets/fonts"),
        (str(root / "assets" / "lib" / "lhm" / "LICENSE-LibreHardwareMonitor.txt"), "lib/lhm"),
    ],
    hiddenimports=[
        "wmi",
        "win32com",
        "win32com.client",
        "pythoncom",
        "pywintypes",
        "pynvml",
        "clr",
        "clr_loader",
        "pythonnet",
        "PySide6.QtPrintSupport",
        "PySide6.QtPdf",
        "app.reports.pdf",
        "app.overlay",
        "app.overlay.hotkey",
        "app.overlay.widget",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc"],
    noarchive=False,
    optimize=1,
)

_QT_UNUSED_DLLS = {
    "PySide6\\opengl32sw.dll",
    "PySide6\\Qt6VirtualKeyboard.dll",
    "PySide6\\Qt6Quick.dll",
    "PySide6\\Qt6Qml.dll",
    "PySide6\\Qt6QmlModels.dll",
    "PySide6\\Qt6QmlMeta.dll",
    "PySide6\\Qt6QmlWorkerScript.dll",
    "PySide6\\Qt6OpenGL.dll",
    "PySide6\\Qt6Svg.dll",
}
_QT_KEEP_PLUGINS = {
    "PySide6\\plugins\\platforms\\qwindows.dll",
    "PySide6\\plugins\\platforms\\qoffscreen.dll",
    "PySide6\\plugins\\platforms\\qminimal.dll",
    "PySide6\\plugins\\styles\\qmodernwindowsstyle.dll",
    "PySide6\\plugins\\imageformats\\qjpeg.dll",
    "PySide6\\plugins\\imageformats\\qico.dll",
    "PySide6\\plugins\\tls\\qschannelbackend.dll",
    "PySide6\\plugins\\tls\\qopensslbackend.dll",
    "PySide6\\plugins\\tls\\qcertonlybackend.dll",
    "PySide6\\plugins\\networkinformation\\qnetworklistmanager.dll",
}
_QT_KEEP_TRANSLATIONS = {
    "PySide6\\translations\\qtbase_en.qm",
    "PySide6\\translations\\qtbase_uk.qm",
}


def _prune_unused_qt():
    a.binaries = [
        item for item in a.binaries
        if item[0].replace("/", "\\") not in _QT_UNUSED_DLLS
        and (
            not item[0].replace("/", "\\").startswith("PySide6\\plugins\\")
            or item[0].replace("/", "\\") in _QT_KEEP_PLUGINS
        )
    ]
    a.datas = [
        item for item in a.datas
        if not item[0].replace("/", "\\").startswith("PySide6\\translations\\")
        or item[0].replace("/", "\\") in _QT_KEEP_TRANSLATIONS
    ]


_prune_unused_qt()

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PCOptimizer_PRO",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(root / "assets" / "app.ico"),
    version=str(root / "assets" / "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="PCOptimizer_PRO",
)
