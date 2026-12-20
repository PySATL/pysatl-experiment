"""Repeatable pages of trusted, process-local plan metadata."""

import pickle
from collections.abc import Iterator, Sequence
from itertools import islice
from typing import BinaryIO, TypeVar, cast, overload

from typing_extensions import override


T = TypeVar("T")


class _PagedSnapshot(Sequence[T]):
    """Store pages and their offsets in private handles owned by one plan."""

    def __init__(self, first: tuple[T, ...], remaining: Iterator[T], data: BinaryIO, offsets: BinaryIO) -> None:
        self._data = data
        self._offsets = offsets
        self._size = len(first)
        self._length = 0
        page = first
        while page:
            offsets.write(data.tell().to_bytes(8, "little"))
            pickle.dump(page, data, protocol=pickle.HIGHEST_PROTOCOL)
            self._length += len(page)
            page = tuple(islice(remaining, self._size))

    @override
    def __len__(self) -> int:
        return self._length

    def _page(self, number: int) -> tuple[T, ...]:
        self._offsets.seek(number * 8)
        self._data.seek(int.from_bytes(self._offsets.read(8), "little"))
        # Both anonymous files are written solely by this instance.
        return cast(tuple[T, ...], pickle.load(self._data))  # noqa: S301

    @override
    def __iter__(self) -> Iterator[T]:
        for start in range(0, self._length, self._size):
            yield from self._page(start // self._size)

    @overload
    def __getitem__(self, index: int) -> T: ...

    @overload
    def __getitem__(self, index: slice) -> Sequence[T]: ...

    @override
    def __getitem__(self, index: int | slice) -> T | Sequence[T]:
        if isinstance(index, slice):
            return tuple(self[i] for i in range(*index.indices(self._length)))
        position = index if index >= 0 else self._length + index
        if not 0 <= position < self._length:
            raise IndexError(index)
        page, offset = divmod(position, self._size)
        return self._page(page)[offset]
