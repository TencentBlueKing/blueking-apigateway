"""Typing for jsonfield 3.2's text-backed JSON fields."""

from typing import Any, Self

from django.db.models import CharField, TextField

class JSONField[_Value = object](TextField[Any, _Value]):
    load_kwargs: dict[str, Any]
    dump_kwargs: dict[str, Any]

    def __new__(cls, *args: Any, **kwargs: Any) -> Self: ...
    def __init__(
        self,
        *args: Any,
        dump_kwargs: dict[str, Any] | None = None,
        load_kwargs: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None: ...
    def to_python(self, value: Any) -> Any: ...

class JSONCharField[_Value = object](CharField[Any, _Value]):
    load_kwargs: dict[str, Any]
    dump_kwargs: dict[str, Any]

    def __new__(cls, *args: Any, **kwargs: Any) -> Self: ...
    def __init__(
        self,
        *args: Any,
        dump_kwargs: dict[str, Any] | None = None,
        load_kwargs: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None: ...
