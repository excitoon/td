import abc
import typing


class Callback(typing.Protocol):
    def __call__(self, new_timestamp: int) -> None: ...


class Subscriptable(abc.ABC):
    @abc.abstractmethod
    def subscribe(self, callback: Callback) -> None: ...

    @property
    @abc.abstractmethod
    def timestamp(self) -> int: ...
