"""Manual sanity checks for orderbook.py — run directly, read the printed output."""

from orderbook import Order, OrderBook


def show(book: OrderBook) -> None:
    print("  bids:", [(o.price, o.quantity, o.id) for o in book.bids])
    print("  asks:", [(o.price, o.quantity, o.id) for o in book.asks])


def test_sorting():
    print("-- sorting --")
    book = OrderBook()
    book.process_order(Order("buy", 99.0, 5, timestamp=1))
    book.process_order(Order("buy", 101.0, 5, timestamp=2))
    book.process_order(Order("buy", 100.0, 5, timestamp=3))
    show(book)
    assert [o.price for o in book.bids] == [101.0, 100.0, 99.0]
    print("OK\n")


def test_no_cross_resting():
    print("-- resting orders with no match --")
    book = OrderBook()
    book.process_order(Order("buy", 99.0, 10, timestamp=1))
    book.process_order(Order("sell", 101.0, 10, timestamp=2))
    show(book)
    assert len(book.bids) == 1 and len(book.asks) == 1
    print("OK\n")


def test_full_match():
    print("-- incoming buy fully matches resting ask --")
    book = OrderBook()
    book.process_order(Order("sell", 100.0, 10, timestamp=1))
    trades = book.process_order(Order("buy", 100.0, 10, timestamp=2))
    show(book)
    print("  trades:", trades)
    assert len(book.asks) == 0 and len(book.bids) == 0
    assert len(trades) == 1 and trades[0].price == 100.0 and trades[0].quantity == 10
    print("OK\n")


def test_partial_match_and_remainder_rests():
    print("-- incoming buy partially matches, remainder rests --")
    book = OrderBook()
    book.process_order(Order("sell", 100.0, 4, timestamp=1))
    trades = book.process_order(Order("buy", 100.0, 10, timestamp=2))
    show(book)
    print("  trades:", trades)
    assert len(book.asks) == 0
    assert len(book.bids) == 1 and book.bids[0].quantity == 6
    assert trades[0].quantity == 4
    print("OK\n")


def test_trade_price_is_resting_price():
    print("-- trade executes at the resting order's price, not the aggressor's --")
    book = OrderBook()
    book.process_order(Order("sell", 98.0, 5, timestamp=1))  # resting ask at 98
    trades = book.process_order(Order("buy", 100.0, 5, timestamp=2))  # aggressive buy at 100
    print("  trades:", trades)
    assert trades[0].price == 98.0
    print("OK\n")


def test_sweeps_multiple_levels():
    print("-- one incoming order sweeps multiple resting price levels --")
    book = OrderBook()
    book.process_order(Order("sell", 100.0, 5, timestamp=1))
    book.process_order(Order("sell", 101.0, 5, timestamp=2))
    trades = book.process_order(Order("buy", 101.0, 10, timestamp=3))
    show(book)
    print("  trades:", trades)
    assert len(trades) == 2
    assert len(book.asks) == 0 and len(book.bids) == 0
    print("OK\n")


def test_cancel_order():
    print("-- cancel_order --")
    book = OrderBook()
    o = Order("buy", 99.0, 5, timestamp=1)
    book.process_order(o)
    assert book.cancel_order(o.id) is True
    assert book.cancel_order(o.id) is False
    show(book)
    print("OK\n")


def test_mid_price_and_top_n():
    print("-- mid price / top n --")
    book = OrderBook()
    assert book.get_mid_price() is None
    for p in [98, 99, 100]:
        book.process_order(Order("buy", p, 1, timestamp=p))
    for p in [102, 103, 104]:
        book.process_order(Order("sell", p, 1, timestamp=p))
    assert book.get_mid_price() == (100 + 102) / 2
    bids, asks = book.get_top_n(2)
    print("  top2 bids:", [o.price for o in bids])
    print("  top2 asks:", [o.price for o in asks])
    assert [o.price for o in bids] == [100, 99]
    assert [o.price for o in asks] == [102, 103]
    print("OK\n")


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
