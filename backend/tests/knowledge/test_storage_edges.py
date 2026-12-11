"""Edge-case tests for safe knowledge filesystem storage."""

import io
import zipfile
from pathlib import Path

import pytest

from app.knowledge.storage import KnowledgeStorage, KnowledgeStorageError


def _storage(tmp_path: Path) -> KnowledgeStorage:
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    return storage


def _zip_bytes(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def test_reserved_windows_filename_is_prefixed(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    relative = storage.save_source("acme", "CON.txt", b"content")

    # Assert
    assert Path(relative).name.endswith("__CON.txt")
    assert storage.resolve_external(relative).read_bytes() == b"content"


def test_enterprise_component_falls_back_to_stable_name(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    first = storage.save_source("---", "doc.txt", b"one")
    second = storage.save_source("---", "other.txt", b"two")

    # Assert
    assert Path(first).parts[:2] == ("external", first.split("/")[1])
    assert first.split("/")[1].startswith("enterprise-")
    assert second.split("/")[1] == first.split("/")[1]


def test_save_source_rejects_symlinked_enterprise_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    storage = _storage(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    original_resolve = Path.resolve

    def resolving_outside(self: Path, *args: object, **kwargs: object) -> Path:
        if self.name == "acme" and self.parent.name == "external":
            return outside
        return original_resolve(self)

    monkeypatch.setattr(Path, "resolve", resolving_outside)

    # Act
    with pytest.raises(KnowledgeStorageError, match="escapes the external directory"):
        storage.save_source("acme", "doc.txt", b"content")

    # Assert
    assert list(outside.iterdir()) == []


def test_resolve_external_ignores_unresolvable_candidates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    storage = _storage(tmp_path)
    original_resolve = Path.resolve

    def flaky_resolve(self: Path, *args: object, **kwargs: object) -> Path:
        if self.name == "broken.txt":
            raise OSError("cannot resolve")
        return original_resolve(self)

    monkeypatch.setattr(Path, "resolve", flaky_resolve)

    # Act
    with pytest.raises(KnowledgeStorageError):
        storage.resolve_external("broken.txt")

    # Assert
    # Every candidate resolving with OSError must end in the safe storage error.


def test_iter_source_files_skips_directories_with_document_suffix(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    (storage.external_dir / "fake.txt").mkdir()

    # Act
    files = list(storage.iter_source_files())

    # Assert
    assert files == []


def test_iter_source_files_skips_unresolvable_and_outside_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    storage = _storage(tmp_path)
    (storage.external_dir / "broken.txt").write_text("broken", encoding="utf-8")
    (storage.external_dir / "escape.txt").write_text("escape", encoding="utf-8")
    (storage.external_dir / "kept.txt").write_text("kept", encoding="utf-8")
    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    original_resolve = Path.resolve

    def selective_resolve(self: Path, *args: object, **kwargs: object) -> Path:
        if self.name == "broken.txt":
            raise OSError("cannot resolve")
        if self.name == "escape.txt":
            return outside
        return original_resolve(self)

    monkeypatch.setattr(Path, "resolve", selective_resolve)

    # Act
    files = list(storage.iter_source_files())

    # Assert
    assert [path.name for path in files] == ["kept.txt"]


def test_processed_dir_for_rejects_non_positive_id(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    with pytest.raises(KnowledgeStorageError, match="positive"):
        storage.processed_dir_for(0)

    # Assert
    # Document ids start at one, so zero must be rejected.


def test_extract_zip_rejects_non_positive_size_limit(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    with pytest.raises(KnowledgeStorageError, match="size limit must be positive"):
        storage.extract_zip(1, _zip_bytes({"a.txt": b"x"}), max_uncompressed_bytes=0)

    # Assert
    assert not storage.processed_dir_for(1).exists()


def test_extract_zip_rejects_empty_archive(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w"):
        pass

    # Act
    with pytest.raises(KnowledgeStorageError, match="archive is empty"):
        storage.extract_zip(1, buffer.getvalue())

    # Assert
    assert not storage.processed_dir_for(1).exists()


def test_extract_zip_rejects_too_many_members(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    storage = _storage(tmp_path)
    monkeypatch.setattr("app.knowledge.storage.MAX_ARCHIVE_FILES", 2)

    # Act
    with pytest.raises(KnowledgeStorageError, match="too many files"):
        storage.extract_zip(1, _zip_bytes({"a.txt": b"a", "b.txt": b"b", "c.txt": b"c"}))

    # Assert
    assert not storage.processed_dir_for(1).exists()


def test_extract_zip_rejects_member_with_empty_name(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    with pytest.raises(KnowledgeStorageError, match="empty name"):
        storage.extract_zip(1, _zip_bytes({"": b"x"}))

    # Assert
    assert not storage.processed_dir_for(1).exists()


def test_extract_zip_rejects_unsafe_member_characters(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    with pytest.raises(KnowledgeStorageError, match="unsafe name"):
        storage.extract_zip(1, _zip_bytes({"a:b.txt": b"x"}))

    # Assert
    assert not storage.processed_dir_for(1).exists()


def test_extract_zip_skips_empty_relative_member(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    archive = _zip_bytes({".": b"ignored", "markdown.md": b"# Document"})

    # Act
    destination = storage.extract_zip(1, archive)

    # Assert
    assert destination == storage.processed_dir_for(1) / "mineru"
    assert (destination / "markdown.md").read_bytes() == b"# Document"


def test_extract_zip_creates_directory_members(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("images/", b"")
        archive.writestr("images/page.png", b"\x89PNG")

    # Act
    destination = storage.extract_zip(1, buffer.getvalue())

    # Assert
    assert (destination / "images").is_dir()
    assert (destination / "images" / "page.png").is_file()


def test_extract_zip_rejects_target_resolving_outside(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    storage = _storage(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    original_resolve = Path.resolve

    def resolving_outside(self: Path, *args: object, **kwargs: object) -> Path:
        if self.name == "markdown.md" and "mineru" in self.parts:
            return outside / "markdown.md"
        return original_resolve(self)

    monkeypatch.setattr(Path, "resolve", resolving_outside)

    # Act
    with pytest.raises(KnowledgeStorageError, match="escapes the target directory"):
        storage.extract_zip(1, _zip_bytes({"markdown.md": b"# Document"}))

    # Assert
    assert not storage.processed_dir_for(1).exists()


def test_extract_zip_rejects_only_directory_entries(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("images/", b"")

    # Act
    with pytest.raises(KnowledgeStorageError, match="no files"):
        storage.extract_zip(1, buffer.getvalue())

    # Assert
    assert not storage.processed_dir_for(1).exists()


def test_extract_zip_wraps_filesystem_errors(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    archive = _zip_bytes({"a": b"file", "a/b": b"nested"})

    # Act
    with pytest.raises(KnowledgeStorageError, match="Failed to extract"):
        storage.extract_zip(1, archive)

    # Assert
    assert not storage.processed_dir_for(1).exists()


def test_delete_processed_removes_regular_file(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    target = storage.processed_dir_for(5)
    target.write_bytes(b"stale artifact")

    # Act
    storage.delete_processed(5)

    # Assert
    assert not target.exists()


def test_iter_source_files_skips_non_regular_entries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    storage = _storage(tmp_path)
    (storage.external_dir / "pipe.txt").write_text("content", encoding="utf-8")
    (storage.external_dir / "kept.txt").write_text("kept", encoding="utf-8")
    original_is_file = Path.is_file

    def flaky_is_file(self: Path) -> bool:
        if self.name == "pipe.txt":
            return False
        return original_is_file(self)

    monkeypatch.setattr(Path, "is_file", flaky_is_file)

    # Act
    files = list(storage.iter_source_files())

    # Assert
    assert [path.name for path in files] == ["kept.txt"]


def test_preprocessed_dir_finds_batch_output(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    expected = storage.processed_dir / "notes" / "mineru"
    expected.mkdir(parents=True)

    # Act
    found = storage.preprocessed_dir_for("notes.md")

    # Assert
    assert found == expected


def test_preprocessed_dir_ignores_missing_output(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    found = storage.preprocessed_dir_for("notes.md")

    # Assert
    assert found is None


def test_preprocessed_dir_rejects_paths_outside_processed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    storage = _storage(tmp_path)
    outside = storage.base_dir / "outside" / "mineru"
    outside.mkdir(parents=True)
    monkeypatch.setattr("app.knowledge.storage.source_slug", lambda _name: "../outside")

    # Act
    found = storage.preprocessed_dir_for("notes.md")

    # Assert
    assert found is None


def test_preprocessed_dir_handles_resolve_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    storage = _storage(tmp_path)

    def failing_resolve(_self: Path) -> Path:
        raise OSError("unresolvable")

    monkeypatch.setattr(Path, "resolve", failing_resolve)

    # Act
    found = storage.preprocessed_dir_for("notes.md")

    # Assert
    assert found is None
