"""
Unit tests for PaymentClient.
All HTTP calls are intercepted with the `responses` library — no real network I/O.
"""
import pytest
import responses as resp_lib  # aliased to avoid shadowing the fixture
from responses import matchers

from exceptions import (
    CardDeclinedError,
    InvalidRequestError,
    NetworkError,
    RateLimitError,
)
from models import PaymentStatus


BASE = "https://api.payments.example.com/v1"


class TestCreateCharge:

    @resp_lib.activate
    def test_successful_charge(self, client, succeeded_charge_payload):
        resp_lib.add(
            resp_lib.POST,
            f"{BASE}/charges",
            json=succeeded_charge_payload,
            status=200,
        )

        charge = client.create_charge(
            amount=2000,
            currency="usd",
            customer_id="cust_123",
            source="tok_visa",
            description="Test charge",
        )

        assert charge.id == "ch_test_001"
        assert charge.amount == 2000
        assert charge.currency == "usd"
        assert charge.status == PaymentStatus.SUCCEEDED
        assert charge.customer_id == "cust_123"

    @resp_lib.activate
    def test_sends_correct_payload(self, client, succeeded_charge_payload):
        """Verify the client serializes fields correctly."""
        resp_lib.add(
            resp_lib.POST,
            f"{BASE}/charges",
            json=succeeded_charge_payload,
            status=200,
            match=[
                matchers.json_params_matcher({
                    "amount": 500,
                    "currency": "eur",
                    "customer": "cust_456",
                    "source": "tok_mastercard",
                })
            ],
        )

        charge = client.create_charge(
            amount=500,
            currency="eur",
            customer_id="cust_456",
            source="tok_mastercard",
        )
        assert charge.id == "ch_test_001"

    @resp_lib.activate
    def test_card_declined_raises(self, client):
        resp_lib.add(
            resp_lib.POST,
            f"{BASE}/charges",
            json={"error": {"code": "card_declined", "message": "Your card was declined."}},
            status=402,
        )

        with pytest.raises(CardDeclinedError) as exc_info:
            client.create_charge(1000, "usd", "cust_1", "tok_declined")

        assert "declined" in str(exc_info.value).lower()
        assert exc_info.value.code == "card_declined"
        assert exc_info.value.http_status == 402

    @resp_lib.activate
    def test_rate_limit_raises(self, client):
        resp_lib.add(resp_lib.POST, f"{BASE}/charges", json={}, status=429)

        with pytest.raises(RateLimitError):
            client.create_charge(1000, "usd", "cust_1", "tok_visa")

    @resp_lib.activate
    def test_unknown_api_error_raises_base_payment_error(self, client):
        from exceptions import PaymentError

        resp_lib.add(
            resp_lib.POST,
            f"{BASE}/charges",
            json={"error": {"code": "processing_error", "message": "Something went wrong."}},
            status=500,
        )

        with pytest.raises(PaymentError) as exc_info:
            client.create_charge(1000, "usd", "cust_1", "tok_visa")

        assert exc_info.value.code == "processing_error"

    def test_connection_error_raises_network_error(self, client):
        import requests as req_lib
        from unittest.mock import patch

        with patch.object(client._session, "post", side_effect=req_lib.exceptions.ConnectionError("refused")):
            with pytest.raises(NetworkError, match="Connection failed"):
                client.create_charge(1000, "usd", "cust_1", "tok_visa")

    def test_timeout_raises_network_error(self, client):
        import requests as req_lib
        from unittest.mock import patch

        with patch.object(client._session, "post", side_effect=req_lib.exceptions.Timeout()):
            with pytest.raises(NetworkError, match="timed out"):
                client.create_charge(1000, "usd", "cust_1", "tok_visa")


class TestRetrieveCharge:

    @resp_lib.activate
    def test_retrieve_succeeded_charge(self, client, succeeded_charge_payload):
        resp_lib.add(
            resp_lib.GET,
            f"{BASE}/charges/ch_test_001",
            json=succeeded_charge_payload,
            status=200,
        )

        charge = client.retrieve_charge("ch_test_001")
        assert charge.id == "ch_test_001"
        assert charge.status == PaymentStatus.SUCCEEDED

    @resp_lib.activate
    def test_retrieve_not_found_raises(self, client):
        resp_lib.add(
            resp_lib.GET,
            f"{BASE}/charges/ch_bad",
            json={"error": {"code": "invalid_request", "message": "No such charge."}},
            status=404,
        )

        with pytest.raises(InvalidRequestError):
            client.retrieve_charge("ch_bad")


class TestCreateRefund:

    @resp_lib.activate
    def test_full_refund(self, client, refund_payload):
        resp_lib.add(
            resp_lib.POST,
            f"{BASE}/refunds",
            json=refund_payload,
            status=200,
        )

        refund = client.create_refund("ch_test_001")
        assert refund.id == "re_test_001"
        assert refund.charge_id == "ch_test_001"
        assert refund.amount == 2000

    @resp_lib.activate
    def test_partial_refund_sends_amount(self, client, refund_payload):
        partial = {**refund_payload, "amount": 500}
        resp_lib.add(
            resp_lib.POST,
            f"{BASE}/refunds",
            json=partial,
            status=200,
            match=[matchers.json_params_matcher({"charge": "ch_test_001", "amount": 500})],
        )

        refund = client.create_refund("ch_test_001", amount=500)
        assert refund.amount == 500


class TestAuthHeader:
    """Confirm the Bearer token is always sent."""

    @resp_lib.activate
    def test_authorization_header_sent(self, client, succeeded_charge_payload):
        def check_auth(request):
            assert request.headers.get("Authorization") == "Bearer sk_test_fake_key"
            return (200, {}, '{"id":"ch_test_001","amount":2000,"currency":"usd","status":"succeeded","customer":"cust_123","amount_refunded":0}')

        resp_lib.add_callback(resp_lib.POST, f"{BASE}/charges", callback=check_auth)
        client.create_charge(2000, "usd", "cust_123", "tok_visa")
