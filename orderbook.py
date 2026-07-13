"""Order and OrderBook: price-time priority matching engine."""

from dataclasses import dataclass, field
from itertools import count

_id_counter = count(1)


@dataclass
class Order:
    side: str  # "buy" or "sell"
    price: float
    quantity: float
    timestamp: float
    id: int = field(default_factory=lambda: next(_id_counter))


@dataclass
class Trade:
    buy_order_id: int
    sell_order_id: int
    price: float
    quantity: float
    timestamp: float


class OrderBook:
    def __init__(self):
        self.bids: list[Order] = []  # highest price first
        self.asks: list[Order] = []  # lowest price first

    def _insert_bid(self, order: Order) -> None:
        for i, resting in enumerate(self.bids):
            if order.price > resting.price:
                self.bids.insert(i, order)
                return
        self.bids.append(order)

    def _insert_ask(self, order: Order) -> None:
        for i, resting in enumerate(self.asks):
            if order.price < resting.price:
                self.asks.insert(i, order)
                return
        self.asks.append(order)

    def process_order(self, order: Order, rest_remainder: bool = True) -> list[Trade]:
        """Match against the opposite book, then rest any remainder.

        rest_remainder=False is used for market orders: if there isn't enough
        opposing liquidity to fully fill, the unfilled remainder is simply
        dropped rather than resting in the book at its (possibly infinite)
        sentinel price.
        """
        trades = []

        if order.side == "buy":
            while order.quantity > 0 and self.asks and order.price >= self.asks[0].price:
                resting = self.asks[0]
                trades.append(self._match(buy_order=order, sell_order=resting, trade_price=resting.price))
                if resting.quantity == 0:
                    self.asks.pop(0)
            if order.quantity > 0 and rest_remainder:
                self._insert_bid(order)
        else:
            while order.quantity > 0 and self.bids and order.price <= self.bids[0].price:
                resting = self.bids[0]
                trades.append(self._match(buy_order=resting, sell_order=order, trade_price=resting.price))
                if resting.quantity == 0:
                    self.bids.pop(0)
            if order.quantity > 0 and rest_remainder:
                self._insert_ask(order)

        return trades

    def _match(self, buy_order: Order, sell_order: Order, trade_price: float) -> Trade:
        fill_qty = min(buy_order.quantity, sell_order.quantity)

        trade = Trade(
            buy_order_id=buy_order.id,
            sell_order_id=sell_order.id,
            price=trade_price,
            quantity=fill_qty,
            timestamp=max(buy_order.timestamp, sell_order.timestamp),
        )

        buy_order.quantity -= fill_qty
        sell_order.quantity -= fill_qty

        return trade

    def cancel_order(self, order_id: int) -> bool:
        for book in (self.bids, self.asks):
            for order in book:
                if order.id == order_id:
                    book.remove(order)
                    return True
        return False

    def get_mid_price(self) -> float | None:
        if not self.bids or not self.asks:
            return None
        return (self.bids[0].price + self.asks[0].price) / 2

    def get_top_n(self, n: int = 10) -> tuple[list[Order], list[Order]]:
        return self.bids[:n], self.asks[:n]
