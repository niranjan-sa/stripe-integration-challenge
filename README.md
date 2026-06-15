# Stripe-Style Integration Challenge

A backend integration exercise covering HTTP client design, business logic layering, and testing strategy — modelled after a real Stripe onsite challenge.

## Project Layout

```
stripe-integration-challenge/
├── exceptions.py          # Typed exception hierarchy
├── models.py              # Domain models (Charge, Refund, PaymentStatus)
├── payment_client.py      # HTTP client — auth, retries, error mapping
├── payment_service.py     # Business logic — validation, orchestration
└── tests/
    ├── conftest.py
    ├── test_payment_client.py   # HTTP-level tests (uses `responses`)
    └── test_payment_service.py  # Business logic tests (pure mocks)
```

## Key Design Decisions

| Decision | Rationale |
|---|---|
| Two-layer architecture (client + service) | Client owns HTTP concerns; service owns domain rules. Easy to swap the HTTP layer. |
| Typed exception hierarchy | Callers can catch `CardDeclinedError` specifically without parsing strings. |
| `responses` library for HTTP tests | Intercepts at the transport layer; tests real serialization without network I/O. |
| `MagicMock` for service tests | Service tests only care about business rules, not HTTP behaviour. |
| Retry via `urllib3.Retry` | Transparent retries on 5xx/network errors without cluttering business code. |

## Running Tests

```bash
pip install -r requirements.txt
pytest
pytest --cov=. --cov-report=term-missing   # with coverage
```

## Challenge Extensions (interview follow-ups)

1. **Idempotency** — Add `Idempotency-Key` header support to `create_charge` and write tests proving duplicate requests return the cached result.
2. **Webhooks** — Implement `verify_webhook_signature(payload, sig_header, secret)` using HMAC-SHA256.
3. **Pagination** — `list_charges(customer_id, limit, starting_after)` with cursor-based iteration.
4. **Rate-limit retry** — Honour the `Retry-After` header when a 429 is received.
5. **Async** — Rewrite `PaymentClient` using `httpx.AsyncClient` and test with `pytest-asyncio`.
