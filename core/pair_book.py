import asyncio
import collections
import datetime
import itertools
import logging
import typing
from decimal import Decimal

import colorama
import sortedcontainers

from calculation import Calculable
from core.pair import Pair
from scheduling import Callback, Subscriptable

logger = logging.getLogger(__name__)


class BookGetter(typing.Protocol):
    async def __call__(self) -> dict: ...


class PairBook(Calculable, Subscriptable):
    def __init__(self, pair: Pair):
        self.__pair = pair
        self.__get_book: BookGetter | None = None
        self.__get_book_task: asyncio.Task[None] | None = None
        self.__buffered_updates: collections.deque[dict] = []
        self.__last_partial_update_id: int | None = None
        self.__last_update_id: int | None = None
        self.__last_timestamp: int | None = None
        self.__request_book_attempts: int = 0
        self.__time_callback: Callback | None = None
        self.__keep_alive_task = asyncio.create_task(self.__keep_alive())

        # We actually only need a set to solve the problem.
        # Also, for continuous updates and retrieving data once per 1-60 minutes we don't need to maintain
        # order at all, leaving it as is however.
        self.__bids = sortedcontainers.SortedDict()
        self.__asks = sortedcontainers.SortedDict()

    @property
    def bids(self):
        return self.__bids

    @property
    def asks(self):
        return self.__asks

    @staticmethod
    def __apply_raw_price(container: sortedcontainers.SortedDict, price: str, volume: str):
        # Key is Decimal to allow sorting, avoiding most significant digit overflow.
        price, volume = map(Decimal, (price, volume))
        if volume:
            container[price] = volume
        else:
            container.pop(price, None)

    def __apply_raw_prices(
        self, bids: list[tuple[str, str]], asks: list[tuple[str, str]], timestamp: int, update_id: int
    ):
        for price, volume in bids:
            self.__apply_raw_price(self.__bids, price, volume)
        for price, volume in asks:
            self.__apply_raw_price(self.__asks, price, volume)

        self.__last_timestamp = timestamp
        self.__last_update_id = update_id

    async def __get_and_apply_book(self):
        self.__request_book_attempts += 1
        print(
            f"{colorama.Fore.YELLOW}{colorama.Style.BRIGHT}{self.__pair.name}: Requesting book (attempt {self.__request_book_attempts}){colorama.Style.RESET_ALL}"
        )
        response = await self.__get_book()
        assert response["status_code"] == 200
        data = response["response"]
        self.__bids.clear()
        self.__asks.clear()
        self.__apply_raw_prices(
            bids=data["bids"], asks=data["asks"], timestamp=data["T"], update_id=data["lastUpdateId"]
        )

    def __apply_update_unbuffered(self, data: dict):
        timestamp = data["T"]
        if self.__time_callback is not None:
            self.__time_callback(new_timestamp=timestamp)
        self.__apply_raw_prices(bids=data["b"], asks=data["a"], timestamp=timestamp, update_id=data["u"])

    def apply_book_getter(self, book_getter: BookGetter):
        """
        There are following states:
        1) there is no book;
        2) there is a book and we got an update prior to book -- we can aggregate and yield correct results;
        3) there is a book and we did not receive any updates -- this is borderline case, because either market
        stands still or we missed something, however the data is correct for the timestamp of book;
        4) there is a book and we have no updates prior to book -- in this case we need to re-request the book.

        There is no correct solution for (3) case so as a trade-off we can wait for updates during some period
        and hope no update got delayed for that time. We could also request the book right away, but it wouldn't
        give us live updates.

        We also assume the service will shut down in case of network problems (websocket never misses messages
        and disconnects on error); which is not true for current client, though (see README.md#Notes).

        Binance recommendations:
        How to manage a local order book correctly
        1. Open a stream to `wss://fstream.binance.com/stream?streams=btcusdt@depth`.
        2. Buffer the events you receive from the stream. For same price, latest received update covers the
        previous one.
        3. Get a depth snapshot from `https://fapi.binance.com/fapi/v1/depth?symbol=BTCUSDT&limit=1000`.
        4. Drop any event where `u < lastUpdateId` in the snapshot.
        5. The first processed event should have `U <= lastUpdateId **AND** u >= lastUpdateId`
        6. While listening to the stream, each new event's `pu` should be equal to the previous event's `u`,
        otherwise initialize the process from step 3.
        7. The data in each event is the **absolute** quantity for a price level.
        8. If the quantity is 0, **remove** the price level.
        9. Receiving an event that removes a price level that is not in your local order book can happen and is
        normal.

        (6) solves problem of missing events, though we have additional state now:
        5) one or more events were missing -- we have to start buffering again and request full snapshot; once
        the book come in, we can continue from state 2. The state is similar to state 4 but we have more
        information (up to first "lost" update).

        Also, that means that we can have holes in availability, e.g., for we would not be able to calculate
        the result for some timepoints. That can either be solved by parallelization or can't be solved at all.

        It would be nice to have fallback service (master-master scheme) which will calculate the same result
        and hopefully back up primary one. That would also allow us to not implement re-initialization and
        simply fall with an error in order to have service restarted, which will simplify the code and minimize
        potential problems. That would require us to push data into some external storage, to Redis for example,
        but we already need it for multi-instance setup. That is, I leave re-initialization from step (6) out
        of scope.

        We can't get rid of buffering, though, because book update id can be out of sync with update messages.

        Data in state 3 can be validated once we receive next update (or if we request the book again and
        receive the same update id). Anyway we have to decide whether we shall push result right away when we
        are not 100% certain of its correctness or a push it with a delay (which can be as big as minimum
        allowed re-request interval), possibly re-requesting book forcibly. For simplicity I choose the first
        approach.

        Also, I don't request for book until I get first update, cause it does not make any sense.
        """
        self.__get_book = book_getter

    async def apply_update(self, message: dict):
        # TODO find out if order of delivery can be non-monotonic
        data: dict = message["data"]

        if self.__last_partial_update_id is not None:
            assert self.__last_partial_update_id == data["pu"]
        self.__last_partial_update_id = data["u"]

        if self.__last_update_id is None:
            logging.debug(f"{self.__pair.name}: Buffering update={data['u']}")
            self.__buffered_updates.append(data)
            if self.__get_book_task is None:
                self.__get_book_task = asyncio.create_task(self.__get_and_apply_book())

            elif self.__get_book_task.done():
                self.__get_book_task.result()  # Bring exception if any.

        elif self.__buffered_updates:
            # We have book but did not apply buffered updates.
            updates_iterator = iter(self.__buffered_updates)
            for potential_update in updates_iterator:
                if potential_update["U"] <= self.__last_update_id <= potential_update["u"]:
                    # Binance recommends to use `self.__last_update_id <= potential_update["u"]` but we can miss event(s) this way.
                    # Probably this is a bug, but with `self.__last_update_id == potential_update["u"]` pairs with heavy trading
                    # can't synchronize for long time (like 15 seconds for BTCUSDT). :(
                    for update in itertools.chain([potential_update], updates_iterator, [data]):
                        self.__apply_update_unbuffered(update)

                    print(
                        f"{colorama.Fore.GREEN}{colorama.Style.BRIGHT}{self.__pair.name}: Book is online{colorama.Style.RESET_ALL}"
                    )
                    self.__buffered_updates = []
                    break

                if self.__last_update_id < potential_update["U"]:
                    logger.warning(
                        f"{self.__pair.name}: Could not synchronize book, update={self.__last_update_id} did not come in; retrying"
                    )
                    self.__last_update_id = None
                    self.__get_book_task.result()  # Bring exception if any.
                    self.__get_book_task = None

            else:
                self.__buffered_updates.append(data)

        else:
            self.__apply_update_unbuffered(data)

    def subscribe(self, callback: Callback):
        # Single-instance subscription.
        self.__time_callback = callback

    async def __keep_alive(self):
        while True:
            timestamp = self.__last_timestamp
            await asyncio.sleep(2.0)
            if self.__last_timestamp is not None and self.__last_timestamp == timestamp:
                still_start = datetime.datetime.now()
                new_last_timestamp = timestamp
                while self.__last_timestamp == new_last_timestamp:
                    new_last_timestamp = self.__last_timestamp = (
                        timestamp + (datetime.datetime.now() - still_start).total_seconds
                    )
                    await asyncio.sleep(1.0)

    def __repr__(self):
        return self.__pair.name

    @property
    def timestamp(self):
        return self.__last_timestamp
