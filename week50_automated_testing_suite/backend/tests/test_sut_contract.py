"""Tier 3: Contract and schema validation tests."""

import pytest

from app.services import ContractValidator, ContractViolationError
from app.sut import LedgerService


def test_order_contract_validation() -> None:
    """Verify LedgerService order output conforms to ORDER_SCHEMA contract."""
    sut = LedgerService()
    sut.create_account("c-user", initial_balance=500.0)
    sut.add_sku("ITEM", unit_price=25.0, stock=5)
    order = sut.place_order("c-user", "ITEM", 2)

    ContractValidator.validate_order_contract(order)

    broken = dict(order)
    del broken["total"]
    with pytest.raises(ContractViolationError, match="Missing required"):
        ContractValidator.validate_order_contract(broken)

    bad_bool = dict(order)
    bad_bool["quantity"] = True
    with pytest.raises(ContractViolationError, match="cannot be boolean"):
        ContractValidator.validate_order_contract(bad_bool)

    neg_total = dict(order)
    neg_total["total"] = -1.0
    with pytest.raises(ContractViolationError, match="non-negative"):
        ContractValidator.validate_order_contract(neg_total)


def test_api_envelope_contracts(client) -> None:
    """Verify /api/health and error responses satisfy API envelope contracts."""
    res = client.get("/api/health")
    ContractValidator.validate_api_envelope(res.get_json())

    ContractValidator.validate_api_envelope({"status": "success", "data": {"runs": []}})
    ContractValidator.validate_api_envelope(
        {"status": "error", "message": "Validation failed."}
    )

    with pytest.raises(ContractViolationError):
        ContractValidator.validate_api_envelope({"status": "unknown"})
    with pytest.raises(ContractViolationError):
        ContractValidator.validate_api_envelope({"status": "error"})
    with pytest.raises(ContractViolationError):
        ContractValidator.validate_api_envelope({"status": "success"})
