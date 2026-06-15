"""
Unit tests for PaymentService business logic.
The PaymentClient is mocked with unittest.mock — no HTTP at all.
"""
import pytest
from unittest.mock import MagicMock, patch

from exceptions import InvalidRequestError, RefundError, CardDeclinedError
from models import Charge, PaymentStatus, Refund
from payment_service import PaymentService, MIN_CHARGE_AMOUNT, MAX_CHARGE_AMOUNT


def make_charge(**overrides) -> Charge:
    defaults = dict(
        id="ch_test_001",
        amount=2000,
        currency="usd",
        status=PaymentStatus.SUCCEEDED,
        customer_id="cust_123",
        description=None,
        refunded_amount=0,
    )
    defaults.update(overrides)
    return Charge(**defaults)


def make_refund(**overrides) -> Refund:
    defaults = dict(
        id="re_test_001",
        charge_id="ch_test_001",
        amount=2000,
        status="succeeded",
        reason=None,
    )
    defaults.update(overrides)
    return Refund(**defaults)


@pytest.fixture
def mock_client():
    return MagicMock()


@pytest.fixture
def svc(mock_client):
    return PaymentService(mock_client)


# ======================================================================
# charge_customer — validation
# ======================================================================

class TestChargeValidation:

    def test_empty_customer_id_raises(self, svc):
        with pytest.raises(InvalidRequestError, match="customer_id"):
            svc.charge_customer("", 2000, "usd", "tok_visa")

    def test_whitespace_customer_id_raises(self, svc):
        with pytest.raises(InvalidRequestError, match="customer_id"):
            svc.charge_customer("   ", 2000, "usd", "tok_visa")

    def test_negative_amount_raises(self, svc):
        with pytest.raises(InvalidRequestError, match="positive integer"):
            svc.charge_customer("cust_1", -1, "usd", "tok_visa")

    def test_zero_amount_raises(self, svc):
        with pytest.raises(InvalidRequestError, match="positive integer"):
            svc.charge_customer("cust_1", 0, "usd", "tok_visa")

    def test_amount_below_minimum_raises(self, svc):
        with pytest.raises(InvalidRequestError, match="at least"):
            svc.charge_customer("cust_1", MIN_CHARGE_AMOUNT - 1, "usd", "tok_visa")

    def test_amount_above_maximum_raises(self, svc):
        with pytest.raises(InvalidRequestError, match="exceed"):
            svc.charge_customer("cust_1", MAX_CHARGE_AMOUNT + 1, "usd", "tok_visa")

    def test_unsupported_currency_raises(self, svc):
        with pytest.raises(InvalidRequestError, match="Unsupported currency"):
            svc.charge_customer("cust_1", 2000, "xyz", "tok_visa")

    @pytest.mark.parametrize("currency", ["usd", "USD", "eur", "gbp", "cad", "aud"])
    def test_supported_currencies_pass(self, svc, mock_client, currency):
        mock_client.create_charge.return_value = make_charge(currency=currency.lower())
        svc.charge_customer("cust_1", 2000, currency, "tok_visa")
        mock_client.create_charge.assert_called_once()

    def test_non_integer_amount_raises(self, svc):
        with pytest.raises(InvalidRequestError, match="positive integer"):
            svc.charge_customer("cust_1", 20.50, "usd", "tok_visa")  # type: ignore


class TestChargeSuccess:

    def test_delegates_to_client(self, svc, mock_client):
        expected = make_charge()
        mock_client.create_charge.return_value = expected

        charge = svc.charge_customer("cust_123", 2000, "usd", "tok_visa", "A purchase")

        mock_client.create_charge.assert_called_once_with(
            amount=2000,
            currency="usd",
            customer_id="cust_123",
            source="tok_visa",
            description="A purchase",
        )
        assert charge is expected

    def test_card_declined_propagates(self, svc, mock_client):
        mock_client.create_charge.side_effect = CardDeclinedError("Declined")

        with pytest.raises(CardDeclinedError):
            svc.charge_customer("cust_1", 2000, "usd", "tok_declined")


# ======================================================================
# refund_payment — validation
# ======================================================================

class TestRefundValidation:

    def test_failed_charge_is_not_refundable(self, svc, mock_client):
        mock_client.retrieve_charge.return_value = make_charge(status=PaymentStatus.FAILED)

        with pytest.raises(RefundError, match="not refundable"):
            svc.refund_payment("ch_test_001")

    def test_already_refunded_charge_is_not_refundable(self, svc, mock_client):
        mock_client.retrieve_charge.return_value = make_charge(
            status=PaymentStatus.REFUNDED, refunded_amount=2000
        )

        with pytest.raises(RefundError):
            svc.refund_payment("ch_test_001")

    def test_partial_refund_exceeding_balance_raises(self, svc, mock_client):
        mock_client.retrieve_charge.return_value = make_charge(
            amount=2000, refunded_amount=1500  # only 500 left
        )

        with pytest.raises(InvalidRequestError, match="exceeds refundable"):
            svc.refund_payment("ch_test_001", amount=1000)

    def test_zero_refund_amount_raises(self, svc, mock_client):
        mock_client.retrieve_charge.return_value = make_charge()

        with pytest.raises(InvalidRequestError, match="positive"):
            svc.refund_payment("ch_test_001", amount=0)


class TestRefundSuccess:

    def test_full_refund(self, svc, mock_client):
        charge = make_charge(amount=2000)
        refund = make_refund(amount=2000)
        mock_client.retrieve_charge.return_value = charge
        mock_client.create_refund.return_value = refund

        result = svc.refund_payment("ch_test_001")

        mock_client.create_refund.assert_called_once_with(
            "ch_test_001", amount=None, reason=None
        )
        assert result is refund

    def test_partial_refund(self, svc, mock_client):
        charge = make_charge(amount=2000, refunded_amount=0)
        refund = make_refund(amount=500)
        mock_client.retrieve_charge.return_value = charge
        mock_client.create_refund.return_value = refund

        result = svc.refund_payment("ch_test_001", amount=500, reason="requested_by_customer")

        mock_client.create_refund.assert_called_once_with(
            "ch_test_001", amount=500, reason="requested_by_customer"
        )
        assert result.amount == 500


# ======================================================================
# get_payment_status
# ======================================================================

class TestGetPaymentStatus:

    @pytest.mark.parametrize("status", list(PaymentStatus))
    def test_returns_correct_status(self, svc, mock_client, status):
        mock_client.retrieve_charge.return_value = make_charge(status=status)
        result = svc.get_payment_status("ch_test_001")
        assert result == status

    def test_only_fetches_charge_once(self, svc, mock_client):
        mock_client.retrieve_charge.return_value = make_charge()
        svc.get_payment_status("ch_test_001")
        assert mock_client.retrieve_charge.call_count == 1
