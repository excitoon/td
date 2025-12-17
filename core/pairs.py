from typing import Generator

from core.pair import Pair
from core.pair_book import PairBook


class Pairs:
    def __init__(self, *pairs: Pair):
        self.__pairs = pairs
        self.__names = {pair.name for pair in pairs}
        self.__books = [PairBook(pair) for pair in pairs]

    @property
    def names(self):
        return self.__names

    def __iter__(self):
        return iter(self.__pairs)

    @property
    def with_books(self) -> Generator[tuple[Pair, PairBook], None, None]:
        return zip(self.__pairs, self.__books)
