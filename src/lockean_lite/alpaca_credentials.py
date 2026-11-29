import os
from dataclasses import dataclass, field

PAPER_ALPACA_URL = "https://paper-api.alpaca.markets"


class PaperEndpointError(ValueError):
    """An Alpaca trading endpoint failed the paper-only check."""


def validate_paper_endpoint(base_url: str) -> str:
    if base_url != PAPER_ALPACA_URL:
        raise PaperEndpointError(f"Alpaca trading endpoint must be {PAPER_ALPACA_URL}")
    return PAPER_ALPACA_URL


@dataclass(frozen=True)
class AlpacaCredentials:
    api_key: str = field(repr=False)
    secret_key: str = field(repr=False)
    base_url: str = PAPER_ALPACA_URL

    def __post_init__(self) -> None:
        validate_paper_endpoint(self.base_url)
        for name, value in (("ALPACA_API_KEY", self.api_key), ("ALPACA_SECRET_KEY", self.secret_key)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"missing_alpaca_credentials: {name}")


def load_alpaca_credentials_from_environment() -> AlpacaCredentials:
    for name in ("APCA_API_BASE_URL", "ALPACA_BASE_URL", "ALPACA_API_BASE_URL"):
        if name in os.environ:
            validate_paper_endpoint(os.environ[name])
    return AlpacaCredentials(
        api_key=os.environ.get("ALPACA_API_KEY", ""),
        secret_key=os.environ.get("ALPACA_SECRET_KEY", ""),
    )
