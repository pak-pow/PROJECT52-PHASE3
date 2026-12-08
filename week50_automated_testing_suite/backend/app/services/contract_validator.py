"""API and domain payload contract validator for PulseTest."""

from typing import Any, Dict, List, Optional, Tuple


class ContractViolationError(ValueError):
    """Raised when a payload violates its declared schema contract."""


class ContractValidator:
    """Validates JSON envelopes and domain objects against typed schemas."""

    ORDER_SCHEMA: Dict[str, Tuple[type, ...]] = {
        "order_id": (str,),
        "account_id": (str,),
        "sku": (str,),
        "quantity": (int,),
        "status": (str,),
        "subtotal": (int, float),
        "discount": (int, float),
        "tax": (int, float),
        "total": (int, float),
    }

    @staticmethod
    def validate_schema(
        payload: Any,
        schema: Dict[str, Tuple[type, ...]],
        non_negative_fields: Optional[List[str]] = None,
    ) -> None:
        """Assert payload is a dict containing required keys with matching types."""
        if not isinstance(payload, dict):
            raise ContractViolationError("Payload must be a JSON object.")

        missing = [key for key in schema if key not in payload]
        if missing:
            raise ContractViolationError(
                f"Missing required contract fields: {', '.join(missing)}"
            )

        for key, expected_types in schema.items():
            val = payload[key]
            # bool is a subclass of int in Python; reject booleans for numeric fields
            if isinstance(val, bool) and bool not in expected_types:
                raise ContractViolationError(f"Field '{key}' cannot be boolean.")
            if not isinstance(val, expected_types):
                raise ContractViolationError(
                    f"Field '{key}' has invalid type {type(val).__name__}."
                )

        for field_name in non_negative_fields or []:
            if float(payload[field_name]) < 0.0:
                raise ContractViolationError(
                    f"Field '{field_name}' must be non-negative."
                )

    @staticmethod
    def validate_api_envelope(payload: Any) -> None:
        """Validate standard PulseTest REST response envelope."""
        if not isinstance(payload, dict):
            raise ContractViolationError("Envelope must be a JSON object.")

        status = payload.get("status")
        if status not in {"ok", "success", "error"}:
            raise ContractViolationError(f"Invalid envelope status: {status}")

        if status == "error" and not isinstance(payload.get("message"), str):
            raise ContractViolationError("Error envelope requires 'message' string.")

        if status == "success" and not isinstance(payload.get("data"), dict):
            raise ContractViolationError("Success envelope requires 'data' object.")

    @staticmethod
    def validate_order_contract(order: Dict[str, Any]) -> None:
        """Validate a fulfilled or refunded LedgerService order payload."""
        ContractValidator.validate_schema(
            order,
            ContractValidator.ORDER_SCHEMA,
            non_negative_fields=["quantity", "subtotal", "discount", "tax", "total"],
        )
        if order["status"] not in {"fulfilled", "refunded"}:
            raise ContractViolationError(f"Unexpected order status: {order['status']}")
