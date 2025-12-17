import abc
from numbers import Number

import sortedcontainers


class Calculable(abc.ABC):
    @property
    @abc.abstractmethod
    def bids(self) -> sortedcontainers.SortedDict: ...

    @property
    @abc.abstractmethod
    def asks(self) -> sortedcontainers.SortedDict: ...


class Calculator(abc.ABC):
    @staticmethod
    @abc.abstractmethod
    def calculate(calculable: Calculable) -> Number | None: ...
