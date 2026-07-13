"""Hardcoded crash scenario: drives mid price from $100 down to $80 while the
Avellaneda-Stoikov bot quotes live, so its reservation price skew and
inventory defense can be watched on the dashboard."""

import time

import config
from analysis import RunLogger, generate_performance_chart
from bot import MarketMakerBot
from dashboard import Dashboard
from orderbook import Order, OrderBook
from simulator import NoiseTraderSimulator, apply_bot_fills, run_tick


class CrashAnchor:
    """Drags both sides of the book to a target price, tick by tick.

    A single aggressive limit order priced at target_price sweeps any
    resting orders on the wrong side of it and rests the remainder as the
    new best quote on its own side — so both sides of the book converge on
    target_price together. Direction is chosen from where the mid currently
    sits: normally that's a sell (crashing the price down), but if the bot's
    own inventory-driven quoting has pushed the mid below the schedule for
    this tick, a buy anchor corrects it back up so the crash tracks the
    intended trajectory instead of drifting off it.

    The previous tick's anchor order is cancelled before placing a new one:
    otherwise each tick's unfilled remainder rests forever, and unrelated
    anchor orders from many ticks back pile up into a phantom wall that a
    later opposite-direction correction sweeps through all at once.
    """

    def __init__(self):
        self.order_id: int | None = None

    def apply(self, book: OrderBook, bot: MarketMakerBot, target_price: float, tick: int, fallback_reference: float) -> float | None:
        if self.order_id is not None:
            book.cancel_order(self.order_id)
            self.order_id = None

        mid_price = book.get_mid_price()
        reference = mid_price if mid_price is not None else fallback_reference
        if reference == target_price:
            return mid_price

        side = "sell" if reference > target_price else "buy"
        order = Order(side, target_price, config.STRESS_TEST_ANCHOR_SIZE, timestamp=tick)
        trades = book.process_order(order)
        apply_bot_fills(trades, bot)
        self.order_id = order.id

        return book.get_mid_price()


def run_stress_test() -> None:
    book = OrderBook()
    noise = NoiseTraderSimulator(book)
    noise.seed_book(config.STRESS_TEST_START_PRICE)

    bot = MarketMakerBot(gamma=config.GAMMA, kappa=config.KAPPA)
    logger = RunLogger()
    anchor = CrashAnchor()

    with Dashboard(title="STRESS TEST - Simulated Crash ($100 -> $80)") as dashboard:
        for tick in range(config.STRESS_TEST_TICKS):
            progress = (tick + 1) / config.STRESS_TEST_TICKS
            target_price = config.STRESS_TEST_START_PRICE + (config.STRESS_TEST_END_PRICE - config.STRESS_TEST_START_PRICE) * progress

            run_tick(book, noise, bot, logger, tick_index=tick, reference_price_override=target_price)
            mid_price = anchor.apply(book, bot, target_price, tick, fallback_reference=target_price)

            dashboard.update(tick, book, bot, mid_price)
            time.sleep(config.TICK_INTERVAL_MS / 1000)

    logger.write_csv()
    generate_performance_chart()


if __name__ == "__main__":
    run_stress_test()
