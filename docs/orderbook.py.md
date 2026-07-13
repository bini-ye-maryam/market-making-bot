# `orderbook.py`

## What it does

The matching engine. A `Order` (a resting or incoming buy/sell request) gets
submitted via `OrderBook.process_order()`, which matches it against
whatever's resting on the opposite side by **price-time priority** — best
price first, and among equal prices, whoever got there first. Anything left
unfilled rests in the book. This file has zero randomness and zero bot
logic — it's pure mechanics, which is why it was built and tested first, in
isolation (`test_orderbook.py`).

## Line by line

```python
_id_counter = count(1)
```

A module-level counter so every `Order` gets a unique, ever-increasing `id`
without the caller having to supply one. `itertools.count(1)` is an infinite
iterator starting at 1; `next()` on it hands out the next integer each time.

```python
@dataclass
class Order:
    side: str
    price: float
    quantity: float
    timestamp: float
    id: int = field(default_factory=lambda: next(_id_counter))
```

A resting or incoming order. `side` is `"buy"` or `"sell"`. `timestamp` is
whatever tick index it was created on — used only to break ties in
insertion order (see `_insert_bid`/`_insert_ask`) and to stamp the resulting
`Trade`. `id` is auto-assigned from the shared counter via
`default_factory` — every `Order()` call gets a fresh one without needing to
pass it explicitly. Note `quantity` is mutated in place as an order gets
partially filled (see `_match`), so the same `Order` object resting in the
book has its `quantity` shrink over time rather than being replaced.

```python
@dataclass
class Trade:
    buy_order_id: int
    sell_order_id: int
    price: float
    quantity: float
    timestamp: float
```

The record of one execution: which two order IDs were involved, at what
price, for how much. `bot.py` inspects `buy_order_id`/`sell_order_id` to
figure out whether one of *its own* resting orders just got filled.

```python
class OrderBook:
    def __init__(self):
        self.bids: list[Order] = []  # highest price first
        self.asks: list[Order] = []  # lowest price first
```

Two plain Python lists, kept sorted at all times (see `_insert_bid` /
`_insert_ask`). No external data-structure dependency needed at this scale —
insertion is O(n) but the book only ever holds a few dozen orders, so a
sorted list is simpler and transparent enough to read line-by-line, which
matters for a project meant to be explained out loud.

```python
    def _insert_bid(self, order: Order) -> None:
        for i, resting in enumerate(self.bids):
            if order.price > resting.price:
                self.bids.insert(i, order)
                return
        self.bids.append(order)
```

Walks the (already-sorted, highest-first) bid list looking for the first
resting order priced *lower* than the new one, and inserts just before it —
keeping the list sorted descending. If nothing is lower (new order is the
lowest bid, or the list is empty), it goes on the end. Orders with equal
price naturally end up ordered by insertion time, since we only insert
*before* a strictly lower price — giving price-time priority "for free"
without needing a separate timestamp comparison in this function.
`_insert_ask` is the mirror image (ascending order, insert before the first
*higher* price).

```python
    def process_order(self, order: Order, rest_remainder: bool = True) -> list[Trade]:
```

The matching engine's entry point. `rest_remainder` defaults to `True`
(normal limit-order behavior: whatever doesn't fill immediately rests in
the book). `simulator.py` passes `rest_remainder=False` for market orders —
see below for why.

```python
        if order.side == "buy":
            while order.quantity > 0 and self.asks and order.price >= self.asks[0].price:
                resting = self.asks[0]
                trades.append(self._match(buy_order=order, sell_order=resting, trade_price=resting.price))
                if resting.quantity == 0:
                    self.asks.pop(0)
            if order.quantity > 0 and rest_remainder:
                self._insert_bid(order)
```

For an incoming buy: keep matching against the best (lowest) ask as long as
three things hold — there's still unfilled quantity on the incoming order,
there's still an ask to match against, and the incoming order's price is at
least as high as that ask's price (i.e., it "crosses"). Each iteration calls
`_match`, then removes the resting ask from the front of the list if it's
now fully filled (`asks.pop(0)` — cheap, since it's always removing from
index 0 exactly when that order is exhausted). This loop is what lets a
single large incoming order sweep through *multiple* price levels in one
call, exactly like a real market order walking the book. Once the loop
exits (no more crossing possible), any leftover quantity rests as a new bid
— unless `rest_remainder` is `False`. The `else` branch (incoming sell) is
the exact mirror: matches against `self.bids` instead.

```python
    def _match(self, buy_order: Order, sell_order: Order, trade_price: float) -> Trade:
        fill_qty = min(buy_order.quantity, sell_order.quantity)
        trade = Trade(...)
        buy_order.quantity -= fill_qty
        sell_order.quantity -= fill_qty
        return trade
```

The actual execution: fills whichever side has less remaining quantity in
full, and reduces both orders' `quantity` in place. `trade_price` is always
passed in as the *resting* order's price (see `process_order` — it's
`resting.price` in both branches), which mirrors real markets: the order
that was already sitting in the book sets the execution price, not the
aggressor that came in and crossed it.

```python
    def cancel_order(self, order_id: int) -> bool:
        for book in (self.bids, self.asks):
            for order in book:
                if order.id == order_id:
                    book.remove(order)
                    return True
        return False
```

Linear search across both sides for a matching `id`, removes it if found.
Returns `False` harmlessly if the order isn't there (e.g. it already got
fully filled) — callers like `bot.refresh_orders` rely on this being a safe
no-op rather than raising.

```python
    def get_mid_price(self) -> float | None:
        if not self.bids or not self.asks:
            return None
        return (self.bids[0].price + self.asks[0].price) / 2
```

The average of the best bid and best ask. Returns `None` if either side is
empty — there's no meaningful mid price with a one-sided book. Callers
throughout the codebase (`bot.py`, `simulator.py`, `dashboard.py`) all have
to handle this `None` case explicitly.

```python
    def get_top_n(self, n: int = 10) -> tuple[list[Order], list[Order]]:
        return self.bids[:n], self.asks[:n]
```

Just a slice of each sorted list — used by `dashboard.py` to render the
top-10 view.
