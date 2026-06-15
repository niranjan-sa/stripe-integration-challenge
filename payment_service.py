"""
Business logic layer that sits above PaymentClient.
This is where domain rules live — the client knows nothing about them.
"""
import logging
from typing import Optional

from exceptions import InvalidRequestError, RefundError
from models import Charge, PaymentStatus, Refund
from payment_client import PaymentClient

logger = logging.getLogger(__name__)

SUPPORTED_CURRENCIES = {"usd", "eur", "gbp", "cad", "aud"}
MAX_CHARGE_AMOUNT = 999_999_99   # $999,999.99 in cents
MIN_CHARGE_AMOUNT = 50           # $0.50 in cents


class PaymentService:
    """
    Orchestrates payment flows with business-rule validation.

    Responsibilities:
      - Validate inputs before hitting the network
      - Enforce domain rules (refund eligibility, currency support, etc.)
      - Log meaningful audit events
    """

    def __init__(self, client: PaymentClient):
        self._client = client

    def charge_customer(
        self,
        customer_id: str,
        amount: int,
        currency: str,
        source: str,
        description: Optional[str] = None,
    ) -> Charge:
        """
        Validate inputs and create a charge.

        Args:
            customer_id: Internal customer identifier.
            amount:      Charge amount in the smallest currency unit (cents).
            currency:    ISO 4217 currency code (e.g. "usd").
            source:      Payment method token from the client SDK.
            description: Optional human-readable description.

        Returns:
            A Charge object representing the completed transaction.

        Raises:
            InvalidRequestError: If any validation rule fails.
            CardDeclinedError, InsufficientFundsError, NetworkError, …
        """
        self._validate_charge(customer_id, amount, currency)

        logger.info(
            "Charging customer=%s amount=%d currency=%s",
            customer_id, amount, currency,
        )
        charge = self._client.create_charge(
            amount=amount,
            currency=currency,
            customer_id=customer_id,
            source=source,
            description=description,
        )
        logger.info("Charge %s succeeded for customer=%s", charge.id, customer_id)
        return charge

    def refund_payment(
        self,
        charge_id: str,
        amount: Optional[int] = None,
        reason: Optional[str] = None,
    ) -> Refund:
        """
        Refund all or part of a successful charge.

        Args:
            charge_id: The charge to refund.
            amount:    Amount to refund in cents. Defaults to full refund.
            reason:    One of 'duplicate', 'fraudulent', 'requested_by_customer'.

        Returns:
            A Refund object.

        Raises:
            RefundError:          If the charge is not in a refundable state.
            InvalidRequestError:  If the requested amount exceeds the refundable amount.
        """
        charge = self._client.retrieve_charge(charge_id)
        self._validate_refund(charge, amount)

        refund_amount = amount or charge.refundable_amount
        logger.info(
            "Refunding charge=%s amount=%d reason=%s",
            charge_id, refund_amount, reason,
        )
        return self._client.create_refund(charge_id, amount=amount, reason=reason)

    def get_payment_status(self, charge_id: str) -> PaymentStatus:
        """Return the current status of a charge without exposing the full object."""
        charge = self._client.retrieve_charge(charge_id)
        return charge.status

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------

    def _validate_charge(self, customer_id: str, amount: int, currency: str) -> None:
        if not customer_id or not customer_id.strip():
            raise InvalidRequestError("customer_id must not be empty", code="invalid_request")

        if not isinstance(amount, int) or amount <= 0:
            raise InvalidRequestError(
                "amount must be a positive integer (in cents)", code="invalid_request"
            )
        if amount < MIN_CHARGE_AMOUNT:
            raise InvalidRequestError(
                f"amount must be at least {MIN_CHARGE_AMOUNT} cents", code="invalid_request"
            )
        if amount > MAX_CHARGE_AMOUNT:
            raise InvalidRequestError(
                f"amount must not exceed {MAX_CHARGE_AMOUNT} cents", code="invalid_request"
            )

        if currency.lower() not in SUPPORTED_CURRENCIES:
            raise InvalidRequestError(
                f"Unsupported currency '{currency}'. Supported: {SUPPORTED_CURRENCIES}",
                code="invalid_request",
            )

    def _validate_refund(self, charge: Charge, amount: Optional[int]) -> None:
        if not charge.is_refundable:
            raise RefundError(
                f"Charge {charge.id} is not refundable (status={charge.status})",
                code="charge_not_refundable",
            )
        if amount is not None:
            if amount <= 0:
                raise InvalidRequestError(
                    "Refund amount must be positive", code="invalid_request"
                )
            if amount > charge.refundable_amount:
                raise InvalidRequestError(
                    f"Refund amount {amount} exceeds refundable amount {charge.refundable_amount}",
                    code="invalid_request",
                )
