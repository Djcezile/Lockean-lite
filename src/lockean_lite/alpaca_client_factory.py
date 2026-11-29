from alpaca.trading.client import TradingClient
from lockean_lite.alpaca_credentials import (
    AlpacaCredentials,
    PAPER_ALPACA_URL,
    load_alpaca_credentials_from_environment,
)


def create_paper_trading_client(
    api_key: str,
    secret_key: str,
    *,
    base_url: str = PAPER_ALPACA_URL,
) -> TradingClient:
    AlpacaCredentials(api_key, secret_key, base_url)
    # alpaca-py uses the canonical paper endpoint when paper=True.
    return TradingClient(
        api_key=api_key,
        secret_key=secret_key,
        paper=True,
    )

def create_paper_trading_client_from_environment() -> TradingClient:
    credentials = load_alpaca_credentials_from_environment()

    return create_paper_trading_client(
        api_key=credentials.api_key,
        secret_key=credentials.secret_key,
    )