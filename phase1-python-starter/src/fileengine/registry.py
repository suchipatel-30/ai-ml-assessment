"""Generic registries: the mechanism that makes the engine open for extension.

Adding a file type = writing a class and decorating it. No ``if/elif`` chain
anywhere needs to be edited.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Generic, TypeVar

from fileengine.core.exceptions import RegistryError, UnsupportedFormatError

if TYPE_CHECKING:  # pragma: no cover
    from fileengine.interfaces import Reader, Transformer, Writer

T = TypeVar("T")


class Registry(Generic[T]):
    def __init__(self, kind: str, key_attr: str) -> None:
        self.kind = kind
        self._key_attr = key_attr
        self._items: dict[str, type[T]] = {}

    @staticmethod
    def _norm(key: str) -> str:
        return key.strip().lower()

    def register(self, *keys: str, override: bool = False):  # type: ignore[no-untyped-def]
        """Class decorator. Without ``keys`` the class's own key attribute is used."""

        def decorator(cls: type[T]) -> type[T]:
            raw = keys or getattr(cls, self._key_attr, None)
            if not raw:
                raise RegistryError(
                    f"{cls.__name__} defines no {self._key_attr!r} to register under"
                )
            for key in (raw,) if isinstance(raw, str) else raw:
                k = self._norm(key)
                existing = self._items.get(k)
                if existing is not None and existing is not cls and not override:
                    raise RegistryError(
                        f"{self.kind} '{k}' is already registered by {existing.__name__}",
                        context={"key": k},
                    )
                self._items[k] = cls
            return cls

        return decorator

    def unregister(self, key: str) -> None:
        self._items.pop(self._norm(key), None)

    def get(self, key: str) -> type[T]:
        k = self._norm(key)
        try:
            return self._items[k]
        except KeyError:
            supported = ", ".join(self.keys()) or "none"
            raise UnsupportedFormatError(
                f"No {self.kind} registered for '{k or '(none)'}'. Supported: {supported}",
                context={"kind": self.kind, "key": k, "supported": self.keys()},
            ) from None

    def keys(self) -> list[str]:
        return sorted(self._items)

    def __contains__(self, key: object) -> bool:
        return isinstance(key, str) and self._norm(key) in self._items


reader_registry: Registry[Reader] = Registry("reader", "extensions")
writer_registry: Registry[Writer] = Registry("writer", "format_name")
transformer_registry: Registry[Transformer] = Registry("transformer", "name")
