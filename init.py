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
_NUKE_MAJOR = int(getattr(nuke, "NUKE_VERSION_MAJOR", 0))
_NUKE_MINOR = int(getattr(nuke, "NUKE_VERSION_MINOR", 0))
_NUKE_ABI = f"nuke-{_NUKE_MAJOR}.{_NUKE_MINOR}"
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

# Prefer binaries compiled for the running Nuke ABI. Legacy locations are used
# only when no version-specific package exists, preventing a 17.0 DLL from being
# loaded into 17.1 (or vice versa).
_VERSIONED_NATIVE = tuple(
    _ROOT / "native" / "plugins" / _NUKE_ABI / directory
    for directory in _PLATFORM_DIRS
)
if any(path.is_dir() for path in _VERSIONED_NATIVE):
    _NATIVE_CANDIDATES = _VERSIONED_NATIVE
else:
    _NATIVE_CANDIDATES = tuple(
        (
            *(_ROOT / "native" / "plugins" / directory for directory in _PLATFORM_DIRS),
            _ROOT / "native" / "build" / "Release",
            _ROOT / "native" / "build",
        )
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
    "[GSplatTools] SOGImport v0.6.3 loaded (%s, Nuke %d.%d): %s"
    % (_SYSTEM, _NUKE_MAJOR, _NUKE_MINOR, _ROOT)
)
