# `bot.py`

## What it does

Implements the Avellaneda-Stoikov market maker: the object that tracks
inventory and P&L, computes the reservation price and spread every tick
from the exact formulas in the design doc, and manages its own resting
bid/ask orders in the book.

## Line by line

```python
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
```

`gamma` (risk aversion) and `kappa` (liquidity constant) are fixed for the
bot's lifetime, passed in from `config.py` wherever it's constructed.
`inventory` starts flat (0), `pnl` starts at zero realized cash. The two
`*_order_id` fields track which resting orders in the book are *this bot's*
own bid and ask — that's how `update_state_on_fill` later recognizes "this
trade was one of mine" versus noise traders trading with each other. The
`last_*` fields exist purely so `dashboard.py` and `analysis.py` have
something to read after a quote refresh, without recomputing anything.

```python
    def calculate_reservation_price(self, mid_price: float, inventory: int, gamma: float, sigma: float) -> float:
        return mid_price - (inventory * gamma * sigma ** 2)
```

Directly `r = s - (q * γ * σ²)` from the design doc, no substitutions. When
`inventory` (`q`) is positive (long), this *subtracts* from the mid price,
pulling the bot's fair-value estimate down — meaning it'll quote a lower
bid/ask, making it less eager to buy more and more eager to sell off the
excess. Negative inventory does the opposite. Flat inventory means `r`
equals the mid price exactly.

```python
    def calculate_spread(self, gamma: float, sigma: float, kappa: float) -> float:
        return gamma * sigma ** 2 + (2 / gamma) * math.log(1 + gamma / kappa)
```

Directly `δa + δb = γσ² + (2/γ) * ln(1 + γ/κ)`. This is the *total* spread
width (ask minus bid), not the half-spread — split in half in
`generate_quotes` below. Higher volatility (`σ`) or higher risk aversion
(`γ`) widens it; a deeper/more liquid book (`κ`) narrows it.

```python
    def generate_quotes(self, mid_price: float, sigma: float) -> tuple[float, float]:
        r = self.calculate_reservation_price(mid_price, self.inventory, self.gamma, sigma)
        spread = self.calculate_spread(self.gamma, sigma, self.kappa)

        self.last_reservation_price = r
        self.last_spread = spread

        bot_bid = r - spread / 2
        bot_ask = r + spread / 2
        return bot_bid, bot_ask
```

Combines the two formulas above into the actual quote prices: centers the
spread on the reservation price (not the raw mid price) — this is the
mechanism that makes the bot skew its quotes based on inventory, rather
than just widening/narrowing symmetrically around the market.

```python
    def refresh_orders(self, orderbook: OrderBook, mid_price: float, sigma: float, timestamp: int, order_size: int) -> list[Trade]:
        if self.bid_order_id is not None:
            orderbook.cancel_order(self.bid_order_id)
            self.bid_order_id = None
        if self.ask_order_id is not None:
            orderbook.cancel_order(self.ask_order_id)
            self.ask_order_id = None
```

Called once per tick (from `simulator.run_tick`). First step: cancel
whatever the bot was quoting last tick. `cancel_order` is a safe no-op if
that order already got filled by a noise trader in the meantime — either
way, by the end of these four lines the bot has no resting orders.

```python
        bot_bid, bot_ask = self.generate_quotes(mid_price, sigma)
        bot_bid = round(max(bot_bid, 0.01), 2)
        bot_ask = round(max(bot_ask, bot_bid + 0.01), 2)
        self.last_bid, self.last_ask = bot_bid, bot_ask
```

Computes the new quotes, then applies two safety clamps: price can never go
to zero or negative (`max(bot_bid, 0.01)`), and the ask is always forced to
be at least a cent above the (already-clamped) bid — this only matters in
extreme edge cases (e.g. a huge inventory skew shoving the reservation
price around) and guarantees the bot never quotes a crossed/inverted book
against itself.

```python
        bid_order = Order("buy", bot_bid, order_size, timestamp)
        ask_order = Order("sell", bot_ask, order_size, timestamp)

        trades = orderbook.process_order(bid_order)
        self.bid_order_id = bid_order.id

        trades += orderbook.process_order(ask_order)
        self.ask_order_id = ask_order.id

        return trades
```

Places both fresh orders into the book (each sized `order_size`, from
`config.BOT_ORDER_SIZE`) and records their new IDs immediately — even
before checking whether they filled — so that if either one crosses and
trades *instantly* (e.g. the ask undercuts an existing high bid), the trade
returned already references the right `bid_order_id`/`ask_order_id` for
`update_state_on_fill` to recognize.

```python
    def update_state_on_fill(self, trade: Trade) -> None:
        if trade.buy_order_id == self.bid_order_id:
            self.inventory += trade.quantity
            self.pnl -= trade.price * trade.quantity
        elif trade.sell_order_id == self.ask_order_id:
            self.inventory -= trade.quantity
            self.pnl += trade.price * trade.quantity
```

The only place inventory and P&L actually change. Called (via
`simulator.apply_bot_fills`) on *every* trade produced anywhere in a tick —
noise-trader activity, the bot's own requote, and (during the stress test)
the crash anchor. It's a no-op for any trade that doesn't involve one of
the bot's own order IDs, which is what makes it safe to call
indiscriminately on every trade rather than needing the caller to filter
first. If the bot's bid got hit, it bought (`+inventory`, cash goes down by
`price * quantity`). If its ask got hit, it sold (`-inventory`, cash goes
up). Note this checks `buy_order_id` against `bid_order_id` and
`sell_order_id` against `ask_order_id` specifically — a trade can never
match both, since the bid is always priced below the ask, so a bot order
can never trade against its own other side.

```python
    def total_pnl(self, mid_price: float) -> float:
        return self.pnl + self.inventory * mid_price
```

`self.pnl` alone is only *realized cash flow* — it looks terrible while the
bot is holding a large position, even if that position is worth a lot,
because it only accounts for money that has changed hands so far. This
method adds the *current* mark-to-market value of whatever inventory the
bot is still holding, giving the real economic P&L. This is the number
`analysis.py` and `dashboard.py` actually show, since it's the one that
demonstrates whether the bot's risk management is working — not just
whether it's made trades.
