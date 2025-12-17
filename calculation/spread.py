from numbers import Number

from calculation import Calculable, Calculator


class SpreadCalculator(Calculator):
    @staticmethod
    def calculate(book: Calculable) -> Number | None:
        try:
            (second_best_bid,) = book.bids.islice(1, 2, reverse=True)
            (second_best_ask,) = book.asks.islice(1, 2)
            return 2 * (second_best_ask - second_best_bid) / (second_best_ask + second_best_bid)
        except Exception:
            return None

    def __repr__(self):
        return "spread"
