"""Tests for safe knowledge filesystem storage and ZIP extraction."""

from __future__ import annotations

import io
import stat
import zipfile
from pathlib import Path

import pytest

from app.knowledge.storage import KnowledgeStorage, KnowledgeStorageError


def _zip_bytes(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _zip_with_symlink(name: str, target: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        info = zipfile.ZipInfo(name)
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(info, target)
    return buffer.getvalue()


def _storage(tmp_path: Path) -> KnowledgeStorage:
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    return storage


def test_save_source_sanitizes_name_and_stays_inside_external(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    relative = storage.save_source("enterprise-1", "../../My Report.PDF", b"%PDF-1.7 test")

    # Assert
    assert storage.external_dir.is_dir()
    assert storage.processed_dir.is_dir()
    assert relative.startswith("external/enterprise-1/")
    assert ".." not in relative
    assert relative.endswith(".pdf")

    saved = storage.resolve_external(relative)
    assert saved.is_file()
    assert saved.read_bytes() == b"%PDF-1.7 test"
    assert saved.is_relative_to(storage.external_dir.resolve())


def test_save_source_sanitizes_malicious_enterprise_and_filename(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    nested = storage.save_source("../../evil", "..\\..\\doc.txt", b"hello")

    # Assert
    assert ".." not in nested
    assert storage.resolve_external(nested).read_bytes() == b"hello"


@pytest.mark.parametrize(
    ("enterprise_id", "filename"),
    [
        ("enterprise-1", "malware.exe"),
        ("   ", "doc.txt"),
        ("enterprise-1", ""),
    ],
)
def test_save_source_rejects_unsupported_or_blank_input(
    tmp_path: Path, enterprise_id: str, filename: str
) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    with pytest.raises(KnowledgeStorageError):
        storage.save_source(enterprise_id, filename, b"x")

    # Assert
    # pytest.raises above is the check: an unsafe name/extension must be rejected.


@pytest.mark.parametrize("path_kind", ["relative", "absolute", "empty"])
def test_resolve_external_rejects_escapes(tmp_path: Path, path_kind: str) -> None:
    # Arrange
    storage = _storage(tmp_path)
    if path_kind == "relative":
        candidate = "../outside.txt"
    elif path_kind == "absolute":
        candidate = str((tmp_path / "outside.txt").resolve())
    else:
        candidate = ""

    # Act
    with pytest.raises(KnowledgeStorageError):
        storage.resolve_external(candidate)

    # Assert
    # pytest.raises above is the check: every escape attempt must be rejected.


def test_iter_source_files_lists_supported_documents(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    storage.save_source("ent", "doc.txt", b"hello")
    (storage.external_dir / "notes.md").write_text("notes", encoding="utf-8")
    nested = storage.external_dir / "nested"
    nested.mkdir()
    (nested / "deep.txt").write_text("deep", encoding="utf-8")
    (storage.external_dir / "image.png").write_bytes(b"png")

    # Act
    files = list(storage.iter_source_files())

    # Assert
    names = {path.name for path in files}
    assert len(files) == 3
    assert {"notes.md", "deep.txt"} <= names
    assert any(name.endswith("_doc.txt") for name in names)
    assert "image.png" not in names
    assert all(path.is_relative_to(storage.external_dir.resolve()) for path in files)


def test_symlink_escape_is_ignored_and_rejected(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    link = storage.external_dir / "escape.txt"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("symlinks are not supported on this platform")

    # Act
    with pytest.raises(KnowledgeStorageError):
        storage.resolve_external("escape.txt")

    # Assert
    assert "escape.txt" not in {path.name for path in storage.iter_source_files()}


def test_extract_zip_rejects_unsafe_members(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    unsafe_entries: list[dict[str, bytes]] = [
        {"../escape.txt": b"x"},
        {"/absolute.txt": b"x"},
        {"..\\escape.txt": b"x"},
        {"nested/../../escape.txt": b"x"},
    ]

    # Act
    for entries in unsafe_entries:
        with pytest.raises(KnowledgeStorageError):
            storage.extract_zip(1, _zip_bytes(entries))

    # Assert
    assert not storage.processed_dir_for(1).exists()
    assert not (tmp_path / "escape.txt").exists()


def test_extract_zip_rejects_symlink_member(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    with pytest.raises(KnowledgeStorageError):
        storage.extract_zip(2, _zip_with_symlink("link.txt", "/etc/passwd"))

    # Assert
    assert not storage.processed_dir_for(2).exists()


def test_extract_zip_writes_processed_layout(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    archive = _zip_bytes(
        {
            "structured_content.json": b'{"pages": []}',
            "markdown.md": b"# Title",
            "images/page_0_image_0.png": b"\x89PNG",
        }
    )

    # Act
    target = storage.extract_zip(7, archive)

    # Assert
    assert target == storage.processed_dir_for(7) / "mineru"
    assert (target / "structured_content.json").read_bytes() == b'{"pages": []}'
    assert (target / "images" / "page_0_image_0.png").is_file()


def test_extract_zip_replaces_previous_processed_layout(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    target = storage.extract_zip(7, _zip_bytes({"structured_content.json": b'{"pages": []}'}))

    # Act
    replaced = storage.extract_zip(7, _zip_bytes({"markdown.md": b"# New"}))

    # Assert
    assert replaced == target
    assert not (target / "structured_content.json").exists()
    assert (target / "markdown.md").read_bytes() == b"# New"


def test_delete_processed_removes_layout(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    storage.extract_zip(7, _zip_bytes({"markdown.md": b"# New"}))

    # Act
    storage.delete_processed(7)

    # Assert
    assert not storage.processed_dir_for(7).exists()


def test_delete_processed_is_idempotent(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    storage.extract_zip(7, _zip_bytes({"markdown.md": b"# New"}))
    storage.delete_processed(7)

    # Act
    storage.delete_processed(7)

    # Assert
    # Deleting an already absent layout must not raise.


def test_extract_zip_enforces_uncompressed_limit(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    big_archive = _zip_bytes({"large.bin": b"x" * 4096})

    # Act
    with pytest.raises(KnowledgeStorageError):
        storage.extract_zip(8, big_archive, max_uncompressed_bytes=100)

    # Assert
    assert not storage.processed_dir_for(8).exists()


def test_extract_zip_rejects_invalid_archive(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    with pytest.raises(KnowledgeStorageError):
        storage.extract_zip(9, b"definitely not a zip archive")

    # Assert
    assert not storage.processed_dir_for(9).exists()
