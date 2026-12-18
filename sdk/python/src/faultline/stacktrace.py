import os
import sysconfig
import traceback
from pathlib import Path
from types import TracebackType
from typing import Any

# Standard library paths to identify non-in-app frames
_STDLIB_PATHS: tuple[str, ...] = tuple(
    p
    for p in {
        sysconfig.get_path("stdlib"),
        sysconfig.get_path("platstdlib"),
    }
    if p
)

_PACKAGE_MARKERS: tuple[str, ...] = ("site-packages", "dist-packages")


def resolve_project_root(project_root: str | None = None) -> str:
    """Resolve the project root directory.

    Uses the explicit ``project_root`` if provided, otherwise walks up from the
    current working directory looking for a ``.git`` directory, falling back to
    ``os.getcwd()``.
    """
    if project_root:
        return os.path.abspath(project_root)

    cwd = Path.cwd().resolve()
    for candidate in (cwd, *cwd.parents):
        if (candidate / ".git").exists():
            return str(candidate)

    return str(cwd)


def normalize_frame_path(filename: str, project_root: str | None = None) -> str:
    """Normalize a stack frame file path to avoid leaking host/user prefixes.

    - Synthetic frames (e.g. ``<frozen ...>``, ``<string>``) are returned as-is.
    - Third-party package paths are stripped up to ``site-packages/`` or ``dist-packages/``.
    - Project files under ``project_root`` are made relative to ``project_root``.
    - Standard library paths are stripped to ``<stdlib_dir>/<relpath>``.
    - Separators are normalized to forward slashes.
    """
    if not filename or filename.startswith("<"):
        return filename

    normalized = os.path.normpath(filename)
    posix_path = normalized.replace("\\", "/")

    # Strip virtualenv/system prefix for third-party packages
    for marker in _PACKAGE_MARKERS:
        token = f"/{marker}/"
        idx = posix_path.find(token)
        if idx != -1:
            return posix_path[idx + 1 :]

    # Strip project root prefix for in-app frames
    effective_root = project_root or resolve_project_root()
    norm_root = os.path.normpath(os.path.abspath(effective_root))
    try:
        if os.path.commonpath([norm_root, normalized]) == norm_root:
            rel = os.path.relpath(normalized, norm_root)
            return rel.replace("\\", "/")
    except ValueError:
        # Different drives on Windows
        pass

    # Strip stdlib prefix
    for stdlib_path in _STDLIB_PATHS:
        norm_stdlib = os.path.normpath(stdlib_path)
        try:
            if os.path.commonpath([norm_stdlib, normalized]) == norm_stdlib:
                rel = os.path.relpath(normalized, norm_stdlib)
                stdlib_name = os.path.basename(norm_stdlib)
                return f"{stdlib_name}/{rel}".replace("\\", "/")
        except ValueError:
            pass

    return posix_path


def is_in_app(filename: str) -> bool:
    """Determine if a filename belongs to application code rather than stdlib or dependencies."""
    if not filename or filename.startswith("<"):
        return False

    # Check for virtualenv or global site-packages
    if "site-packages" in filename or "dist-packages" in filename:
        return False

    # Check for SDK internal code
    if "/faultline/" in filename or filename.endswith("/faultline"):
        return False

    # Check for Python standard library
    for stdlib_path in _STDLIB_PATHS:
        if filename.startswith(stdlib_path):
            return False

    return True


def extract_stack_frames(
    tb_or_exc: BaseException | TracebackType | None = None,
    max_frames: int = 100,
    project_root: str | None = None,
) -> list[dict[str, Any]]:
    """Extract a list of normalized stack frame dictionaries from a traceback or exception.

    Caps frames at max_frames (keeping the innermost/most recent calls).
    Each frame contains:
      - file: str (max 1000)
      - function: str (max 255)
      - line: int | None
      - in_app: bool
    """
    tb: TracebackType | None = None
    if isinstance(tb_or_exc, BaseException):
        tb = tb_or_exc.__traceback__
    elif isinstance(tb_or_exc, TracebackType):
        tb = tb_or_exc

    if tb is not None:
        raw_frames = traceback.extract_tb(tb)
    else:
        # Fallback to current stack if no traceback provided
        raw_frames = traceback.extract_stack()[:-1]

    effective_root = resolve_project_root(project_root)

    frames: list[dict[str, Any]] = []
    for frame in raw_frames:
        raw_filename = frame.filename or ""
        function = frame.name or ""
        line = frame.lineno
        normalized_file = normalize_frame_path(raw_filename, project_root=effective_root)

        frames.append(
            {
                "file": normalized_file[-1000:],
                "function": function[:255],
                "line": line if (line is not None and line >= 0) else None,
                "in_app": is_in_app(raw_filename),
            }
        )

    if len(frames) > max_frames:
        # Keep innermost frames (call site)
        frames = frames[-max_frames:]

    return frames
