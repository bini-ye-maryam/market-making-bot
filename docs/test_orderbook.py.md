# `test_orderbook.py`

## What it does

A standalone, dependency-free (no pytest, no unittest) sanity check for
`orderbook.py`, run directly with `python test_orderbook.py`. This is the
"build and manually test in isolation" step from the design doc's build
order — written before `simulator.py` or `bot.py` existed, to lock down
that the matching engine itself is correct before anything else depends on
it. Every function is `assert`-based: if any assertion fails, the script
raises and stops; if it completes, it prints `all orderbook tests passed`.

## Line by line

```python
def show(book: OrderBook) -> None:
    print("  bids:", [(o.price, o.quantity, o.id) for o in book.bids])
    print("  asks:", [(o.price, o.quantity, o.id) for o in book.asks])
```

A shared helper used by most test functions to print the book's current
state for visual inspection, on top of the `assert` checks — useful when
reading the script's output directly rather than just trusting a green
"OK".

```python
def test_sorting():
    book = OrderBook()
    book.process_order(Order("buy", 99.0, 5, timestamp=1))
    book.process_order(Order("buy", 101.0, 5, timestamp=2))
    book.process_order(Order("buy", 100.0, 5, timestamp=3))
    show(book)
    assert [o.price for o in book.bids] == [101.0, 100.0, 99.0]
```

Three bids submitted out of price order (99, 101, 100) — confirms
`_insert_bid` keeps the list sorted highest-first regardless of insertion
order.

```python
def test_no_cross_resting():
    book = OrderBook()
    book.process_order(Order("buy", 99.0, 10, timestamp=1))
    book.process_order(Order("sell", 101.0, 10, timestamp=2))
    show(book)
    assert len(book.bids) == 1 and len(book.asks) == 1
```

A bid at 99 and an ask at 101 don't cross (bid < ask) — both should simply
rest, none of them should trade.

```python
def test_full_match():
    book = OrderBook()
    book.process_order(Order("sell", 100.0, 10, timestamp=1))
    trades = book.process_order(Order("buy", 100.0, 10, timestamp=2))
    show(book)
    print("  trades:", trades)
    assert len(book.asks) == 0 and len(book.bids) == 0
    assert len(trades) == 1 and trades[0].price == 100.0 and trades[0].quantity == 10
```

A resting ask for 10 shares, then an incoming buy for exactly 10 shares at
the same price — should fully consume both sides, producing exactly one
`Trade` for the full quantity, and leave the book empty.

```python
def test_partial_match_and_remainder_rests():
    book = OrderBook()
    book.process_order(Order("sell", 100.0, 4, timestamp=1))
    trades = book.process_order(Order("buy", 100.0, 10, timestamp=2))
    show(book)
    print("  trades:", trades)
    assert len(book.asks) == 0
    assert len(book.bids) == 1 and book.bids[0].quantity == 6
    assert trades[0].quantity == 4
```

Resting ask only has 4 shares, but the incoming buy wants 10 — the trade
should fill for 4 (all the ask had), and the remaining 6 shares of the buy
order should rest as a new bid.

```python
def test_trade_price_is_resting_price():
    book = OrderBook()
    book.process_order(Order("sell", 98.0, 5, timestamp=1))  # resting ask at 98
    trades = book.process_order(Order("buy", 100.0, 5, timestamp=2))  # aggressive buy at 100
    print("  trades:", trades)
    assert trades[0].price == 98.0
```

The incoming buy is willing to pay up to $100, but the resting ask was only
asking $98 — the trade should execute at $98 (the resting order's price),
not the aggressor's $100, confirming `_match`'s `trade_price` logic.

```python
def test_sweeps_multiple_levels():
    book = OrderBook()
    book.process_order(Order("sell", 100.0, 5, timestamp=1))
    book.process_order(Order("sell", 101.0, 5, timestamp=2))
    trades = book.process_order(Order("buy", 101.0, 10, timestamp=3))
    show(book)
    print("  trades:", trades)
    assert len(trades) == 2
    assert len(book.asks) == 0 and len(book.bids) == 0
```

Two resting asks at different price levels (100 and 101), and one incoming
buy large enough and priced high enough to cross both — should produce two
separate `Trade` records (one per level) and empty the book, confirming
`process_order`'s while-loop correctly walks multiple price levels in a
single call.

```python
def test_cancel_order():
    book = OrderBook()
    o = Order("buy", 99.0, 5, timestamp=1)
    book.process_order(o)
    assert book.cancel_order(o.id) is True
    assert book.cancel_order(o.id) is False
    show(book)
```

Cancelling a resting order should succeed once (`True`) and then return
`False` the second time (it's no longer there) — confirms `cancel_order`
never raises on a missing ID, which `bot.refresh_orders` depends on.

```python
def test_mid_price_and_top_n():
    book = OrderBook()
    assert book.get_mid_price() is None
    for p in [98, 99, 100]:
        book.process_order(Order("buy", p, 1, timestamp=p))
    for p in [102, 103, 104]:
        book.process_order(Order("sell", p, 1, timestamp=p))
    assert book.get_mid_price() == (100 + 102) / 2
    bids, asks = book.get_top_n(2)
    assert [o.price for o in bids] == [100, 99]
    assert [o.price for o in asks] == [102, 103]
```

Confirms `get_mid_price()` returns `None` on an empty book, the correct
average once both sides are populated, and that `get_top_n(2)` returns
exactly the two best price levels on each side, in the right order.

```python
if __name__ == "__main__":
    test_sorting()
    test_no_cross_resting()
    test_full_match()
    test_partial_match_and_remainder_rests()
    test_trade_price_is_resting_price()
    test_sweeps_multiple_levels()
    test_cancel_order()
    test_mid_price_and_top_n()
    print("all orderbook tests passed")
```

Runs every test function in sequence when the file is executed directly.
Any `assert` failure raises an `AssertionError` and stops the script before
reaching the final print — so seeing `all orderbook tests passed` is proof
every check above it succeeded.
