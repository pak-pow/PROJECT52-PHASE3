"""Level-2 Limit Order Book with price-time priority ordering."""

import sqlite3
from collections import defaultdict
from typing import Any, Dict, List, Optional

from app.models.order import OrderDAO


class OrderBook:
    """Aggregates and sorts resting LIMIT orders for a single equity symbol."""

    def __init__(
        self,
        symbol: str,
        bids: Optional[List[Dict[str, Any]]] = None,
        asks: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        self.symbol = symbol.strip().upper()
        self.bids: List[Dict[str, Any]] = []
        self.asks: List[Dict[str, Any]] = []

        for order in bids or []:
            self.add_order(order)
        for order in asks or []:
            self.add_order(order)

    @staticmethod
    def _remaining_qty(order: Dict[str, Any]) -> float:
        return round(
            max(0.0, float(order["quantity"]) - float(order["filled_quantity"])),
            6,
        )

    def add_order(self, order: Dict[str, Any]) -> None:
        """Insert a resting LIMIT order and maintain price-time priority."""
        if order.get("order_type") != "LIMIT" or order.get("limit_price") is None:
            return
        if self._remaining_qty(order) <= 0.0:
            return

        if order["side"] == "BUY":
            self.bids.append(order)
            self.bids.sort(
                key=lambda o: (
                    -float(o["limit_price"]),
                    str(o.get("created_at", "")),
                    int(o["id"]),
                )
            )
        elif order["side"] == "SELL":
            self.asks.append(order)
            self.asks.sort(
                key=lambda o: (
                    float(o["limit_price"]),
                    str(o.get("created_at", "")),
                    int(o["id"]),
                )
            )

    @classmethod
    def build_from_db(cls, conn: sqlite3.Connection, symbol: str) -> "OrderBook":
        """Hydrate an OrderBook from open/partially_filled orders in SQLite."""
        open_orders = OrderDAO.list_open_for_symbol(conn, symbol)
        bids = [
            o for o in open_orders if o["side"] == "BUY" and o["order_type"] == "LIMIT"
        ]
        asks = [
            o for o in open_orders if o["side"] == "SELL" and o["order_type"] == "LIMIT"
        ]
        return cls(symbol=symbol, bids=bids, asks=asks)

    def get_l2_snapshot(self, levels: int = 10) -> Dict[str, Any]:
        """Aggregate bids and asks into Level-2 depth levels with spread stats."""
        bid_levels: Dict[float, Dict[str, Any]] = defaultdict(
            lambda: {"price": 0.0, "quantity": 0.0, "orders": 0}
        )
        ask_levels: Dict[float, Dict[str, Any]] = defaultdict(
            lambda: {"price": 0.0, "quantity": 0.0, "orders": 0}
        )

        for order in self.bids:
            rem = self._remaining_qty(order)
            if rem <= 0.0:
                continue
            price = round(float(order["limit_price"]), 4)
            bid_levels[price]["price"] = price
            bid_levels[price]["quantity"] = round(
                bid_levels[price]["quantity"] + rem, 6
            )
            bid_levels[price]["orders"] += 1

        for order in self.asks:
            rem = self._remaining_qty(order)
            if rem <= 0.0:
                continue
            price = round(float(order["limit_price"]), 4)
            ask_levels[price]["price"] = price
            ask_levels[price]["quantity"] = round(
                ask_levels[price]["quantity"] + rem, 6
            )
            ask_levels[price]["orders"] += 1

        sorted_bids = sorted(
            bid_levels.values(), key=lambda x: x["price"], reverse=True
        )[:levels]
        sorted_asks = sorted(ask_levels.values(), key=lambda x: x["price"])[:levels]

        cum_bid = 0.0
        for lvl in sorted_bids:
            cum_bid = round(cum_bid + lvl["quantity"], 6)
            lvl["cumulative"] = cum_bid

        cum_ask = 0.0
        for lvl in sorted_asks:
            cum_ask = round(cum_ask + lvl["quantity"], 6)
            lvl["cumulative"] = cum_ask

        best_bid = sorted_bids[0]["price"] if sorted_bids else None
        best_ask = sorted_asks[0]["price"] if sorted_asks else None
        spread = (
            round(best_ask - best_bid, 4)
            if best_bid is not None and best_ask is not None
            else None
        )
        mid_price = (
            round((best_bid + best_ask) / 2.0, 4)
            if best_bid is not None and best_ask is not None
            else None
        )

        return {
            "symbol": self.symbol,
            "bids": sorted_bids,
            "asks": sorted_asks,
            "best_bid": best_bid,
            "best_ask": best_ask,
            "spread": spread,
            "mid_price": mid_price,
        }
