from dataclasses import dataclass
from enum import Enum
from typing import Optional


class PaymentStatus(str, Enum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REFUNDED = "refunded"
    PARTIALLY_REFUNDED = "partially_refunded"


@dataclass
class Charge:
    id: str
    amount: int          # in cents
    currency: str
    status: PaymentStatus
    customer_id: str
    description: Optional[str] = None
    refunded_amount: int = 0

    @property
    def refundable_amount(self) -> int:
        return self.amount - self.refunded_amount

    @property
    def is_refundable(self) -> bool:
        return self.status == PaymentStatus.SUCCEEDED and self.refundable_amount > 0


@dataclass
class Refund:
    id: str
    charge_id: str
    amount: int
    status: str
    reason: Optional[str] = None
