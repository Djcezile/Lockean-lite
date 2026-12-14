from dataclasses import dataclass
from decimal import Decimal

from lockean_lite.option_leg import OptionLeg


SPY_SHARE_ENTRY = "beta_spy_long"
VERTICALS = {"bull_call_spread": "call", "bear_put_spread": "put"}
VERTICAL_CLOSE = frozenset({"option_take_profit", "option_stop_loss", "option_eod", "option_manual"})
INVERSE_ETF_STRATEGY = "beta_inverse_etf_long"
INVERSE_ETF_SYMBOL = "SH"
INVERSE_ETF_ADD_STRATEGY = "beta_inverse_etf_add"
SH_INITIAL_ORDER_PREFIX = "ll-beta-sh-in-"
SH_ADD_ORDER_PREFIX = "ll-beta-sh-add-"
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

def vertical_symbols(proposal: TradeProposal) -> tuple[str, str]:
    """Canonical unadjusted SPY OCC symbols, long first. Close legs reverse the opening sides."""
    closing = proposal.strategy in VERTICAL_CLOSE
    long, short = sorted(proposal.legs, key=lambda leg: leg.side, reverse=closing)
    if (proposal.symbol != "SPY" or long.expiration != short.expiration
            or {long.side, short.side} != {"buy", "sell"}
            or long.option_type not in ("call", "put") or long.option_type != short.option_type
            or (not closing and VERTICALS.get(proposal.strategy) != long.option_type)
            or type(proposal.contracts) is not int or proposal.contracts <= 0
            or proposal.close_quantity is not None
            or not all(leg.strike.is_finite() and 0 < leg.strike < 100000
                       and leg.strike * 1000 == int(leg.strike * 1000) for leg in (long, short))
            or not (long.strike < short.strike if long.option_type == "call" else long.strike > short.strike)):
        raise ValueError("invalid_spy_vertical")
    prefix = f"SPY{long.expiration:%y%m%d}{long.option_type[0].upper()}"
    return (f"{prefix}{int(long.strike * 1000):08d}", f"{prefix}{int(short.strike * 1000):08d}")
