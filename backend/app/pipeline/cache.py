from __future__ import annotations

import pickle
import threading
import time
from collections.abc import MutableMapping
from typing import Any, Protocol

import pandas as pd

from app.pipeline.exceptions import CacheError

try:
    from redis import Redis
    from redis.exceptions import RedisError
except ModuleNotFoundError:  # pragma: no cover - exercised when optional deps are absent
    Redis = None  # type: ignore[assignment]

    class RedisError(Exception):
        pass


class CacheBackend(Protocol):
    def get(self, key: str) -> bytes | None:
        ...

    def set(self, key: str, value: bytes, ex: int | None = None) -> bool:
        ...

    def delete(self, key: str) -> int:
        ...

    def ping(self) -> bool:
        ...


class InMemoryCacheBackend:
    def __init__(self) -> None:
        self._store: MutableMapping[str, tuple[bytes, float | None]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> bytes | None:
        with self._lock:
            item = self._store.get(key)
            if item is None:
                return None
            payload, expires_at = item
            if expires_at is not None and expires_at <= time.time():
                self._store.pop(key, None)
                return None
            return payload

    def set(self, key: str, value: bytes, ex: int | None = None) -> bool:
        expires_at = None if ex is None else time.time() + ex
        with self._lock:
            self._store[key] = (value, expires_at)
        return True

    def delete(self, key: str) -> int:
        with self._lock:
            existed = key in self._store
            self._store.pop(key, None)
        return int(existed)

    def ping(self) -> bool:
        return True


class CacheManager:
    def __init__(self, redis_url: str | None = None, backend: CacheBackend | None = None) -> None:
        self._backend = backend or self._build_backend(redis_url)

    @staticmethod
    def _build_backend(redis_url: str | None) -> CacheBackend:
        if redis_url and Redis is not None:
            return Redis.from_url(redis_url)
        return InMemoryCacheBackend()

    def ping(self) -> bool:
        try:
            return bool(self._backend.ping())
        except RedisError as exc:
            raise CacheError("Cache backend is unavailable.") from exc

    def set_object(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        payload = pickle.dumps(value)
        self._set_bytes(key=key, payload=payload, ttl_seconds=ttl_seconds)

    def get_object(self, key: str) -> Any | None:
        payload = self._get_bytes(key)
        if payload is None:
            return None
        return pickle.loads(payload)

    def set_dataframe(self, key: str, frame: pd.DataFrame, ttl_seconds: int | None = None) -> None:
        self.set_object(key=key, value=frame, ttl_seconds=ttl_seconds)

    def get_dataframe(self, key: str) -> pd.DataFrame | None:
        payload = self.get_object(key)
        if payload is None:
            return None
        if not isinstance(payload, pd.DataFrame):
            raise CacheError(f"Cache entry '{key}' does not contain a pandas DataFrame.")
        return payload

    def delete(self, key: str) -> bool:
        try:
            return bool(self._backend.delete(key))
        except RedisError as exc:
            raise CacheError(f"Failed to delete cache key '{key}'.") from exc

    def _set_bytes(self, key: str, payload: bytes, ttl_seconds: int | None) -> None:
        try:
            self._backend.set(key, payload, ex=ttl_seconds)
        except RedisError as exc:
            raise CacheError(f"Failed to write cache key '{key}'.") from exc

    def _get_bytes(self, key: str) -> bytes | None:
        try:
            return self._backend.get(key)
        except RedisError as exc:
            raise CacheError(f"Failed to read cache key '{key}'.") from exc
