"""Avellaneda-Stoikov market making bot (steady-state / no-time-horizon variant)."""

import math

from orderbook import Order, OrderBook, Trade


class MarketMakerBot:
    def __init__(self, gamma: float, kappa: float):
        self.gamma = gamma
        self.kappa = kappa

        self.inventory = 0
        self.pnl = 0.0  # realized cash P&L from fills

        self.bid_order_id: int | None = None
        self.ask_order_id: int | None = None

        self.last_reservation_price: float | None = None
        self.last_spread: float | None = None
        self.last_bid: float | None = None
        self.last_ask: float | None = None

    def calculate_reservation_price(self, mid_price: float, inventory: int, gamma: float, sigma: float) -> float:
        return mid_price - (inventory * gamma * sigma ** 2)

    def calculate_spread(self, gamma: float, sigma: float, kappa: float) -> float:
        return gamma * sigma ** 2 + (2 / gamma) * math.log(1 + gamma / kappa)

    def generate_quotes(self, mid_price: float, sigma: float) -> tuple[float, float]:
        r = self.calculate_reservation_price(mid_price, self.inventory, self.gamma, sigma)
        spread = self.calculate_spread(self.gamma, sigma, self.kappa)

        self.last_reservation_price = r
        self.last_spread = spread

        bot_bid = r - spread / 2
        bot_ask = r + spread / 2
        return bot_bid, bot_ask

    def refresh_orders(self, orderbook: OrderBook, mid_price: float, sigma: float, timestamp: int, order_size: int) -> list[Trade]:
        if self.bid_order_id is not None:
            orderbook.cancel_order(self.bid_order_id)
            self.bid_order_id = None
        if self.ask_order_id is not None:
            orderbook.cancel_order(self.ask_order_id)
            self.ask_order_id = None

        bot_bid, bot_ask = self.generate_quotes(mid_price, sigma)
        bot_bid = round(max(bot_bid, 0.01), 2)
        bot_ask = round(max(bot_ask, bot_bid + 0.01), 2)
        self.last_bid, self.last_ask = bot_bid, bot_ask

        bid_order = Order("buy", bot_bid, order_size, timestamp)
        ask_order = Order("sell", bot_ask, order_size, timestamp)

        trades = orderbook.process_order(bid_order)
        self.bid_order_id = bid_order.id

        trades += orderbook.process_order(ask_order)
        self.ask_order_id = ask_order.id

        return trades

    def update_state_on_fill(self, trade: Trade) -> None:
        if trade.buy_order_id == self.bid_order_id:
            self.inventory += trade.quantity
            self.pnl -= trade.price * trade.quantity
        elif trade.sell_order_id == self.ask_order_id:
            self.inventory -= trade.quantity
            self.pnl += trade.price * trade.quantity

    def total_pnl(self, mid_price: float) -> float:
        """Mark-to-market P&L: realized cash plus the value of current inventory."""
        return self.pnl + self.inventory * mid_price
