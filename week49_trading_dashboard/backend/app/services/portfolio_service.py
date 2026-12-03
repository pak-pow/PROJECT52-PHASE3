"""Portfolio management, reservation, and atomic trade settlement service."""

import sqlite3
from typing import Any, Dict, List, Optional

from app.models.asset import AssetDAO
from app.models.order import OrderDAO
from app.models.position import PositionDAO
from app.models.user import UserDAO
from app.services.matching_engine import MatchingEngine


class PortfolioService:
    """Handles buying-power checks, reservations, settlement, and P&L metrics."""

    @staticmethod
    def _estimate_buy_price(
        asset: Dict[str, Any],
        order_type: str,
        limit_price: Optional[float],
        stop_price: Optional[float],
    ) -> float:
        if order_type in {"LIMIT", "STOP_LIMIT"} and limit_price is not None:
            return float(limit_price)
        if order_type == "STOP" and stop_price is not None:
            return float(stop_price)
        return float(asset["ask_price"])

    @staticmethod
    def reserve_for_order(
        conn: sqlite3.Connection,
        user_id: int,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        limit_price: Optional[float] = None,
        stop_price: Optional[float] = None,
    ) -> float:
        """Reserve cash for BUY orders or shares for SELL orders."""
        norm_side = side.strip().upper()
        norm_type = order_type.strip().upper()
        norm_symbol = symbol.strip().upper()
        qty = float(quantity)

        user = UserDAO.get_by_id(conn, user_id)
        if not user:
            raise ValueError("User not found.")

        asset = AssetDAO.get_by_symbol(conn, norm_symbol)
        if not asset:
            raise ValueError(f"Unknown asset symbol: {norm_symbol}")

        if norm_side == "BUY":
            est_price = PortfolioService._estimate_buy_price(
                asset, norm_type, limit_price, stop_price
            )
            notional = round(qty * est_price, 4)
            available_cash = round(
                float(user["cash_balance"]) - float(user["reserved_cash"]), 4
            )
            if notional > available_cash:
                raise ValueError(
                    f"Insufficient buying power: need {notional:.2f}, "
                    f"available {available_cash:.2f}."
                )
            UserDAO.update_balances(
                conn,
                user_id,
                float(user["cash_balance"]),
                float(user["reserved_cash"]) + notional,
            )
            return notional

        if norm_side == "SELL":
            pos = PositionDAO.get_position(conn, user_id, norm_symbol)
            held = float(pos["quantity"]) if pos else 0.0
            reserved = float(pos["reserved_quantity"]) if pos else 0.0
            available_shares = round(held - reserved, 6)
            if qty > available_shares:
                raise ValueError(
                    f"Insufficient shares of {norm_symbol}: need {qty}, "
                    f"available {available_shares}."
                )
            if pos:
                PositionDAO.upsert_position(
                    conn,
                    user_id=user_id,
                    symbol=norm_symbol,
                    quantity=held,
                    reserved_quantity=reserved + qty,
                    avg_cost=float(pos["avg_cost"]),
                    realized_pnl=float(pos["realized_pnl"]),
                )
            return qty

        raise ValueError(f"Invalid order side: {side}")

    @staticmethod
    def release_on_cancel(conn: sqlite3.Connection, order: Dict[str, Any]) -> None:
        """Release unfilled reserved cash or shares for a canceled order."""
        remaining = round(
            max(0.0, float(order["quantity"]) - float(order["filled_quantity"])),
            6,
        )
        if remaining <= 0.0:
            return

        user_id = int(order["user_id"])
        symbol = order["symbol"]

        if order["side"] == "BUY":
            user = UserDAO.get_by_id(conn, user_id)
            if not user:
                return
            est_px = float(
                order["limit_price"]
                or order["stop_price"]
                or (AssetDAO.get_by_symbol(conn, symbol) or {}).get("ask_price", 0.0)
            )
            release_cash = min(
                float(user["reserved_cash"]), round(remaining * est_px, 4)
            )
            UserDAO.update_balances(
                conn,
                user_id,
                float(user["cash_balance"]),
                max(0.0, float(user["reserved_cash"]) - release_cash),
            )
        elif order["side"] == "SELL":
            pos = PositionDAO.get_position(conn, user_id, symbol)
            if not pos:
                return
            new_reserved = max(0.0, float(pos["reserved_quantity"]) - remaining)
            PositionDAO.upsert_position(
                conn,
                user_id=user_id,
                symbol=symbol,
                quantity=float(pos["quantity"]),
                reserved_quantity=new_reserved,
                avg_cost=float(pos["avg_cost"]),
                realized_pnl=float(pos["realized_pnl"]),
            )

    @staticmethod
    def settle_trade(conn: sqlite3.Connection, trade: Dict[str, Any]) -> None:
        """Settle cash balances, average cost basis, and realized P&L for a trade."""
        symbol = trade["symbol"]
        price = float(trade["price"])
        qty = float(trade["quantity"])
        notional = round(price * qty, 4)

        buyer_id = trade.get("buyer_id")
        if buyer_id is not None:
            buyer = UserDAO.get_by_id(conn, int(buyer_id))
            if buyer:
                reserved_release = notional
                buy_oid = trade.get("buy_order_id")
                if buy_oid is not None:
                    buy_order = OrderDAO.get_by_id(conn, int(buy_oid))
                    if buy_order and buy_order.get("limit_price") is not None:
                        reserved_release = round(
                            float(buy_order["limit_price"]) * qty, 4
                        )
                new_cash = max(0.0, float(buyer["cash_balance"]) - notional)
                new_reserved = max(
                    0.0, float(buyer["reserved_cash"]) - reserved_release
                )
                UserDAO.update_balances(conn, int(buyer_id), new_cash, new_reserved)

            pos = PositionDAO.get_position(conn, int(buyer_id), symbol)
            old_qty = float(pos["quantity"]) if pos else 0.0
            old_avg = float(pos["avg_cost"]) if pos else 0.0
            old_res = float(pos["reserved_quantity"]) if pos else 0.0
            old_realized = float(pos["realized_pnl"]) if pos else 0.0

            new_qty = round(old_qty + qty, 6)
            new_avg = (
                round(((old_qty * old_avg) + (qty * price)) / new_qty, 4)
                if new_qty > 0.0
                else 0.0
            )
            PositionDAO.upsert_position(
                conn,
                user_id=int(buyer_id),
                symbol=symbol,
                quantity=new_qty,
                reserved_quantity=old_res,
                avg_cost=new_avg,
                realized_pnl=old_realized,
            )

        seller_id = trade.get("seller_id")
        if seller_id is not None:
            seller = UserDAO.get_by_id(conn, int(seller_id))
            if seller:
                UserDAO.update_balances(
                    conn,
                    int(seller_id),
                    float(seller["cash_balance"]) + notional,
                    float(seller["reserved_cash"]),
                )

            pos = PositionDAO.get_position(conn, int(seller_id), symbol)
            if pos:
                old_qty = float(pos["quantity"])
                old_avg = float(pos["avg_cost"])
                old_res = float(pos["reserved_quantity"])
                old_realized = float(pos["realized_pnl"])

                trade_pnl = round((price - old_avg) * qty, 4)
                new_qty = max(0.0, round(old_qty - qty, 6))
                new_res = max(0.0, round(old_res - qty, 6))
                new_avg = old_avg if new_qty > 0.0 else 0.0
                PositionDAO.upsert_position(
                    conn,
                    user_id=int(seller_id),
                    symbol=symbol,
                    quantity=new_qty,
                    reserved_quantity=new_res,
                    avg_cost=new_avg,
                    realized_pnl=old_realized + trade_pnl,
                )

    @staticmethod
    def place_and_settle_order(
        conn: sqlite3.Connection,
        user_id: int,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        limit_price: Optional[float] = None,
        stop_price: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Reserve funds/shares, submit to MatchingEngine, and settle all fills."""
        PortfolioService.reserve_for_order(
            conn=conn,
            user_id=user_id,
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            limit_price=limit_price,
            stop_price=stop_price,
        )
        result = MatchingEngine.submit_order(
            conn=conn,
            user_id=user_id,
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            limit_price=limit_price,
            stop_price=stop_price,
        )
        for trade in result["trades"]:
            PortfolioService.settle_trade(conn, trade)
        return result

    @staticmethod
    def cancel_and_release(
        conn: sqlite3.Connection, order_id: int, user_id: int
    ) -> Dict[str, Any]:
        """Cancel an order and release its unfilled cash/share reservation."""
        canceled = MatchingEngine.cancel_order(conn, order_id, user_id)
        PortfolioService.release_on_cancel(conn, canceled)
        return canceled

    @staticmethod
    def get_portfolio_summary(conn: sqlite3.Connection, user_id: int) -> Dict[str, Any]:
        """Compute mark-to-market portfolio valuation and P&L breakdown."""
        user = UserDAO.get_by_id(conn, user_id)
        if not user:
            raise ValueError("User not found.")

        raw_positions = PositionDAO.list_for_user(conn, user_id)
        enriched: List[Dict[str, Any]] = []
        equity_value = 0.0
        total_unrealized = 0.0
        total_realized = 0.0

        for pos in raw_positions:
            qty = float(pos["quantity"])
            avg_cost = float(pos["avg_cost"])
            last_px = float(pos["last_price"])
            mkt_val = round(qty * last_px, 2)
            cost_val = round(qty * avg_cost, 2)
            unrealized = round(mkt_val - cost_val, 2)
            unrealized_pct = (
                round((unrealized / cost_val) * 100.0, 2) if cost_val > 0 else 0.0
            )
            equity_value += mkt_val
            total_unrealized += unrealized
            total_realized += float(pos["realized_pnl"])

            item = dict(pos)
            item["market_value"] = mkt_val
            item["unrealized_pnl"] = unrealized
            item["unrealized_pnl_pct"] = unrealized_pct
            enriched.append(item)

        cash = round(float(user["cash_balance"]), 2)
        reserved = round(float(user["reserved_cash"]), 2)
        available = round(max(0.0, cash - reserved), 2)
        total_equity = round(cash + equity_value, 2)

        return {
            "user_id": user_id,
            "cash_balance": cash,
            "reserved_cash": reserved,
            "available_cash": available,
            "equity_value": round(equity_value, 2),
            "total_equity": total_equity,
            "unrealized_pnl": round(total_unrealized, 2),
            "realized_pnl": round(total_realized, 2),
            "positions": enriched,
        }
