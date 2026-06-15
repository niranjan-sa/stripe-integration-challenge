class PaymentError(Exception):
    """Base exception for payment errors."""
    def __init__(self, message: str, code: str = None, http_status: int = None):
        super().__init__(message)
        self.code = code
        self.http_status = http_status


class CardDeclinedError(PaymentError):
    pass


class InsufficientFundsError(PaymentError):
    pass


class InvalidRequestError(PaymentError):
    pass


class RateLimitError(PaymentError):
    pass


class NetworkError(PaymentError):
    pass


class RefundError(PaymentError):
    pass
