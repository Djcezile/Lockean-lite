from dataclasses import dataclass
from datetime import datetime

from alpaca.trading.enums import OrderSide, PositionIntent, TimeInForce
from alpaca.trading.requests import ClosePositionRequest, LimitOrderRequest, MarketOrderRequest

from lockean_lite.alpaca_credentials import validate_paper_endpoint
from lockean_lite.authorization_receipt import (
    AuthorizationReceipt,
    verify_authorization_receipt,
)
from lockean_lite.lockean_authority import MAX_BETA_CONTRACTS
from lockean_lite.portfolio_gate import PortfolioEntryDecision
from lockean_lite.proposal_fingerprint import (
    fingerprint_trade_proposal,
)
from lockean_lite.alpaca_execution_adapter import build_managed_spread_close_order
from lockean_lite.session_loss_loop_policy import build_managed_exit_client_order_id
from lockean_lite.trade_proposal import (
    SPY_SHARE_ENTRY, VERTICALS, VERTICAL_CLOSE, vertical_symbols,
    INVERSE_ETF_ADD_STRATEGY, INVERSE_ETF_STRATEGY, INVERSE_ETF_SYMBOL, PAPER_SHARE_CLOSE,
    PAPER_SHARE_RISK_STOP, SH_ADD_ORDER_PREFIX, SH_INITIAL_ORDER_PREFIX,
    PAPER_SHARE_STOP_PREFIX, PAPER_SHARE_SYMBOLS, TradeProposal,
)

from lockean_lite.alpaca_execution_adapter import (
    build_authorized_mleg_limit_order,
    resolve_option_contract_symbols,
)

from datetime import datetime, timezone
from typing import Callable

@dataclass(frozen=True)
class ExecutionAuthorityDecision:
    allowed: bool
    reason: str

@dataclass(frozen=True)
class ExecutionSubmissionResult:
    submitted: bool
    reason: str
    broker_order: object | None = None

@dataclass(frozen=True)
class ExecutionProof:
    proposal_id: str
    proposal_fingerprint: str
    authorization_receipt_id: str
    authorization_verification: str
    broker_order_id: str


@dataclass(frozen=True)
class PaperExecutionGatewayResult:
    submitted: bool
    reason: str
    execution_proof: ExecutionProof | None = None

def validate_execution_authority(
    *,
    proposal: TradeProposal,
    receipt: AuthorizationReceipt | None,
    signing_key: bytes,
    now: datetime,
) -> ExecutionAuthorityDecision:
    if receipt is None:
        return ExecutionAuthorityDecision(
            allowed=False,
            reason="authorization_receipt_required",
        )

    proposal_fingerprint = fingerprint_trade_proposal(
        proposal
    )

    verification = verify_authorization_receipt(
        receipt=receipt,
        signing_key=signing_key,
        expected_proposal_fingerprint=proposal_fingerprint,
        now=now,
    )

    if not verification.valid:
        return ExecutionAuthorityDecision(
            allowed=False,
            reason=verification.reason,
        )

    return ExecutionAuthorityDecision(
        allowed=True,
        reason="execution_authority_valid",
    )


class PaperSubmissionUnconfirmed(RuntimeError):
    """Alpaca did not return a confirmed result for a submission attempt."""


def execute_authorized_paper_order(
    *,
    client,
    proposal: TradeProposal,
    receipt: AuthorizationReceipt | None,
    signing_key: bytes,
    now: datetime,
    before_submit: Callable[[], PortfolioEntryDecision] | None = None,
    submission_clock: Callable[[], datetime] | None = None,
) -> ExecutionSubmissionResult:
    base_url = getattr(client, "_base_url", None)
    if base_url is not None:
        validate_paper_endpoint(base_url)
    authority_decision = validate_execution_authority(
        proposal=proposal,
        receipt=receipt,
        signing_key=signing_key,
        now=now,
    )

    if not authority_decision.allowed:
        return ExecutionSubmissionResult(
            submitted=False,
            reason=authority_decision.reason,
        )

    validate_paper_endpoint(base_url)
    close_request = None
    if proposal.strategy in {PAPER_SHARE_CLOSE, PAPER_SHARE_RISK_STOP}:
        quantity = proposal.close_quantity
        if (
            proposal.symbol not in PAPER_SHARE_SYMBOLS or proposal.contracts != 0
            or proposal.legs or proposal.net_debit is not None or quantity is None
            or not quantity.is_finite() or quantity <= 0
            or before_submit is None or submission_clock is None
        ):
            return ExecutionSubmissionResult(False, "invalid_share_close_execution")
        if proposal.strategy == PAPER_SHARE_RISK_STOP:
            order_request = MarketOrderRequest(
                symbol=proposal.symbol, qty=quantity, side=OrderSide.SELL,
                position_intent=PositionIntent.SELL_TO_CLOSE, time_in_force=TimeInForce.DAY,
                extended_hours=False,
                client_order_id=PAPER_SHARE_STOP_PREFIX + fingerprint_trade_proposal(proposal)[:32],
            )
        else:
            close_request = ClosePositionRequest(qty=format(quantity, "f"))
    elif proposal.strategy in VERTICAL_CLOSE:
        if before_submit is None or submission_clock is None or not proposal.net_debit or proposal.net_debit >= 0:
            return ExecutionSubmissionResult(False, "invalid_spread_close")
        long, short = vertical_symbols(proposal)
        reason = {"option_stop_loss": "stop_loss_exit_submitted",
                  "option_take_profit": "take_profit_exit_submitted"}.get(proposal.strategy)
        tag = (build_managed_exit_client_order_id(reason=reason, option_type=proposal.legs[0].option_type)
               if reason else "ll-beta-out-" + fingerprint_trade_proposal(proposal)[:32])
        order_request = build_managed_spread_close_order(
            long_symbol=long, short_symbol=short, contracts=proposal.contracts,
            limit_credit=-proposal.net_debit, client_order_id=tag,
        )
    elif proposal.strategy in {INVERSE_ETF_STRATEGY, INVERSE_ETF_ADD_STRATEGY, SPY_SHARE_ENTRY}:
        price = proposal.net_debit
        if (
            proposal.symbol != ("SPY" if proposal.strategy == SPY_SHARE_ENTRY else INVERSE_ETF_SYMBOL) or type(proposal.contracts) is not int
            or not 1 <= proposal.contracts <= 1000 or proposal.legs or price is None
            or not price.is_finite() or price <= 0
            or before_submit is None or submission_clock is None
        ):
            return ExecutionSubmissionResult(False, "invalid_inverse_etf_execution")
        prefix = SH_ADD_ORDER_PREFIX if proposal.strategy == INVERSE_ETF_ADD_STRATEGY else SH_INITIAL_ORDER_PREFIX
        if proposal.strategy == SPY_SHARE_ENTRY:
            prefix = "ll-beta-spy-in-"
        order_request = LimitOrderRequest(
            client_order_id=prefix + fingerprint_trade_proposal(proposal)[:32],
            symbol=proposal.symbol, qty=proposal.contracts, side=OrderSide.BUY,
            time_in_force=TimeInForce.DAY, limit_price=float(price), extended_hours=False,
        )
    else:
        if proposal.strategy in VERTICALS and not 1 <= proposal.contracts <= MAX_BETA_CONTRACTS:
            return ExecutionSubmissionResult(False, "invalid_beta_spread_limits")
        contract_symbols = resolve_option_contract_symbols(client=client, proposal=proposal)
        if proposal.strategy in VERTICALS:
            expected = vertical_symbols(proposal)
            if (before_submit is None or submission_clock is None
                    or tuple(contract_symbols) != tuple(expected[0] if leg.side == "buy" else expected[1] for leg in proposal.legs)):
                return ExecutionSubmissionResult(False, "vertical_contract_mismatch")
        order_request = build_authorized_mleg_limit_order(
            proposal=proposal, contract_symbols=contract_symbols,
        )
    if before_submit is not None:
        entry_decision = before_submit()
        if not entry_decision.allowed:
            return ExecutionSubmissionResult(False, entry_decision.reason)
    if submission_clock is not None:
        authority_decision = validate_execution_authority(
            proposal=proposal, receipt=receipt, signing_key=signing_key,
            now=submission_clock(),
        )
        if not authority_decision.allowed:
            return ExecutionSubmissionResult(False, authority_decision.reason)
    validate_paper_endpoint(getattr(client, "_base_url", None))
    try:
        if close_request is None:
            broker_order = client.submit_order(order_data=order_request)
        else:
            broker_order = client.close_position(proposal.symbol, close_options=close_request)
    except Exception as error:
        raise PaperSubmissionUnconfirmed("paper_submission_unconfirmed") from error

    return ExecutionSubmissionResult(
        submitted=True,
        reason="paper_order_submitted",
        broker_order=broker_order,
    )

class PaperExecutionGateway:
    def __init__(
        self,
        *,
        client,
        signing_key: bytes,
        now_provider: Callable[[], datetime] | None = None,
        before_submit: Callable[[], PortfolioEntryDecision] | None = None,
    ):
        base_url = getattr(client, "_base_url", None)
        if base_url is not None:
            validate_paper_endpoint(base_url)
        self.client = client
        self.before_submit = before_submit
        self.signing_key = signing_key
        self.now_provider = (
            now_provider
            if now_provider is not None
            else lambda: datetime.now(timezone.utc)
        )

    def execute(
        self,
        proposal: TradeProposal,
        receipt: AuthorizationReceipt,
    ) -> PaperExecutionGatewayResult:
        submission_checks = {}
        if self.before_submit is not None:
            submission_checks = {
                "before_submit": self.before_submit, "submission_clock": self.now_provider,
            }
        result = execute_authorized_paper_order(
            client=self.client,
            proposal=proposal,
            receipt=receipt,
            signing_key=self.signing_key,
            now=self.now_provider(),
            **submission_checks,
        )

        if not result.submitted:
            return PaperExecutionGatewayResult(
                submitted=False,
                reason=result.reason,
            )

        broker_order_id = getattr(
            result.broker_order,
            "id",
            None,
        )

        if broker_order_id is None:
            return PaperExecutionGatewayResult(
                submitted=True,
                reason=(
                    "paper_order_submitted_"
                    "proof_unavailable"
                ),
            )

        proof = ExecutionProof(
            proposal_id=(
                proposal.proposal_id
            ),
            proposal_fingerprint=(
                fingerprint_trade_proposal(
                    proposal
                )
            ),
            authorization_receipt_id=(
                receipt.receipt_id
            ),
            authorization_verification=(
                "execution_authority_valid"
            ),
            broker_order_id=str(
                broker_order_id
            ),
        )

        return PaperExecutionGatewayResult(
            submitted=True,
            reason="paper_order_submitted",
            execution_proof=proof,
        )