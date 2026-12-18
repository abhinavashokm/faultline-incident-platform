import sysconfig
import uuid
from datetime import datetime
from pathlib import Path

from faultline.event import build_error_event, build_message_event, normalize_environment
from faultline.stacktrace import (
    extract_stack_frames,
    is_in_app,
    normalize_frame_path,
    resolve_project_root,
)


def test_is_in_app():
    assert is_in_app("/home/user/app/main.py") is True
    assert is_in_app("/home/user/.venv/lib/python3.12/site-packages/fastapi/main.py") is False
    assert is_in_app("<frozen importlib._bootstrap>") is False
    assert is_in_app("/faultline/event.py") is False


def test_extract_stack_frames():
    def inner():
        raise ValueError("inner failure")

    def outer():
        inner()

    try:
        outer()
    except ValueError as exc:
        frames = extract_stack_frames(exc)

    assert len(frames) >= 2
    assert frames[-1]["function"] == "inner"
    assert "test_event.py" in frames[-1]["file"]
    assert frames[-1]["line"] is not None
    assert frames[-1]["in_app"] is True


def test_build_error_event():
    try:
        raise RuntimeError("Something went wrong")
    except RuntimeError as exc:
        event = build_error_event(
            exc,
            release="v1.2.3",
            environment="Production",
            service="order-service",
            route_template="/orders/{id}",
            http_method="get",
            status_code=500,
        )

    # Validate UUID
    uuid.UUID(event["event_id"])
    # Validate timestamp
    datetime.fromisoformat(event["occurred_at"])

    assert event["exception_type"] == "RuntimeError"
    assert event["message"] == "Something went wrong"
    assert event["event_type"] == "error"
    assert event["level"] == "error"
    assert event["release"] == "v1.2.3"
    assert event["environment"] == "production"
    assert event["service"] == "order-service"
    assert event["route_template"] == "/orders/{id}"
    assert event["http_method"] == "GET"
    assert event["status_code"] == 500
    assert "project_id" not in event
    assert "workspace_id" not in event
    assert isinstance(event["stack_frames"], list)
    assert len(event["stack_frames"]) > 0


def test_build_message_event():
    event = build_message_event(
        "User reached rate limit threshold",
        level="warning",
        release="v1.0.0",
        environment="staging",
    )

    uuid.UUID(event["event_id"])
    assert event["event_type"] == "message"
    assert event["level"] == "warning"
    assert event["message"] == "User reached rate limit threshold"
    assert event["exception_type"] == "Message"
    assert event["environment"] == "staging"


def test_event_string_truncation():
    huge_msg = "x" * 5000
    try:
        raise ValueError(huge_msg)
    except ValueError as exc:
        event = build_error_event(exc)

    assert len(event["message"]) == 2000


def test_normalize_environment():
    assert normalize_environment("Production_US-East") == "production_us-east"
    assert normalize_environment("prod.server#1") == "prod-server-1"
    assert normalize_environment("") is None


def test_normalize_frame_path_strips_project_root(tmp_path: Path):
    project_root = tmp_path / "faultline-demo"
    project_root.mkdir()
    file_path = project_root / "app" / "chaos_shop.py"

    assert (
        normalize_frame_path(str(file_path), project_root=str(project_root)) == "app/chaos_shop.py"
    )
    assert (
        normalize_frame_path(str(project_root / "chaos_shop.py"), project_root=str(project_root))
        == "chaos_shop.py"
    )
    # Sibling directory sharing a prefix must not be stripped
    sibling = tmp_path / "faultline-demo-other" / "main.py"
    assert normalize_frame_path(str(sibling), project_root=str(project_root)) == str(
        sibling
    ).replace("\\", "/")


def test_normalize_frame_path_strips_site_packages_and_stdlib():
    assert (
        normalize_frame_path(
            "/home/user/.venv/lib/python3.12/site-packages/fastapi/routing.py",
            project_root="/home/user/app",
        )
        == "site-packages/fastapi/routing.py"
    )
    assert (
        normalize_frame_path(
            "/usr/lib/python3/dist-packages/urllib3/poolmanager.py",
            project_root="/home/user/app",
        )
        == "dist-packages/urllib3/poolmanager.py"
    )
    stdlib = sysconfig.get_path("stdlib")
    assert stdlib
    stdlib_file = str(Path(stdlib) / "json" / "__init__.py")
    assert (
        normalize_frame_path(stdlib_file, project_root="/home/user/app")
        == f"{Path(stdlib).name}/json/__init__.py"
    )
    assert normalize_frame_path("<frozen importlib._bootstrap>") == "<frozen importlib._bootstrap>"


def test_resolve_project_root_detects_git_root(tmp_path: Path, monkeypatch):
    repo_root = tmp_path / "repo"
    nested = repo_root / "services" / "api"
    nested.mkdir(parents=True)
    (repo_root / ".git").mkdir()

    monkeypatch.chdir(nested)
    assert resolve_project_root() == str(repo_root)

    explicit = tmp_path / "custom"
    assert resolve_project_root(str(explicit)) == str(explicit)


def test_extract_stack_frames_uses_relative_path(tmp_path: Path):
    def boom():
        raise ValueError("boom")

    try:
        boom()
    except ValueError as exc:
        frames = extract_stack_frames(exc)

    assert not frames[-1]["file"].startswith("/")
    assert frames[-1]["file"].endswith("tests/unit/test_event.py")
