"""Price-time priority order matching engine for PulseTrade."""

import sqlite3
from typing import Any, Dict, List, Optional

from app.models.asset import AssetDAO
from app.models.order import OrderDAO
from app.models.trade import TradeDAO
from app.services.order_book import OrderBook


class MatchingEngine:
    """Executes MARKET, LIMIT, STOP, and STOP_LIMIT orders against the L2 book."""

    VALID_SIDES = {"BUY", "SELL"}
    VALID_TYPES = {"MARKET", "LIMIT", "STOP", "STOP_LIMIT"}

    @staticmethod
    def _validate_order_params(
        side: str,
        order_type: str,
        quantity: float,
        limit_price: Optional[float],
        stop_price: Optional[float],
    ) -> tuple[str, str, float]:
        norm_side = side.strip().upper()
        norm_type = order_type.strip().upper()
        qty = float(quantity)

        if norm_side not in MatchingEngine.VALID_SIDES:
            raise ValueError(f"Invalid order side: {side}")
        if norm_type not in MatchingEngine.VALID_TYPES:
            raise ValueError(f"Invalid order type: {order_type}")
        if qty <= 0.0:
            raise ValueError("Order quantity must be positive.")

        if norm_type in {"LIMIT", "STOP_LIMIT"} and (
            limit_price is None or float(limit_price) <= 0.0
        ):
            raise ValueError(f"{norm_type} order requires a positive limit_price.")

        if norm_type in {"STOP", "STOP_LIMIT"} and (
            stop_price is None or float(stop_price) <= 0.0
        ):
            raise ValueError(f"{norm_type} order requires a positive stop_price.")

        return norm_side, norm_type, qty

    @staticmethod
    def submit_order(
        conn: sqlite3.Connection,
        user_id: int,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        limit_price: Optional[float] = None,
        stop_price: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Validate, persist, and match an incoming order."""
        norm_side, norm_type, qty = MatchingEngine._validate_order_params(
            side, order_type, quantity, limit_price, stop_price
        )
        norm_symbol = symbol.strip().upper()
        asset = AssetDAO.get_by_symbol(conn, norm_symbol)
        if not asset:
            raise ValueError(f"Unknown asset symbol: {norm_symbol}")

        order = OrderDAO.create(
            conn=conn,
            user_id=user_id,
            symbol=norm_symbol,
            side=norm_side,
            order_type=norm_type,
            quantity=qty,
            limit_price=limit_price,
            stop_price=stop_price,
            status="open",
        )

        executed_trades: List[Dict[str, Any]] = []
        if norm_type in {"MARKET", "LIMIT"}:
            executed_trades = MatchingEngine._match_active_order(conn, order, asset)

        refreshed = OrderDAO.get_by_id(conn, order["id"]) or order
        snapshot = OrderBook.build_from_db(conn, norm_symbol).get_l2_snapshot()
        return {
            "order": refreshed,
            "trades": executed_trades,
            "orderbook": snapshot,
        }

    @staticmethod
    def _match_active_order(
        conn: sqlite3.Connection,
        incoming: Dict[str, Any],
        asset: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Match an incoming MARKET or LIMIT order against resting opposite orders."""
        symbol = incoming["symbol"]
        book = OrderBook.build_from_db(conn, symbol)
        opposite_orders = book.asks if incoming["side"] == "BUY" else book.bids

        remaining = round(
            float(incoming["quantity"]) - float(incoming["filled_quantity"]), 6
        )
        filled_so_far = float(incoming["filled_quantity"])
        trades: List[Dict[str, Any]] = []

        for resting in opposite_orders:
            if remaining <= 0.0:
                break
            if int(resting["id"]) == int(incoming["id"]):
                continue

            resting_price = float(resting["limit_price"])
            if incoming["order_type"] == "LIMIT":
                inc_limit = float(incoming["limit_price"])
                if incoming["side"] == "BUY" and inc_limit < resting_price:
                    break
                if incoming["side"] == "SELL" and inc_limit > resting_price:
                    break

            resting_rem = round(
                float(resting["quantity"]) - float(resting["filled_quantity"]), 6
            )
            if resting_rem <= 0.0:
                continue

            fill_qty = round(min(remaining, resting_rem), 6)
            exec_price = resting_price

            buy_oid = incoming["id"] if incoming["side"] == "BUY" else resting["id"]
            sell_oid = resting["id"] if incoming["side"] == "BUY" else incoming["id"]
            buyer_id = (
                incoming["user_id"] if incoming["side"] == "BUY" else resting["user_id"]
            )
            seller_id = (
                resting["user_id"] if incoming["side"] == "BUY" else incoming["user_id"]
            )

            trade = TradeDAO.record_trade(
                conn=conn,
                symbol=symbol,
                price=exec_price,
                quantity=fill_qty,
                buy_order_id=buy_oid,
                sell_order_id=sell_oid,
                buyer_id=buyer_id,
                seller_id=seller_id,
            )
            trades.append(trade)

            new_rest_filled = round(float(resting["filled_quantity"]) + fill_qty, 6)
            rest_status = (
                "filled"
                if new_rest_filled >= float(resting["quantity"])
                else "partially_filled"
            )
            OrderDAO.update_fill(conn, resting["id"], new_rest_filled, rest_status)

            filled_so_far = round(filled_so_far + fill_qty, 6)
            remaining = round(remaining - fill_qty, 6)

        # Simulated market-maker fallback for unfilled MARKET order remainder
        if incoming["order_type"] == "MARKET" and remaining > 0.0:
            mm_price = (
                float(asset["ask_price"])
                if incoming["side"] == "BUY"
                else float(asset["bid_price"])
            )
            trade = TradeDAO.record_trade(
                conn=conn,
                symbol=symbol,
                price=mm_price,
                quantity=remaining,
                buy_order_id=incoming["id"] if incoming["side"] == "BUY" else None,
                sell_order_id=incoming["id"] if incoming["side"] == "SELL" else None,
                buyer_id=incoming["user_id"] if incoming["side"] == "BUY" else None,
                seller_id=incoming["user_id"] if incoming["side"] == "SELL" else None,
            )
            trades.append(trade)
            filled_so_far = round(filled_so_far + remaining, 6)
            remaining = 0.0

        if filled_so_far > 0.0:
            final_status = (
                "filled"
                if filled_so_far >= float(incoming["quantity"])
                else "partially_filled"
            )
            OrderDAO.update_fill(conn, incoming["id"], filled_so_far, final_status)

        if trades:
            last_trade = trades[-1]
            last_px = float(last_trade["price"])
            spread = round(max(0.01, last_px * 0.0005), 2)
            total_filled_vol = int(sum(float(t["quantity"]) for t in trades))
            AssetDAO.update_quote(
                conn=conn,
                symbol=symbol,
                last_price=last_px,
                bid_price=round(max(0.01, last_px - spread), 2),
                ask_price=round(last_px + spread, 2),
                volume_delta=total_filled_vol,
            )

        return trades

    @staticmethod
    def evaluate_stop_orders(
        conn: sqlite3.Connection,
        symbol: str,
        last_price: float,
    ) -> List[Dict[str, Any]]:
        """Trigger resting STOP / STOP_LIMIT orders when market price crosses stop."""
        norm_symbol = symbol.strip().upper()
        asset = AssetDAO.get_by_symbol(conn, norm_symbol)
        if not asset:
            return []

        open_orders = OrderDAO.list_open_for_symbol(conn, norm_symbol)
        all_trades: List[Dict[str, Any]] = []

        for order in open_orders:
            otype = order["order_type"]
            if otype not in {"STOP", "STOP_LIMIT"} or order["stop_price"] is None:
                continue

            stop_px = float(order["stop_price"])
            triggered = (order["side"] == "BUY" and last_price >= stop_px) or (
                order["side"] == "SELL" and last_price <= stop_px
            )
            if not triggered:
                continue

            converted_type = "MARKET" if otype == "STOP" else "LIMIT"
            conn.execute(
                "UPDATE orders SET order_type = ? WHERE id = ?",
                (converted_type, order["id"]),
            )
            conn.commit()

            updated_order = OrderDAO.get_by_id(conn, order["id"])
            if updated_order:
                trades = MatchingEngine._match_active_order(conn, updated_order, asset)
                all_trades.extend(trades)

        return all_trades

    @staticmethod
    def cancel_order(
        conn: sqlite3.Connection,
        order_id: int,
        user_id: int,
    ) -> Dict[str, Any]:
        """Cancel an open or partially filled order belonging to user_id."""
        order = OrderDAO.get_by_id(conn, order_id)
        if not order:
            raise ValueError("Order not found.")
        if int(order["user_id"]) != int(user_id):
            raise PermissionError("Cannot cancel another trader's order.")
        if order["status"] not in {"open", "partially_filled"}:
            raise ValueError(f"Cannot cancel order in status '{order['status']}'.")
        canceled = OrderDAO.cancel(conn, order_id)
        if not canceled:
            raise RuntimeError("Failed to cancel order.")
        return canceled
