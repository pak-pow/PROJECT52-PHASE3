"""Deterministic Order, Inventory & Ledger System Under Test (SUT)."""

from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class LedgerAccount:
    """Customer cash account with balance and transaction history."""

    account_id: str
    balance: float = 0.0
    frozen: bool = False
    transactions: List[Dict[str, float | str]] = field(default_factory=list)


@dataclass
class InventoryItem:
    """SKU inventory item with on-hand and reserved quantities."""

    sku: str
    unit_price: float
    stock: int
    reserved: int = 0

    @property
    def available(self) -> int:
        return self.stock - self.reserved


class LedgerService:
    """In-memory transactional ledger and order processor used as SUT."""

    TAX_RATE = 0.08
    BULK_DISCOUNT_THRESHOLD = 10
    BULK_DISCOUNT_RATE = 0.10

    def __init__(self) -> None:
        self.accounts: Dict[str, LedgerAccount] = {}
        self.inventory: Dict[str, InventoryItem] = {}
        self.orders: Dict[str, Dict[str, object]] = {}
        self._order_seq = 0

    def create_account(
        self, account_id: str, initial_balance: float = 0.0
    ) -> LedgerAccount:
        """Create a new customer ledger account."""
        clean_id = account_id.strip()
        if not clean_id:
            raise ValueError("account_id cannot be empty.")
        if initial_balance < 0.0:
            raise ValueError("initial_balance cannot be negative.")
        if clean_id in self.accounts:
            raise ValueError(f"Account '{clean_id}' already exists.")
        acc = LedgerAccount(account_id=clean_id, balance=round(initial_balance, 2))
        self.accounts[clean_id] = acc
        return acc

    def deposit(self, account_id: str, amount: float) -> float:
        """Credit funds into an active account."""
        if amount <= 0.0:
            raise ValueError("Deposit amount must be positive.")
        acc = self.accounts.get(account_id)
        if not acc:
            raise KeyError(f"Account '{account_id}' not found.")
        if acc.frozen:
            raise PermissionError("Account is frozen.")
        acc.balance = round(acc.balance + amount, 2)
        acc.transactions.append({"type": "deposit", "amount": round(amount, 2)})
        return acc.balance

    def add_sku(self, sku: str, unit_price: float, stock: int) -> InventoryItem:
        """Register or restock an inventory SKU."""
        clean_sku = sku.strip().upper()
        if not clean_sku:
            raise ValueError("SKU cannot be empty.")
        if unit_price <= 0.0:
            raise ValueError("unit_price must be positive.")
        if stock < 0:
            raise ValueError("stock cannot be negative.")
        item = InventoryItem(
            sku=clean_sku, unit_price=round(unit_price, 2), stock=int(stock)
        )
        self.inventory[clean_sku] = item
        return item

    @classmethod
    def calculate_order_total(
        cls, unit_price: float, quantity: int
    ) -> Dict[str, float]:
        """Compute subtotal, bulk discount, tax, and grand total."""
        if unit_price <= 0.0 or quantity <= 0:
            raise ValueError("unit_price and quantity must be positive.")
        subtotal = round(unit_price * quantity, 2)
        discount = (
            round(subtotal * cls.BULK_DISCOUNT_RATE, 2)
            if quantity >= cls.BULK_DISCOUNT_THRESHOLD
            else 0.0
        )
        taxable = round(subtotal - discount, 2)
        tax = round(taxable * cls.TAX_RATE, 2)
        total = round(taxable + tax, 2)
        return {
            "subtotal": subtotal,
            "discount": discount,
            "tax": tax,
            "total": total,
        }

    def place_order(
        self, account_id: str, sku: str, quantity: int
    ) -> Dict[str, object]:
        """Validate funds and inventory, debit account, and fulfill order."""
        acc = self.accounts.get(account_id)
        if not acc:
            raise KeyError(f"Account '{account_id}' not found.")
        if acc.frozen:
            raise PermissionError("Account is frozen.")

        item = self.inventory.get(sku.strip().upper())
        if not item:
            raise KeyError(f"SKU '{sku}' not found.")
        if quantity <= 0:
            raise ValueError("Order quantity must be positive.")
        if quantity > item.available:
            raise ValueError("Insufficient stock available.")

        pricing = self.calculate_order_total(item.unit_price, quantity)
        if pricing["total"] > acc.balance:
            raise ValueError("Insufficient account balance.")

        acc.balance = round(acc.balance - pricing["total"], 2)
        acc.transactions.append({"type": "debit", "amount": pricing["total"]})
        item.stock -= quantity

        self._order_seq += 1
        order_id = f"ORD-{self._order_seq:04d}"
        order = {
            "order_id": order_id,
            "account_id": account_id,
            "sku": item.sku,
            "quantity": quantity,
            "status": "fulfilled",
            **pricing,
        }
        self.orders[order_id] = order
        return order

    def refund_order(self, order_id: str) -> Dict[str, object]:
        """Refund a fulfilled order, restoring balance and stock."""
        order = self.orders.get(order_id)
        if not order:
            raise KeyError(f"Order '{order_id}' not found.")
        if order["status"] != "fulfilled":
            raise ValueError("Only fulfilled orders can be refunded.")

        acc = self.accounts[str(order["account_id"])]
        item = self.inventory[str(order["sku"])]
        refund_amt = float(order["total"])

        acc.balance = round(acc.balance + refund_amt, 2)
        acc.transactions.append({"type": "refund", "amount": refund_amt})
        item.stock += int(order["quantity"])
        order["status"] = "refunded"
        return order
