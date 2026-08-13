"""GSplatTools Nuke bootstrap.

Install this folder under ~/.nuke/GSplatTools and add:
    nuke.pluginAddPath('./GSplatTools')
to the user's ~/.nuke/init.py.
"""
from pathlib import Path
import platform
import nuke

_ROOT = Path(__file__).resolve().parent
_SYSTEM = platform.system()
_MACHINE = platform.machine().lower()
if _SYSTEM == "Windows":
    _PLATFORM_DIRS = ("windows-x86_64",)
elif _SYSTEM == "Linux":
    _PLATFORM_DIRS = ("linux-x86_64",)
elif _SYSTEM == "Darwin":
    _PLATFORM_DIRS = (
        "macos-arm64" if _MACHINE in ("arm64", "aarch64") else "macos-x86_64",
        "macos-universal",
    )
else:
    _PLATFORM_DIRS = ()

# Release packages place binaries under a platform-specific folder.  The legacy
# paths remain as a development fallback so existing Windows installations work.
_NATIVE_CANDIDATES = tuple(
    candidate
    for candidate in (
        *(_ROOT / "native" / "plugins" / directory for directory in _PLATFORM_DIRS),
        _ROOT / "native" / "build" / "Release",
        _ROOT / "native" / "build",
    )
    if candidate is not None
)

# The user's ~/.nuke/init.py already added _ROOT. Adding it again here
# recursively executes this package bootstrap and duplicates menu registration.
for _native in _NATIVE_CANDIDATES:
    if _native.is_dir():
        nuke.pluginAddPath(str(_native))

# Render callbacks must load from init.py: frame-server processes are headless
# and intentionally do not execute menu.py.
import gsplat_quality_callbacks  # noqa: E402,F401

print(
    "[GSplatTools] SOGImport v0.6.1 loaded (%s): %s"
    % (_SYSTEM, _ROOT)
)
