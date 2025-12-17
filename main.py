import asyncio
import contextlib
import functools
import logging
from typing import AsyncGenerator

from cryptoxlib.clients.binance.BinanceFuturesClient import BinanceUSDSMFuturesClient
from cryptoxlib.clients.binance.BinanceFuturesWebsocket import DepthSubscription
from cryptoxlib.clients.binance.enums import DepthLimit
from cryptoxlib.CryptoXLib import CryptoXLib

from calculation.spread import SpreadCalculator
from core.pair import Pair
from core.pairs import Pairs
from core.utils import wait_one
from scheduling.scheduler import Scheduler

logger = logging.getLogger(__name__)


@contextlib.asynccontextmanager
async def get_futures_client() -> AsyncGenerator[BinanceUSDSMFuturesClient, None]:
    client = CryptoXLib.create_binance_usds_m_futures_client("api_key", "sec_key")

    async def shutdown():
        try:
            await client.shutdown_websockets()
        finally:
            await client.close()

    try:
        yield client

    except asyncio.exceptions.CancelledError:
        logger.info("Shutting down")

    finally:
        await asyncio.shield(shutdown())


def setup_logging():
    logging.basicConfig(level=logging.DEBUG)
    logging.getLogger("cryptoxlib").setLevel(logging.WARNING)


async def main():
    setup_logging()
    interval_seconds = 5
    frequency = 100
    initial_limit = DepthLimit.L_1000
    exit_after_seconds = 20.0
    pairs = Pairs(
        Pair("BTC", "USDT"),
        Pair("DOGS", "USDT"),
        Pair("TRUMP", "USDT"),
        Pair("MELANIA", "USDT"),
    )
    scheduler = Scheduler()
    spread_calculator = SpreadCalculator()

    async with get_futures_client() as client:
        info = (await client.get_exchange_info())["response"]
        available_symbols = {symbol["symbol"] for symbol in info["symbols"]}
        print(f"Available symbols: {', '.join(sorted(available_symbols))}")

        subscriptions = []
        for pair, book in pairs.with_books:
            assert pair.name in available_symbols, f"{pair.name} is unavailable"
            subscriptions.append(
                DepthSubscription(
                    symbol=pair,
                    level=0,
                    frequency=frequency,
                    callbacks=[
                        book.apply_update,
                    ],
                )
            )
            scheduler.add_task(
                calculator=spread_calculator,
                book=book,
                interval_seconds=interval_seconds,
            )

        client.compose_subscriptions(subscriptions=subscriptions)

        # Exceptions from callbacks will come here.
        websockets_task = asyncio.create_task(client.start_websockets())

        for pair, book in pairs.with_books:
            # We pass book getter instead of book because ideally we want to receive book after first update.
            book.apply_book_getter(functools.partial(client.get_orderbook, symbol=pair, limit=initial_limit))

        if not "wanna print some information":
            info = (await client.get_exchange_info())["response"]
            for symbol in info["symbols"]:
                symbol: dict
                if symbol["symbol"] in pairs.names:
                    symbol.pop("permissionSets", None)
                    print(f"{symbol=}")

            for pair in pairs:
                book = (await client.get_orderbook(symbol=pair, limit=DepthLimit.L_5))["response"]
                print(f"{pair.name}: {book=}")

        timeout_task = asyncio.create_task(asyncio.sleep(exit_after_seconds))
        await wait_one(websockets_task, timeout_task)


asyncio.run(main())
