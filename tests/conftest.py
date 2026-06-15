import pytest
from payment_client import PaymentClient
from payment_service import PaymentService


@pytest.fixture
def api_key():
    return "sk_test_fake_key"


@pytest.fixture
def client(api_key):
    return PaymentClient(api_key=api_key, base_url="https://api.payments.example.com/v1")


@pytest.fixture
def service(client):
    return PaymentService(client)


# ------------------------------------------------------------------
# Reusable response payloads
# ------------------------------------------------------------------

@pytest.fixture
def succeeded_charge_payload():
    return {
        "id": "ch_test_001",
        "amount": 2000,
        "currency": "usd",
        "status": "succeeded",
        "customer": "cust_123",
        "description": "Test charge",
        "amount_refunded": 0,
    }


@pytest.fixture
def refund_payload():
    return {
        "id": "re_test_001",
        "charge": "ch_test_001",
        "amount": 2000,
        "status": "succeeded",
        "reason": "requested_by_customer",
    }
