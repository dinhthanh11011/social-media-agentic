"""Exceptions a step can raise to steer the runner."""
from datetime import datetime


class StepFailed(Exception):
    """The step failed; the runner retries it up to `retries` times."""


class RetryLater(Exception):
    """Not a failure: try again at `retry_at` (usage limits, throttling)."""

    def __init__(self, retry_at: datetime, reason: str):
        super().__init__(reason)
        self.retry_at = retry_at
        self.reason = reason


class Cancelled(Exception):
    pass
