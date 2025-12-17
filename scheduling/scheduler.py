import collections
import datetime
import functools
import json

import colorama

from calculation import Calculator
from scheduling import Subscriptable


class Scheduler:
    """
    I decided to push each new update to the scheduler, in order to localize logic of handling timepoints.
    However, it shall not be that bad for perfomance because it would be almost the same logic, just in
    another module.
    """

    def __init__(self):
        self.__subscriptions: dict[int, dict[int, list[Calculator]]] = collections.defaultdict(
            functools.partial(collections.defaultdict, list),
        )

    def add_task(self, calculator: Calculator, book: Subscriptable, interval_seconds: int):
        total_seconds_in_hour = 3600
        assert total_seconds_in_hour % interval_seconds == 0

        book_id = id(book)
        if book_id not in self.__subscriptions:
            book.subscribe(functools.partial(self.__callback, book=book))

        second_of_hour = 0
        while second_of_hour < total_seconds_in_hour + 1:  # Account for one leap second.
            self.__subscriptions[book_id][second_of_hour].append(calculator)
            second_of_hour += interval_seconds

    def __callback(self, book: Subscriptable, new_timestamp: int) -> None:
        assert new_timestamp >= book.timestamp, f"{new_timestamp} >= {book.timestamp}"

        # We know we don't look at the book more granularly than once per second.
        # Also there is no such things as leap milliseconds.
        if new_timestamp - book.timestamp < 1000 and new_timestamp % 1000 >= book.timestamp % 1000:
            # We're still on the same second.
            return

        # Here we are left in a situation where the second incremented, at least once.
        book_id = id(book)
        timepoint = datetime.datetime.fromtimestamp(book.timestamp // 1000, tz=datetime.timezone.utc)
        timepoint_end = datetime.datetime.fromtimestamp(new_timestamp // 1000, tz=datetime.timezone.utc)

        # Python documentation says seconds are from 0 to 59, I don't really know if it supports
        # leap seconds, but `datetime.datetime` can be easily changed to different tool.
        while timepoint != timepoint_end:  # This loop typically has one iteration.
            # `timepoint` is the next second relative to book's timestamp.
            timepoint += datetime.timedelta(seconds=1)

            # We don't know here if the modulus is 3600 or 3601.
            second_of_hour = timepoint.minute * 60 + timepoint.second
            if second_of_hour in self.__subscriptions[book_id]:
                for calculator in self.__subscriptions[book_id][second_of_hour]:
                    result = calculator.calculate(book)
                    print(
                        f"{colorama.Fore.CYAN}{colorama.Style.BRIGHT}{book=}, {calculator=}: {result=}{colorama.Style.RESET_ALL}"
                    )

                    # This is semicolon-separated CSV file (single-column, without header).
                    # Per se, this is `JSONEachRow`` format.
                    with open("output.csv", "a") as f:
                        print(
                            json.dumps(
                                {
                                    "timestamp": timepoint.timestamp() * 1000,
                                    "instrument": repr(book),
                                    "metric": float(result),
                                }
                            ),
                            file=f,
                        )

        # There is also a case when market stands still for a long time. To account for that,
        # we need to regularly push time updates from `Subscriptable`; I did not think out anything
        # better than that. We would need to calculate timestamps by our own, however.
        # For instance, we can wait for few seconds and then start incrementing it by few seconds,
        # so when real update comes in, it will be guaranteed to be higher than ours.
        # See `PairBook.__keep_alive()`.
