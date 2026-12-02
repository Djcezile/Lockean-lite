from dataclasses import dataclass
from decimal import Decimal

from lockean_lite.option_leg import OptionLeg


INVERSE_ETF_STRATEGY = "beta_inverse_etf_long"
INVERSE_ETF_SYMBOL = "SH"


@dataclass(frozen=True)
class TradeProposal:
    proposal_id: str
    symbol: str
    strategy: str
    contracts: int
    legs: tuple[OptionLeg, ...] = ()
    net_debit: Decimal | None = None