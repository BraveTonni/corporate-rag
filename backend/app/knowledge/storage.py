"""Safe filesystem storage for source documents and MinerU result archives."""

from __future__ import annotations

import hashlib
import io
import os
import re
import shutil
import stat
import zipfile
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

ALLOWED_EXTENSIONS = frozenset({".pdf", ".docx", ".xlsx", ".pptx", ".html", ".htm", ".md", ".txt"})
"""Source document extensions the knowledge base can ingest."""

MINERU_SUBDIR = "mineru"
"""Directory inside ``processed/{document_id}/`` that holds extracted MinerU files."""

MAX_ARCHIVE_FILES = 10_000
"""Upper bound on entries in a MinerU archive, to avoid inode bombs."""

_UNSAFE_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_UNSAFE_ENTERPRISE_CHARS = re.compile(r"[^A-Za-z0-9._-]+")
_WHITESPACE = re.compile(r"\s+")
_WINDOWS_RESERVED_NAMES = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{index}" for index in range(1, 10)}
    | {f"lpt{index}" for index in range(1, 10)}
)


def source_slug(filename: str) -> str:
    """Return the stable stem used for pre-computed MinerU output directories.

    The batch runner in ``scripts/mineru_batch.py`` uses the same algorithm, so
    already processed results can be registered without running MinerU again.
    """
    stem = Path(str(filename)).stem
    slug = _UNSAFE_FILENAME_CHARS.sub("_", stem)
    slug = _WHITESPACE.sub("_", slug.strip())
    slug = re.sub(r"_{2,}", "_", slug).strip("._")
    return slug or "document"


class KnowledgeStorageError(ValueError):
    """Raised when a storage operation cannot be performed safely."""


def _safe_filename(filename: str) -> str:
    """Return a filesystem-safe basename that keeps an allowed extension."""
    raw = str(filename or "").strip()
    name = re.split(r"[\\/]", raw)[-1] if raw else ""
    name = _UNSAFE_FILENAME_CHARS.sub("_", name)
    name = _WHITESPACE.sub("_", name).strip(" ._")
    if not name:
        raise KnowledgeStorageError("Filename must not be empty")

    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise KnowledgeStorageError("Unsupported document extension")

    stem = name[: -len(suffix)].strip(" ._") if suffix else name.strip(" ._")
    stem = stem[:80].strip(" ._") or "document"
    if stem.lower() in _WINDOWS_RESERVED_NAMES:
        stem = f"_{stem}"
    return f"{stem}{suffix}"


def _safe_enterprise_component(enterprise_id: str) -> str:
    """Return a collision-resistant directory component for an enterprise."""
    value = str(enterprise_id or "").strip()
    if not value:
        raise KnowledgeStorageError("Enterprise id must not be empty")

    component = _UNSAFE_ENTERPRISE_CHARS.sub("_", value).strip("._-")
    if not component:
        component = "enterprise"
    if component != value:
        digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]
        component = f"{component}-{digest}"
    return component[:96]


def _safe_zip_parts(info: zipfile.ZipInfo) -> tuple[str, ...]:
    """Validate one archive member and return its safe relative path parts."""
    name = info.filename
    if not name:
        raise KnowledgeStorageError("Archive member has an empty name")

    normalized = name.replace("\\", "/")
    if normalized.startswith("/"):
        raise KnowledgeStorageError("Archive member has an absolute path")

    pure = PurePosixPath(normalized)
    if pure.is_absolute():  # pragma: no cover - already covered by the prefix check.
        raise KnowledgeStorageError("Archive member has an absolute path")

    parts = tuple(part for part in pure.parts if part not in ("", "."))
    if not parts:
        return ()
    for part in parts:
        if part == "..":
            raise KnowledgeStorageError("Archive member escapes the target directory")
        if ":" in part or any(ord(char) < 32 for char in part):
            raise KnowledgeStorageError("Archive member has an unsafe name")

    mode = info.external_attr >> 16
    if mode and stat.S_ISLNK(mode):
        raise KnowledgeStorageError("Archive member is a symbolic link")
    return parts


class KnowledgeStorage:
    """Owns the ``knowledge/external`` and ``knowledge/processed`` layout."""

    def __init__(self, base_dir: Path) -> None:
        self._base_dir = Path(base_dir).expanduser().resolve()

    @property
    def base_dir(self) -> Path:
        """Root knowledge directory."""
        return self._base_dir

    @property
    def external_dir(self) -> Path:
        """Directory with immutable source documents."""
        return self._base_dir / "external"

    @property
    def processed_dir(self) -> Path:
        """Directory with generated MinerU output."""
        return self._base_dir / "processed"

    def ensure_layout(self) -> None:
        """Create the external and processed directories when missing."""
        self.external_dir.mkdir(parents=True, exist_ok=True)
        self.processed_dir.mkdir(parents=True, exist_ok=True)

    def save_source(self, enterprise_id: str, filename: str, content: bytes) -> str:
        """Persist a source document and return its path relative to the base dir."""
        self.ensure_layout()
        safe_name = _safe_filename(filename)
        data = bytes(content)
        digest = hashlib.sha256(data).hexdigest()
        directory = self.external_dir / _safe_enterprise_component(enterprise_id)
        directory.mkdir(parents=True, exist_ok=True)

        if not directory.resolve().is_relative_to(self.external_dir.resolve()):
            raise KnowledgeStorageError("Source path escapes the external directory")

        destination = directory / f"{digest}_{safe_name}"
        destination.write_bytes(data)
        return destination.relative_to(self._base_dir).as_posix()

    def resolve_external(self, relative_path: str) -> Path:
        """Resolve a stored source path and guarantee it stays inside external/.

        Accepts paths relative to the knowledge directory (as returned by
        :meth:`save_source`) and plain paths relative to ``external/``.
        """
        raw_value = str(relative_path or "").strip()
        if not raw_value:
            raise KnowledgeStorageError("Relative path must not be empty")

        raw = Path(raw_value)
        if raw.is_absolute() or raw.drive:
            raise KnowledgeStorageError("Path must be relative to the external directory")

        external_root = self.external_dir.resolve()
        for candidate in (self._base_dir / raw, self.external_dir / raw):
            try:
                resolved = candidate.resolve()
            except OSError:
                continue
            if resolved == external_root or resolved.is_relative_to(external_root):
                return resolved
        raise KnowledgeStorageError("Path escapes the external directory")

    def restore_source(self, relative_path: str, content: bytes) -> Path:
        """Restore a source file from durable storage into the local cache."""
        target = self.resolve_external(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(bytes(content))
        return target

    def iter_source_files(self) -> Iterator[Path]:
        """Yield regular source files inside external/ without following symlinks."""
        self.ensure_layout()
        root = self.external_dir
        resolved_root = root.resolve()
        files: list[Path] = []

        for current_dir, dirnames, filenames in os.walk(root, followlinks=False):
            current_path = Path(current_dir)
            dirnames[:] = sorted(
                name for name in dirnames if not (current_path / name).is_symlink()
            )
            for filename in sorted(filenames):
                candidate = current_path / filename
                if candidate.is_symlink() or not candidate.is_file():
                    continue
                if candidate.suffix.lower() not in ALLOWED_EXTENSIONS:
                    continue
                try:
                    resolved = candidate.resolve()
                except OSError:
                    continue
                if not resolved.is_relative_to(resolved_root):
                    continue
                files.append(resolved)

        return iter(sorted(files, key=lambda path: path.as_posix()))

    def processed_dir_for(self, document_id: int) -> Path:
        """Return ``processed/{document_id}`` for a persisted document."""
        if document_id < 1:
            raise KnowledgeStorageError("Document id must be positive")
        return self.processed_dir / str(document_id)

    def preprocessed_dir_for(self, filename: str) -> Path | None:
        """Return a batch-generated ``processed/<slug>/mineru`` directory if it exists."""
        candidate = self.processed_dir / source_slug(filename) / MINERU_SUBDIR
        try:
            resolved = candidate.resolve()
        except OSError:
            return None
        if not resolved.is_relative_to(self.processed_dir.resolve()):
            return None
        return candidate if candidate.is_dir() else None


    def extract_zip(
        self,
        document_id: int,
        archive: bytes,
        max_uncompressed_bytes: int = 500_000_000,
    ) -> Path:
        """Safely extract a MinerU ZIP archive into ``processed/{id}/mineru``."""
        if max_uncompressed_bytes <= 0:
            raise KnowledgeStorageError("Uncompressed size limit must be positive")

        self.ensure_layout()
        container = self.processed_dir_for(document_id)
        destination = container / MINERU_SUBDIR
        self._remove_path(container)
        destination.mkdir(parents=True, exist_ok=True)
        resolved_destination = destination.resolve()

        try:
            with zipfile.ZipFile(io.BytesIO(bytes(archive))) as zip_file:
                infos = zip_file.infolist()
                if not infos:
                    raise KnowledgeStorageError("MinerU archive is empty")
                if len(infos) > MAX_ARCHIVE_FILES:
                    raise KnowledgeStorageError("MinerU archive contains too many files")

                declared_total = sum(info.file_size for info in infos if not info.is_dir())
                if declared_total > max_uncompressed_bytes:
                    raise KnowledgeStorageError(
                        "MinerU archive exceeds the uncompressed size limit"
                    )

                actual_total = 0
                extracted_files = 0
                for info in infos:
                    parts = _safe_zip_parts(info)
                    if not parts:
                        continue
                    target = destination.joinpath(*parts)
                    if not target.resolve().is_relative_to(resolved_destination):
                        raise KnowledgeStorageError("Archive member escapes the target directory")
                    if info.is_dir():
                        target.mkdir(parents=True, exist_ok=True)
                        continue

                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zip_file.open(info) as source, target.open("wb") as output:
                        while chunk := source.read(64 * 1024):
                            actual_total += len(chunk)
                            if actual_total > max_uncompressed_bytes:  # pragma: no cover
                                # Defensive: a lying central directory may under-report sizes.
                                raise KnowledgeStorageError(
                                    "MinerU archive exceeds the uncompressed size limit"
                                )
                            output.write(chunk)
                    extracted_files += 1

                if not extracted_files:
                    raise KnowledgeStorageError("MinerU archive contains no files")
        except KnowledgeStorageError:
            self._remove_path(container)
            raise
        except (zipfile.BadZipFile, zipfile.LargeZipFile):
            self._remove_path(container)
            raise KnowledgeStorageError("Invalid MinerU archive") from None
        except OSError:
            self._remove_path(container)
            raise KnowledgeStorageError("Failed to extract MinerU archive") from None

        return destination

    def delete_processed(self, document_id: int) -> None:
        """Remove generated MinerU output for a document, if present."""
        self._remove_path(self.processed_dir_for(document_id))

    @staticmethod
    def _remove_path(path: Path) -> None:
        """Remove a file, symlink or directory tree without raising if absent."""
        if path.is_symlink() or path.is_file():
            path.unlink(missing_ok=True)
        elif path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
