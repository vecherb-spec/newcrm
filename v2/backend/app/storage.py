from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


@dataclass(frozen=True)
class StoredFile:
    key: str
    size: int
    sha256: str
    content_type: str | None = None


class FileStorage(Protocol):
    def put(self, key: str, data: bytes, content_type: str | None = None) -> StoredFile: ...

    def get(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...

    def get_meta(self, key: str) -> StoredFile: ...


class QuotaExceeded(RuntimeError):
    pass


class LocalFileStorage:
    def __init__(self, root: str | Path, quota_bytes: int) -> None:
        self.root = Path(root)
        self.quota_bytes = quota_bytes
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        clean = Path(key)
        if clean.is_absolute() or ".." in clean.parts:
            raise ValueError("invalid storage key")
        path = (self.root / clean).resolve()
        if not str(path).startswith(str(self.root.resolve())):
            raise ValueError("invalid storage key")
        return path

    def used_bytes(self) -> int:
        total = 0
        for dirpath, _, filenames in os.walk(self.root):
            for name in filenames:
                total += (Path(dirpath) / name).stat().st_size
        return total

    def put(self, key: str, data: bytes, content_type: str | None = None) -> StoredFile:
        if self.used_bytes() + len(data) > self.quota_bytes:
            raise QuotaExceeded("Превышена квота локального хранилища")
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        meta = path.with_suffix(path.suffix + ".meta")
        meta.write_text(f"{content_type or ''}\n{digest}\n{len(data)}\n", encoding="utf-8")
        return StoredFile(key=key, size=len(data), sha256=digest, content_type=content_type)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.exists():
            path.unlink()
        meta = path.with_suffix(path.suffix + ".meta")
        if meta.exists():
            meta.unlink()

    def get_meta(self, key: str) -> StoredFile:
        path = self._path(key)
        data = path.read_bytes()
        content_type = None
        digest = hashlib.sha256(data).hexdigest()
        meta = path.with_suffix(path.suffix + ".meta")
        if meta.is_file():
            lines = meta.read_text(encoding="utf-8").splitlines()
            content_type = lines[0] or None
            if len(lines) > 1 and lines[1]:
                digest = lines[1]
        return StoredFile(key=key, size=len(data), sha256=digest, content_type=content_type)


class YandexDiskStorage:
    """REST provider stub. Business logic talks only to FileStorage."""

    def __init__(self, token: str, quota_bytes: int) -> None:
        self.token = token
        self.quota_bytes = quota_bytes

    def put(self, key: str, data: bytes, content_type: str | None = None) -> StoredFile:
        raise RuntimeError("Яндекс Диск выключен: включите провайдер в Настройки → Интеграции")

    def get(self, key: str) -> bytes:
        raise RuntimeError("Яндекс Диск выключен")

    def delete(self, key: str) -> None:
        raise RuntimeError("Яндекс Диск выключен")

    def get_meta(self, key: str) -> StoredFile:
        raise RuntimeError("Яндекс Диск выключен")


def deal_key(deal_id: str, filename: str) -> str:
    safe = Path(filename).name.replace("/", "_")
    return f"deals/{deal_id}/{safe}"


_storage: FileStorage | None = None


def get_storage() -> FileStorage:
    global _storage
    if _storage is None:
        settings = get_settings()
        if settings.storage_provider == "yandex_disk" and settings.yandex_disk_token:
            _storage = YandexDiskStorage(
                settings.yandex_disk_token.get_secret_value(),
                settings.storage_quota_bytes,
            )
        else:
            _storage = LocalFileStorage(settings.storage_dir, settings.storage_quota_bytes)
    return _storage


def reset_storage() -> None:
    global _storage
    _storage = None
