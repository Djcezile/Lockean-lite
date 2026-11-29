"""Validated session health event."""
from dataclasses import dataclass
import re


_EVENT_CODE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


@dataclass(frozen=True)
class AlertEvent:
    code: str
    message: str

    def __post_init__(self):
        if _EVENT_CODE.fullmatch(self.code) is None:
            raise ValueError("alert_code_invalid")
        if (
            not self.message
            or len(self.message) > 240
            or "\n" in self.message
            or "\r" in self.message
        ):
            raise ValueError("alert_message_invalid")
