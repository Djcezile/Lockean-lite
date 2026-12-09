from dataclasses import dataclass
from decimal import Decimal

from lockean_lite.option_leg import OptionLeg


INVERSE_ETF_STRATEGY = "beta_inverse_etf_long"
INVERSE_ETF_SYMBOL = "SH"
PAPER_SHARE_CLOSE = "beta_share_close"
PAPER_SHARE_RISK_STOP = "beta_share_risk_stop"
PAPER_SHARE_STOP_PREFIX = "ll-beta-shsl-"
PAPER_SHARE_SYMBOLS = ("SPY", INVERSE_ETF_SYMBOL)


@dataclass(frozen=True)
class TradeProposal:
    proposal_id: str
    symbol: str
    strategy: str
    contracts: int
    legs: tuple[OptionLeg, ...] = ()
    net_debit: Decimal | None = None
    close_quantity: Decimal | None = None