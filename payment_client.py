"""
HTTP client for the payment API.
Handles auth, retries, error mapping, and JSON (de)serialization.
"""
import time
import logging
from typing import Any, Dict, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from exceptions import (
    CardDeclinedError,
    InsufficientFundsError,
    InvalidRequestError,
    NetworkError,
    PaymentError,
    RateLimitError,
)
from models import Charge, PaymentStatus, Refund

logger = logging.getLogger(__name__)

# Error codes returned by the payment API
_ERROR_CODE_MAP = {
    "card_declined": CardDeclinedError,
    "insufficient_funds": InsufficientFundsError,
    "invalid_request": InvalidRequestError,
    "rate_limit": RateLimitError,
}


class PaymentClient:
    """
    Thin HTTP wrapper around the payment API.
    Responsible for:
      - Authentication
      - Request/response serialization
      - Retry logic (network errors + 429/503)
      - Mapping API errors → typed Python exceptions
    """

    DEFAULT_TIMEOUT = 10  # seconds
    MAX_RETRIES = 3
    BACKOFF_FACTOR = 0.5

    def __init__(self, api_key: str, base_url: str = "https://api.payments.example.com/v1"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._session = self._build_session()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def create_charge(
        self,
        amount: int,
        currency: str,
        customer_id: str,
        source: str,
        description: Optional[str] = None,
    ) -> Charge:
        """POST /charges — create a new charge."""
        payload: Dict[str, Any] = {
            "amount": amount,
            "currency": currency.lower(),
            "customer": customer_id,
            "source": source,
        }
        if description:
            payload["description"] = description

        data = self._post("/charges", payload)
        return self._parse_charge(data)

    def retrieve_charge(self, charge_id: str) -> Charge:
        """GET /charges/{id} — fetch charge details."""
        data = self._get(f"/charges/{charge_id}")
        return self._parse_charge(data)

    def create_refund(
        self,
        charge_id: str,
        amount: Optional[int] = None,
        reason: Optional[str] = None,
    ) -> Refund:
        """POST /refunds — refund all or part of a charge."""
        payload: Dict[str, Any] = {"charge": charge_id}
        if amount is not None:
            payload["amount"] = amount
        if reason:
            payload["reason"] = reason

        data = self._post("/refunds", payload)
        return self._parse_refund(data)

    # ------------------------------------------------------------------
    # Private HTTP helpers
    # ------------------------------------------------------------------

    def _get(self, path: str) -> Dict:
        url = self.base_url + path
        try:
            resp = self._session.get(url, timeout=self.DEFAULT_TIMEOUT)
        except requests.exceptions.ConnectionError as exc:
            raise NetworkError(f"Connection failed: {exc}") from exc
        except requests.exceptions.Timeout as exc:
            raise NetworkError(f"Request timed out: {exc}") from exc
        return self._handle_response(resp)

    def _post(self, path: str, payload: Dict) -> Dict:
        url = self.base_url + path
        try:
            resp = self._session.post(url, json=payload, timeout=self.DEFAULT_TIMEOUT)
        except requests.exceptions.ConnectionError as exc:
            raise NetworkError(f"Connection failed: {exc}") from exc
        except requests.exceptions.Timeout as exc:
            raise NetworkError(f"Request timed out: {exc}") from exc
        return self._handle_response(resp)

    def _handle_response(self, resp: requests.Response) -> Dict:
        """Raise typed exceptions for non-2xx responses; return JSON body otherwise."""
        logger.debug("API %s %s → %d", resp.request.method, resp.url, resp.status_code)

        if resp.status_code == 429:
            raise RateLimitError("Rate limit exceeded", code="rate_limit", http_status=429)

        try:
            body = resp.json()
        except ValueError as exc:
            raise PaymentError(f"Non-JSON response ({resp.status_code})") from exc

        if not resp.ok:
            error = body.get("error", {})
            code = error.get("code", "unknown")
            message = error.get("message", "An unknown error occurred")
            exc_class = _ERROR_CODE_MAP.get(code, PaymentError)
            raise exc_class(message, code=code, http_status=resp.status_code)

        return body

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        session.headers.update({
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        })
        retry = Retry(
            total=self.MAX_RETRIES,
            backoff_factor=self.BACKOFF_FACTOR,
            status_forcelist=[500, 502, 503, 504],
            allowed_methods=["GET", "POST"],
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    # ------------------------------------------------------------------
    # Parsers
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_charge(data: Dict) -> Charge:
        return Charge(
            id=data["id"],
            amount=data["amount"],
            currency=data["currency"],
            status=PaymentStatus(data["status"]),
            customer_id=data["customer"],
            description=data.get("description"),
            refunded_amount=data.get("amount_refunded", 0),
        )

    @staticmethod
    def _parse_refund(data: Dict) -> Refund:
        return Refund(
            id=data["id"],
            charge_id=data["charge"],
            amount=data["amount"],
            status=data["status"],
            reason=data.get("reason"),
        )
