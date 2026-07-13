"""Tick loop + noise trader generator, driving a pure orderbook.OrderBook."""

import math
import random
from collections import deque

import config
from orderbook import Order, OrderBook, Trade


class NoiseTraderSimulator:
    def __init__(self, book: OrderBook):
        self.book = book
        self.tick_count = 0
        self.price_history: deque[float] = deque(maxlen=config.SIGMA_WINDOW)
        self.last_known_mid_price = config.STARTING_MID_PRICE

    def seed_book(self, mid_price: float = config.STARTING_MID_PRICE) -> None:
        """Populate both sides of an empty book so there's an initial mid price."""
        for level in range(1, config.INITIAL_BOOK_LEVELS + 1):
            offset = level * config.INITIAL_BOOK_LEVEL_SPACING
            size = random.randint(*config.INITIAL_BOOK_LEVEL_SIZE)
            self.book.process_order(Order("buy", round(mid_price - offset, 2), size, timestamp=0))
            size = random.randint(*config.INITIAL_BOOK_LEVEL_SIZE)
            self.book.process_order(Order("sell", round(mid_price + offset, 2), size, timestamp=0))
        self.last_known_mid_price = self.book.get_mid_price()
        self.price_history.append(self.last_known_mid_price)

    def generate_noise_trade(self, mid_price: float, timestamp: int) -> Order:
        side = random.choice(["buy", "sell"])
        qty = random.randint(*config.NOISE_ORDER_SIZE)

        if random.random() < 0.5:
            # Limit order near the current mid price.
            offset = random.gauss(0, config.NOISE_LIMIT_PRICE_OFFSET_STD)
            price = round(max(mid_price + offset, 0.01), 2)
        else:
            # Market order: an extreme price guarantees it crosses and fills
            # against whatever liquidity is available, sweeping levels if needed.
            price = math.inf if side == "buy" else -math.inf

        return Order(side, price, qty, timestamp)

    def tick(self, reference_price_override: float | None = None) -> list[Trade]:
        """reference_price_override lets a hardcoded scenario (the stress
        test) force noise traders to quote around a known target price
        instead of the organically-observed mid, which may be stale or
        momentarily unavailable if the book is one-sided."""
        trades: list[Trade] = []
        n_trades = random.randint(*config.NOISE_TRADES_PER_TICK)

        for _ in range(n_trades):
            # Fall back to the last known mid price when the book is
            # momentarily one-sided, so noise traders can still place a limit
            # order that reseeds the empty side instead of the book getting
            # permanently stuck with no reference price.
            mid_price = self.book.get_mid_price()
            if mid_price is not None:
                self.last_known_mid_price = mid_price

            if reference_price_override is not None:
                reference_price = reference_price_override
            else:
                reference_price = mid_price if mid_price is not None else self.last_known_mid_price

            order = self.generate_noise_trade(reference_price, self.tick_count)
            is_market_order = math.isinf(order.price)
            trades.extend(self.book.process_order(order, rest_remainder=not is_market_order))

        self.tick_count += 1
        mid_price = self.book.get_mid_price()
        if mid_price is not None:
            self.last_known_mid_price = mid_price
            self.price_history.append(mid_price)
        elif reference_price_override is not None:
            self.last_known_mid_price = reference_price_override

        return trades

    def estimate_sigma(self) -> float:
        """Volatility estimate from recent mid-price changes."""
        if len(self.price_history) < 2:
            return config.SIGMA_FLOOR

        prices = list(self.price_history)
        diffs = [prices[i] - prices[i - 1] for i in range(1, len(prices))]
        mean = sum(diffs) / len(diffs)
        # Clip each squared term so one huge historical outlier can't overflow
        # the sum outright; the final clamp below bounds the result anyway.
        variance = sum(min((d - mean) ** 2, 1e12) for d in diffs) / len(diffs)
        sigma = variance ** 0.5

        return min(max(sigma, config.SIGMA_FLOOR), config.SIGMA_CEILING)


def apply_bot_fills(trades: list[Trade], bot) -> None:
    for trade in trades:
        bot.update_state_on_fill(trade)


def run_tick(book: OrderBook, noise: NoiseTraderSimulator, bot, logger, tick_index: int, reference_price_override: float | None = None):
    """One full simulation tick: noise activity, bot fills, bot requote, logging.

    reference_price_override is used by the stress test to anchor both the
    noise traders and the bot's own quoting to the crash's known target price
    for this tick, rather than the book's organically-observed (and possibly
    stale or momentarily unavailable) mid price.
    """
    noise_trades = noise.tick(reference_price_override)
    apply_bot_fills(noise_trades, bot)

    sigma = noise.estimate_sigma()

    if reference_price_override is not None:
        reference_price = reference_price_override
    else:
        # If the book is momentarily one-sided, quote off the last known
        # reference price rather than going dark — a real market maker
        # doesn't stop quoting just because its own venue has a gap, and the
        # bot's fresh bid/ask are exactly what reseeds the missing side.
        reference_price = book.get_mid_price()
        if reference_price is None:
            reference_price = noise.last_known_mid_price

    requote_trades = bot.refresh_orders(book, reference_price, sigma, timestamp=tick_index, order_size=config.BOT_ORDER_SIZE)
    apply_bot_fills(requote_trades, bot)

    mid_price = book.get_mid_price()
    if logger is not None:
        logger.log_tick(tick_index, mid_price, bot)

    return mid_price, sigma
