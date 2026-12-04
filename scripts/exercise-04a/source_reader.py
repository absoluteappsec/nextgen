"""Read bounded line ranges from an allowlisted, local fixture snapshot."""

import os
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

MAX_FILE_BYTES = 32 * 1024
MAX_OUTPUT_BYTES = 4 * 1024
TOOL_NAME = "read_fixture_source"


class ReadSourceInput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    artifact: str = Field(
        min_length=1, max_length=240,
        description="Exact fixture artifact ID or its repository-relative path using forward slashes.",
    )
    start_line: int | None = Field(default=None, description="First line, inclusive. Line numbers start at 1.")
    end_line: int | None = Field(default=None, description="Last line, inclusive. Omit to read to the end.")


ErrorCategory = Literal[
    "invalid_arguments", "outside_scope", "unknown_artifact", "unsupported_file",
    "unsafe_file", "missing_file", "unreadable_file", "file_too_large", "invalid_range",
    "output_too_large", "unknown_tool",
]


class SourceResult(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    status: Literal["ok", "error"]
    artifact_id: str | None = None
    path: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    total_lines: int | None = None
    content: str | None = None
    error_category: ErrorCategory | None = None


@dataclass(frozen=True)
class Fixture:
    id: str
    # This is the public repository-relative path, not an arbitrary OS path.
    path: str


@dataclass(frozen=True)
class Snapshot:
    content: str | None = None
    error: ErrorCategory | None = None


def outside_scope(selector: str) -> bool:
    posix = PurePosixPath(selector)
    windows = PureWindowsPath(selector)
    return bool(
        posix.is_absolute() or windows.anchor or posix.parts == ()
        or any(part in ("", ".", "..") for part in selector.split("/"))
        or any(character in selector for character in ("\\", ":", "\x00"))
    )


def snapshot_file(directory: Path, filename: str) -> Snapshot:
    path = directory / filename
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or path.resolve().parent != directory:
            return Snapshot(error="unsafe_file")
        if before.st_size > MAX_FILE_BYTES:
            return Snapshot(error="file_too_large")

        # The path is known before opening. Verify the handle before reading too.
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            opened = os.fstat(stream.fileno())
            if not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1 or not os.path.samestat(before, opened):
                return Snapshot(error="unsafe_file")
            data = stream.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            return Snapshot(error="file_too_large")
        # Match the cross-platform newline handling of the context benchmark.
        content = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        if not content.strip():
            return Snapshot(error="unsupported_file")
        return Snapshot(content=content)
    except FileNotFoundError:
        return Snapshot(error="missing_file")
    except (OSError, UnicodeError, ValueError):
        return Snapshot(error="unreadable_file")


class FixtureStore:
    """Snapshot explicitly registered fixtures. Model requests never open a path."""

    def __init__(self, directory: Path, repository_prefix: str, filenames: dict[str, str]):
        directory = directory.absolute()
        try:
            root = directory.resolve()
            expected = directory.parent.resolve() / directory.name
        except (OSError, RuntimeError):
            raise ValueError("The fixture root must be a real directory") from None
        if root != expected or not root.is_dir():
            raise ValueError("The fixture root must be a real directory")
        if outside_scope(repository_prefix):
            raise ValueError("The fixture prefix must be repository-relative")
        self.entries: dict[str, tuple[Fixture, Snapshot]] = {}
        self.ids_by_path: dict[str, str] = {}
        for artifact_id, filename in filenames.items():
            if outside_scope(filename) or "/" in filename:
                raise ValueError("Allowlisted fixtures must be direct children of the fixture root")
            fixture = Fixture(artifact_id, f"{repository_prefix}/{filename}")
            if fixture.path in self.ids_by_path:
                raise ValueError("Fixture paths must be unique")
            entry = (
                snapshot_file(root, filename)
                if Path(filename).suffix in (".py", ".md")
                else Snapshot(error="unsupported_file")
            )
            self.entries[artifact_id] = (fixture, entry)
            self.ids_by_path[fixture.path] = artifact_id

    def catalog(self) -> list[Fixture]:
        return [fixture for fixture, _ in self.entries.values()]

    def read(self, arguments: dict) -> SourceResult:
        try:
            request = ReadSourceInput.model_validate(arguments)
        except ValidationError:
            return SourceResult(status="error", error_category="invalid_arguments")
        if outside_scope(request.artifact):
            return SourceResult(status="error", error_category="outside_scope")
        artifact_id = self.ids_by_path.get(request.artifact, request.artifact)
        entry = self.entries.get(artifact_id)
        if entry is None:
            return SourceResult(status="error", error_category="unknown_artifact")

        fixture, snapshot = entry
        identity = {"artifact_id": fixture.id, "path": fixture.path}
        if snapshot.error is not None or snapshot.content is None:
            return SourceResult(status="error", error_category=snapshot.error or "unreadable_file", **identity)
        lines = snapshot.content.splitlines(keepends=True)
        start = 1 if request.start_line is None else request.start_line
        end = len(lines) if request.end_line is None else request.end_line
        if not 1 <= start <= end <= len(lines):
            return SourceResult(status="error", error_category="invalid_range", **identity)

        result = SourceResult(
            status="ok", start_line=start, end_line=end, total_lines=len(lines),
            content="".join(lines[start - 1 : end]), **identity,
        )
        if len(result.model_dump_json().encode("utf-8")) > MAX_OUTPUT_BYTES:
            return SourceResult(status="error", error_category="output_too_large", **identity)
        return result
