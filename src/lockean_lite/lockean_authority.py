from dataclasses import dataclass
from decimal import Decimal

from lockean_lite.risk_policy import DynamicSpreadRisk
from lockean_lite.evidence_validation import ValidatedMarketEvidence
from lockean_lite.proposal_fingerprint import fingerprint_trade_proposal

from lockean_lite.risk_calculation import (
    calculate_bull_call_spread_maximum_loss,
)
from lockean_lite.trade_proposal import (
    INVERSE_ETF_ADD_STRATEGY, INVERSE_ETF_STRATEGY, INVERSE_ETF_SYMBOL, PAPER_SHARE_CLOSE, PAPER_SHARE_RISK_STOP,
    PAPER_SHARE_SYMBOLS, TradeProposal, SPY_SHARE_ENTRY, VERTICALS, VERTICAL_CLOSE, vertical_symbols,
)
from lockean_lite.paper_account_snapshot import PaperAccountSnapshot

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from lockean_lite.authorization_receipt import (
    AuthorizationReceipt,
    issue_authorization_receipt,
)


MAX_BETA_CONTRACTS = 25
MIN_OPTION_SPREAD_DEBIT = Decimal("0.20")


def option_spread_debit_floor(width: Decimal, budget: Decimal, *, swing: bool) -> Decimal:
    if swing and width == 1 and budget < MIN_OPTION_SPREAD_DEBIT * 100:
        return Decimal("0.10")
    return MIN_OPTION_SPREAD_DEBIT


SUPPORTED_STRATEGIES = frozenset(
    {
        "defined_risk_option",
    }
)

SUPPORTED_OPTION_TYPES = frozenset(
    {
        "call",
        "put",
    }
)


@dataclass(frozen=True)
class AuthorityDecision:
    status: str
    reason: str
    proposal_id: str
    authorization_receipt: AuthorizationReceipt | None = None


@dataclass(frozen=True)
class InverseEtfQuote:
    symbol: str
    bid: Decimal
    ask: Decimal
    timestamp: datetime

    def fresh_at(self, now: datetime) -> bool:
        return (
            self.timestamp.utcoffset() is not None
            and timedelta(0) <= now - self.timestamp <= timedelta(seconds=60)
        )


@dataclass(frozen=True)
class PaperCashAccount:
    status: str
    trading_blocked: bool
    currency: str
    cash: Decimal


@dataclass(frozen=True)
class PaperShareHolding:
    symbol: str
    quantity: Decimal


@dataclass(frozen=True)
class InverseEtfTranche:
    quantity: Decimal
    average_entry: Decimal
    stop_floor: Decimal
    active_tranches: int = 1


class LockeanAuthority:
   def __init__(
       self,
       maximum_allowed_loss: Decimal | None = None,
       authorization_signing_key: bytes | None = None,
       *, allow_beta_inverse_etf: bool = False, allow_beta_share_close: bool = False,
       beta_contract_cap: int | None = None, allow_beta_spy: bool = False,
       allow_vertical_close: bool = False, beta_pdt_swing: bool = False,
       vertical_risk_provider=None,
   ):
       self.beta_contract_cap = beta_contract_cap
       self.beta_pdt_swing = beta_pdt_swing
       self.vertical_risk_provider = vertical_risk_provider
       self.allow_beta_spy = allow_beta_spy
       self.allow_vertical_close = allow_vertical_close
       self.maximum_allowed_loss = maximum_allowed_loss
       self.allow_beta_inverse_etf = allow_beta_inverse_etf
       self.allow_beta_share_close = allow_beta_share_close
       self.authorization_signing_key = (
           authorization_signing_key
       )

   def _loss_exceeds_limit(self, maximum_loss: Decimal) -> bool:
       return (
           self.maximum_allowed_loss is not None
           and maximum_loss > self.maximum_allowed_loss
       )

   def evaluate_simulated_stock_entry(
       self, *, proposal_id: str, maximum_loss: Decimal, available_cash: Decimal,
   ) -> AuthorityDecision:
       """Check a fully paid simulated stock entry without issuing a receipt."""
       if not maximum_loss.is_finite() or maximum_loss <= 0:
           reason = "invalid_maximum_loss"
       elif self.maximum_allowed_loss is None:
           reason = "authorization_requirements_incomplete"
       elif self._loss_exceeds_limit(maximum_loss):
           reason = "max_loss_exceeds_limit"
       elif not available_cash.is_finite() or maximum_loss > available_cash:
           reason = "insufficient_buying_power"
       else:
           return AuthorityDecision("AUTHORIZED", "simulated_entry_allowed", proposal_id)
       return AuthorityDecision("REJECTED", reason, proposal_id)

   def evaluate(
        self,
        proposal: TradeProposal,
        account_snapshot: PaperAccountSnapshot | PaperCashAccount | None = None,
        validated_evidence: ValidatedMarketEvidence | None = None,
        *,
        inverse_etf_quote: InverseEtfQuote | None = None,
        share_holding: PaperShareHolding | None = None,
        inverse_etf_tranche: InverseEtfTranche | None = None,
        inverse_etf_share_cap: int = 1000,
        spread_holding=None, close_credit: Decimal | None = None,
    ) -> AuthorityDecision:
        if proposal.strategy in {PAPER_SHARE_CLOSE, PAPER_SHARE_RISK_STOP} and self.allow_beta_share_close:
            return self._evaluate_share_close(proposal, account_snapshot, share_holding)
        if proposal.close_quantity is not None:
            return AuthorityDecision("REJECTED", "unexpected_close_quantity", proposal.proposal_id)
        if proposal.strategy in {INVERSE_ETF_STRATEGY, INVERSE_ETF_ADD_STRATEGY} and self.allow_beta_inverse_etf:
            return self._evaluate_inverse_etf(
                proposal, account_snapshot, inverse_etf_quote, inverse_etf_tranche, inverse_etf_share_cap,
            )
        if proposal.strategy == SPY_SHARE_ENTRY and self.allow_beta_spy:
            return self._evaluate_inverse_etf(
                proposal, account_snapshot, inverse_etf_quote, inverse_etf_tranche, inverse_etf_share_cap,
            )
        if proposal.strategy in VERTICAL_CLOSE and self.allow_vertical_close:
            return self._evaluate_vertical_close(proposal, account_snapshot, spread_holding, close_credit)
        if proposal.strategy in VERTICALS and self.beta_contract_cap is not None:
            try:
                vertical_symbols(proposal)
            except (ValueError, ArithmeticError):
                return AuthorityDecision("REJECTED", "invalid_spy_vertical", proposal.proposal_id)
            price = proposal.net_debit
            if (type(self.beta_contract_cap) is not int or not 1 <= proposal.contracts <= self.beta_contract_cap <= MAX_BETA_CONTRACTS
                    or not self.authorization_signing_key or self.maximum_allowed_loss is None
                    or not self.maximum_allowed_loss.is_finite() or not 0 < self.maximum_allowed_loss <= 5000
                    or price is None or not price.is_finite() or price != price.quantize(Decimal(".01"))
                    or price > abs(proposal.legs[0].strike - proposal.legs[1].strike) - Decimal(".05")):
                return AuthorityDecision("REJECTED", "invalid_beta_spread_limits", proposal.proposal_id)
            budget = self.maximum_allowed_loss
            if isinstance(account_snapshot, PaperAccountSnapshot):
                if not account_snapshot.options_buying_power.is_finite():
                    return AuthorityDecision("REJECTED", "invalid_beta_spread_limits", proposal.proposal_id)
                budget = min(budget, account_snapshot.options_buying_power)
            width = abs(proposal.legs[0].strike - proposal.legs[1].strike)
            if price < option_spread_debit_floor(width, budget, swing=self.beta_pdt_swing):
                return AuthorityDecision("REJECTED", "option_spread_debit_below_minimum", proposal.proposal_id)
        elif proposal.strategy not in SUPPORTED_STRATEGIES or self.beta_contract_cap is not None:
            return AuthorityDecision(
                status="REJECTED",
                reason="unsupported_strategy",
                proposal_id=proposal.proposal_id,
            )

        if type(proposal.contracts) is not int or proposal.contracts <= 0:
            return AuthorityDecision(
                status="REJECTED",
                reason="invalid_contract_quantity",
                proposal_id=proposal.proposal_id,
            )

        if len(proposal.legs) != 2:
            return AuthorityDecision(
                status="REJECTED",
                reason="invalid_leg_count",
                proposal_id=proposal.proposal_id,
            )

        option_types = {
            leg.option_type
            for leg in proposal.legs
        }

        if (
            len(option_types) != 1
            or not option_types.issubset(
                SUPPORTED_OPTION_TYPES
            )
        ):
            return AuthorityDecision(
                status="REJECTED",
                reason="unsupported_option_type",
                proposal_id=proposal.proposal_id,
            )

        option_type = next(iter(option_types))

        sides = {leg.side for leg in proposal.legs}

        if sides != {"buy", "sell"}:
            return AuthorityDecision(
                status="REJECTED",
                reason="invalid_leg_sides",
                proposal_id=proposal.proposal_id,
            )

        expirations = {leg.expiration for leg in proposal.legs}

        if len(expirations) != 1:
            return AuthorityDecision(
                status="REJECTED",
                reason="expiration_mismatch",
                proposal_id=proposal.proposal_id,
            )

        buy_leg = next(
            leg for leg in proposal.legs
            if leg.side == "buy"
        )

        sell_leg = next(
            leg for leg in proposal.legs
            if leg.side == "sell"
        )

        if option_type == "call":
            strike_order_valid = (
                buy_leg.strike < sell_leg.strike
            )
        else:
            strike_order_valid = (
                buy_leg.strike > sell_leg.strike
            )

        if not strike_order_valid:
            return AuthorityDecision(
                status="REJECTED",
                reason="invalid_strike_order",
                proposal_id=proposal.proposal_id,
            )

        if proposal.net_debit is None:
            return AuthorityDecision(
                status="REJECTED",
                reason="missing_net_debit",
                proposal_id=proposal.proposal_id,
            )

        if proposal.net_debit <= 0:
            return AuthorityDecision(
                status="REJECTED",
                reason="invalid_net_debit",
                proposal_id=proposal.proposal_id,
            )

        # Maximum loss for either supported long debit vertical is the
        # premium paid. Preserve the existing independently calculated
        # debit-risk function while the strategy universe remains limited
        # to bull-call and bear-put debit spreads.
        maximum_loss = calculate_bull_call_spread_maximum_loss(
            net_debit=proposal.net_debit,
            contracts=proposal.contracts,
        )

        if self._loss_exceeds_limit(maximum_loss):
            return AuthorityDecision(
                status="REJECTED",
                reason="max_loss_exceeds_limit",
                proposal_id=proposal.proposal_id,
            )

        if (
            account_snapshot is not None
            and account_snapshot.status != "ACTIVE"
        ):
            return AuthorityDecision(
                status="REJECTED",
                reason="account_not_active",
                proposal_id=proposal.proposal_id,
            )

        if (
            account_snapshot is not None
            and account_snapshot.trading_blocked
        ):
            return AuthorityDecision(
                status="REJECTED",
                reason="account_trading_blocked",
                proposal_id=proposal.proposal_id,
            )

        if (
            account_snapshot is not None
            and account_snapshot.options_trading_level < 3
        ):
            return AuthorityDecision(
                status="REJECTED",
                reason="options_level_insufficient",
                proposal_id=proposal.proposal_id,
            )

        if (
            account_snapshot is not None
            and maximum_loss > account_snapshot.options_buying_power
        ):
            return AuthorityDecision(
                status="REJECTED",
                reason="insufficient_options_buying_power",
                proposal_id=proposal.proposal_id,
            )

        if account_snapshot is not None:
            if validated_evidence is None:
                return AuthorityDecision(
                    status="REJECTED",
                    reason="validated_evidence_required",
                    proposal_id=proposal.proposal_id,
                )

            proposal_fingerprint = fingerprint_trade_proposal(
                proposal
            )

            if (
                validated_evidence.proposal_fingerprint
                != proposal_fingerprint
            ):
                return AuthorityDecision(
                    status="REJECTED",
                    reason="validated_evidence_proposal_mismatch",
                    proposal_id=proposal.proposal_id,
                )

        if (
            self.maximum_allowed_loss is None
            or account_snapshot is None
            or validated_evidence is None
            or self.authorization_signing_key is None
        ):
            return AuthorityDecision(
                status="REJECTED",
                reason="authorization_requirements_incomplete",
                proposal_id=proposal.proposal_id,
            )

        if self.vertical_risk_provider is not None:
            try:
                evidence = self.vertical_risk_provider(proposal)
                if not isinstance(evidence, DynamicSpreadRisk):
                    raise ValueError("invalid_dynamic_risk_evidence")
                debit = Decimal(str(evidence.trusted_net_debit))
                if debit != proposal.net_debit:
                    return AuthorityDecision("REJECTED", "dynamic_trusted_debit_mismatch", proposal.proposal_id)
                ceiling = evidence.evaluate().quantity
            except Exception:
                return AuthorityDecision("REJECTED", "dynamic_risk_evidence_unavailable", proposal.proposal_id)
            if proposal.contracts > ceiling:
                return AuthorityDecision("REJECTED", "dynamic_contract_limit_exceeded", proposal.proposal_id)

        return self._authorize(proposal)

   def _evaluate_vertical_close(self, proposal, account, holding, credit):
       try:
           symbols = vertical_symbols(proposal)
       except (ValueError, ArithmeticError):
           return AuthorityDecision("REJECTED", "invalid_spy_vertical", proposal.proposal_id)
       if (holding is None or holding.underlying != "SPY"
               or (holding.long_symbol, holding.short_symbol) != symbols
               or holding.contracts != proposal.contracts
               or not self.authorization_signing_key
               or not isinstance(account, PaperCashAccount) or account.status != "ACTIVE" or account.trading_blocked
               or credit is None or not credit.is_finite() or credit <= 0
               or credit != credit.quantize(Decimal(".01")) or proposal.net_debit != -credit):
           return AuthorityDecision("REJECTED", "invalid_spread_close", proposal.proposal_id)
       return self._authorize(proposal)

   def _evaluate_inverse_etf(self, proposal, account, quote, tranche, share_cap) -> AuthorityDecision:
       price = proposal.net_debit
       if (
           proposal.symbol != ("SPY" if proposal.strategy == SPY_SHARE_ENTRY else INVERSE_ETF_SYMBOL)
           or type(proposal.contracts) is not int
           or not 1 <= proposal.contracts <= 1000 or proposal.legs or price is None
           or not price.is_finite() or price <= 0
       ):
           reason = "invalid_inverse_etf_proposal"
       elif self.maximum_allowed_loss is None or not self.authorization_signing_key:
           reason = "authorization_requirements_incomplete"
       elif proposal.strategy == INVERSE_ETF_ADD_STRATEGY and (
           not isinstance(tranche, InverseEtfTranche)
           or not all(value.is_finite() for value in (tranche.quantity, tranche.average_entry, tranche.stop_floor))
           or type(tranche.active_tranches) is not int or tranche.active_tranches != 1
           or tranche.quantity <= 0 or not 0 < tranche.average_entry < tranche.stop_floor < price
       ):
           reason = "pyramid_breakeven_not_confirmed"
       elif proposal.strategy != INVERSE_ETF_ADD_STRATEGY and tranche is not None:
           reason = "unexpected_existing_tranche"
       elif type(share_cap) is not int or not 1 <= share_cap <= 1000 or (
           proposal.contracts + (tranche.quantity if tranche else 0) > share_cap
       ):
           reason = "pyramid_share_cap_exceeded"
       elif not self.maximum_allowed_loss.is_finite() or self._loss_exceeds_limit(
           (proposal.contracts + (tranche.quantity if tranche else 0)) * price
       ):
           reason = "max_loss_exceeds_limit"
       elif (
           quote is None or quote.symbol != proposal.symbol
           or not quote.fresh_at(datetime.now(timezone.utc))
           or not quote.bid.is_finite() or not quote.ask.is_finite()
           or not 0 < quote.bid <= price <= quote.ask
           or (tranche is not None and quote.bid <= tranche.stop_floor)
           or price != price.quantize(Decimal("0.01"))
       ):
           reason = "inverse_etf_quote_invalid"
       elif not isinstance(account, PaperCashAccount) or account.status != "ACTIVE":
           reason = "account_not_active"
       elif account.trading_blocked:
           reason = "account_trading_blocked"
       elif account.currency != "USD" or not account.cash.is_finite() or account.cash < proposal.contracts * price:
           reason = "inverse_etf_insufficient_cash"
       else:
           return self._authorize(proposal)
       return AuthorityDecision("REJECTED", reason, proposal.proposal_id)

   def _evaluate_share_close(self, proposal, account, holding) -> AuthorityDecision:
       quantity = proposal.close_quantity
       if (
           proposal.symbol not in PAPER_SHARE_SYMBOLS or proposal.contracts != 0
           or proposal.legs or proposal.net_debit is not None
           or not isinstance(quantity, Decimal) or not quantity.is_finite() or quantity <= 0
       ):
           reason = "invalid_share_close_proposal"
       elif not self.authorization_signing_key:
           reason = "authorization_requirements_incomplete"
       elif not isinstance(account, PaperCashAccount) or account.status != "ACTIVE":
           reason = "account_not_active"
       elif account.trading_blocked:
           reason = "account_trading_blocked"
       elif (
           holding is None or holding.symbol != proposal.symbol
           or not holding.quantity.is_finite() or quantity > holding.quantity
       ):
           reason = "share_close_inventory_unavailable"
       else:
           return self._authorize(proposal)
       return AuthorityDecision("REJECTED", reason, proposal.proposal_id)

   def _authorize(self, proposal: TradeProposal) -> AuthorityDecision:
        proposal_fingerprint = fingerprint_trade_proposal(
            proposal
        )

        issued_at = datetime.now(timezone.utc)
        expires_at = issued_at + timedelta(seconds=30)

        receipt = issue_authorization_receipt(
            receipt_id=str(uuid4()),
            proposal_fingerprint=proposal_fingerprint,
            issued_at=issued_at,
            expires_at=expires_at,
            signing_key=self.authorization_signing_key,
        )

        return AuthorityDecision(
            status="AUTHORIZED",
            reason="authorization_granted",
            proposal_id=proposal.proposal_id,
            authorization_receipt=receipt,
        )
