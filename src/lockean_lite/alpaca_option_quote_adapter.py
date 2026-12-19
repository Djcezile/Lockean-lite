from collections.abc import Mapping
from datetime import date, datetime, timedelta
from decimal import Decimal

from alpaca.data.requests import (
    OptionLatestQuoteRequest,
)
from alpaca.trading.enums import ContractType
from alpaca.trading.requests import (
    GetOptionContractsRequest,
)

from lockean_lite.option_quote_snapshot import (
    OptionQuoteSnapshot,
)


EMPTY_OPTION_CHAIN = "option_candidate_universe_empty"


class OptionDiscoveryError(ValueError):
    """Sanitized discovery failure. Only a verified empty chain permits fallback."""


def _decimal_string(
    value: Decimal,
) -> str:
    return format(
        value.normalize(),
        "f",
    )


def _option_type_text(contract_type) -> str:
    if contract_type == ContractType.CALL:
        return "call"
    if contract_type == ContractType.PUT:
        return "put"
    raise ValueError(
        "unsupported_option_type"
    )


def _translate_alpaca_option_quote(
    *,
    contract,
    quote,
    allowed_types,
) -> OptionQuoteSnapshot:
    if not contract.tradable:
        raise ValueError(
            "option_contract_not_tradable"
        )

    if contract.type not in allowed_types:
        raise ValueError(
            "unsupported_option_type"
        )

    bid_price = Decimal(
        str(quote.bid_price)
    )

    ask_price = Decimal(
        str(quote.ask_price)
    )

    if (
        bid_price < 0
        or ask_price <= 0
        or bid_price > ask_price
    ):
        raise ValueError(
            "invalid_option_quote"
        )

    return OptionQuoteSnapshot(
        contract_symbol=contract.symbol,
        underlying_symbol=(
            contract.underlying_symbol
        ),
        option_type=_option_type_text(
            contract.type
        ),
        strike=Decimal(
            str(contract.strike_price)
        ),
        expiration=(
            contract.expiration_date
        ),
        bid_price=bid_price,
        ask_price=ask_price,
        quote_timestamp=(
            quote.timestamp
        ),
        source="alpaca",
    )


def translate_alpaca_option_quote(
    *,
    contract,
    quote,
) -> OptionQuoteSnapshot:
    # Preserve the original call-only public contract for existing callers.
    return _translate_alpaca_option_quote(
        contract=contract,
        quote=quote,
        allowed_types={ContractType.CALL},
    )


def translate_alpaca_directional_option_quote(
    *,
    contract,
    quote,
) -> OptionQuoteSnapshot:
    return _translate_alpaca_option_quote(
        contract=contract,
        quote=quote,
        allowed_types={
            ContractType.CALL,
            ContractType.PUT,
        },
    )


def _contract_request(expiration, minimum_strike, maximum_strike, contract_type, *, page_token=None):
    return GetOptionContractsRequest(
        underlying_symbols=["SPY"],
        expiration_date=expiration,
        type=contract_type,
        strike_price_gte=_decimal_string(minimum_strike),
        strike_price_lte=_decimal_string(maximum_strike),
        limit=100,
        page_token=page_token,
    )


def _read_spy_candidate_quotes(
    *,
    trading_client,
    option_data_client,
    expiration: date,
    minimum_strike: Decimal,
    maximum_strike: Decimal,
    contract_type,
) -> tuple[OptionQuoteSnapshot, ...]:
    response = trading_client.get_option_contracts(
        _contract_request(expiration, minimum_strike, maximum_strike, contract_type)
    )

    contracts = tuple(
        contract
        for contract in (
            response.option_contracts
            or []
        )
        if contract.tradable
    )

    if not contracts:
        return ()

    symbols = tuple(
        contract.symbol
        for contract in contracts
    )

    quotes = (
        option_data_client
        .get_option_latest_quote(
            OptionLatestQuoteRequest(
                symbol_or_symbols=list(
                    symbols
                ),
            )
        )
    )

    snapshots = []

    for contract in contracts:
        quote = quotes.get(
            contract.symbol
        )

        if quote is None:
            continue

        try:
            snapshot = (
                translate_alpaca_directional_option_quote(
                    contract=contract,
                    quote=quote,
                )
            )
        except ValueError:
            continue

        snapshots.append(
            snapshot
        )

    return tuple(snapshots)


def read_spy_call_candidate_quotes(
    *,
    trading_client,
    option_data_client,
    expiration: date,
    minimum_strike: Decimal,
    maximum_strike: Decimal,
) -> tuple[OptionQuoteSnapshot, ...]:
    snapshots = _read_spy_candidate_quotes(
        trading_client=trading_client,
        option_data_client=option_data_client,
        expiration=expiration,
        minimum_strike=minimum_strike,
        maximum_strike=maximum_strike,
        contract_type=ContractType.CALL,
    )

    if not snapshots:
        raise ValueError(
            "option_candidate_universe_empty"
        )

    return tuple(
        sorted(
            snapshots,
            key=lambda snapshot: (
                snapshot.strike,
                snapshot.contract_symbol,
            ),
        )
    )


def _option_provider_read(method, *args):
    try:
        return method(*args)
    except Exception as error:
        raise OptionDiscoveryError("option_provider_error") from error


def _verified_contracts(trading, expiration, minimum_strike, maximum_strike):
    contracts = {}
    for kind in (ContractType.CALL, ContractType.PUT):
        token = None
        tokens = set()
        for _ in range(20):
            page = _option_provider_read(
                trading.get_option_contracts,
                _contract_request(expiration, minimum_strike, maximum_strike, kind, page_token=token),
            )
            rows = getattr(page, "option_contracts", None)
            if not isinstance(rows, (tuple, list)):
                raise OptionDiscoveryError("option_provider_error")
            for row in rows:
                if type(getattr(row, "expiration_date", None)) is not date:
                    raise OptionDiscoveryError("option_contract_metadata_invalid")
                if row.expiration_date != expiration:
                    raise OptionDiscoveryError("option_expiration_invalid")
                try:
                    strike = Decimal(str(row.strike_price))
                    if (
                        row.underlying_symbol != "SPY" or row.type != kind
                        or not isinstance(row.symbol, str) or not row.symbol.strip()
                        or type(row.tradable) is not bool or not strike.is_finite()
                        or not minimum_strike <= strike <= maximum_strike
                    ):
                        raise ValueError
                except (AttributeError, ArithmeticError, ValueError) as error:
                    raise OptionDiscoveryError("option_contract_metadata_invalid") from error
                if row.symbol in contracts:
                    raise OptionDiscoveryError("option_contract_metadata_invalid")
                if row.tradable:
                    contracts[row.symbol] = row
            token = getattr(page, "next_page_token", None)
            if token is None:
                break
            if not isinstance(token, str) or not token or token in tokens:
                raise OptionDiscoveryError("option_provider_error")
            tokens.add(token)
        else:
            raise OptionDiscoveryError("option_provider_error")
    return contracts


def _read_verified_directional_quotes(trading, option_data, expiration, minimum_strike, maximum_strike, quote_clock):
    contracts = _verified_contracts(trading, expiration, minimum_strike, maximum_strike)
    if not contracts:
        raise OptionDiscoveryError(EMPTY_OPTION_CHAIN)

    observed = {}
    symbols = sorted(contracts)
    for offset in range(0, len(symbols), 100):
        response = _option_provider_read(
            option_data.get_option_latest_quote,
            OptionLatestQuoteRequest(symbol_or_symbols=symbols[offset:offset + 100]),
        )
        if not isinstance(response, Mapping):
            raise OptionDiscoveryError("option_provider_error")
        observed.update(response)

    now = _option_provider_read(quote_clock)
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise OptionDiscoveryError("option_provider_error")
    snapshots = []
    for symbol in symbols:
        quote = observed.get(symbol)
        if quote is None:
            raise OptionDiscoveryError("option_quote_unavailable")
        at = getattr(quote, "timestamp", None)
        if not isinstance(at, datetime) or at.utcoffset() is None:
            raise OptionDiscoveryError("option_quote_invalid")
        if not timedelta(0) <= now - at <= timedelta(seconds=60):
            raise OptionDiscoveryError("option_quote_stale")
        try:
            snapshot = translate_alpaca_directional_option_quote(contract=contracts[symbol], quote=quote)
            if not all(price.is_finite() for price in (snapshot.bid_price, snapshot.ask_price)):
                raise ValueError
        except (AttributeError, ArithmeticError, ValueError) as error:
            raise OptionDiscoveryError("option_quote_invalid") from error
        snapshots.append(snapshot)
    return tuple(sorted(snapshots, key=lambda quote: (quote.option_type, quote.strike, quote.contract_symbol)))


def read_spy_directional_candidate_quotes(
    *,
    trading_client,
    option_data_client,
    expiration: date,
    minimum_strike: Decimal,
    maximum_strike: Decimal,
    quote_clock=None,
) -> tuple[OptionQuoteSnapshot, ...]:
    if quote_clock is not None:
        return _read_verified_directional_quotes(
            trading_client, option_data_client, expiration, minimum_strike, maximum_strike, quote_clock,
        )
    snapshots = (
        _read_spy_candidate_quotes(
            trading_client=trading_client,
            option_data_client=option_data_client,
            expiration=expiration,
            minimum_strike=minimum_strike,
            maximum_strike=maximum_strike,
            contract_type=ContractType.CALL,
        )
        + _read_spy_candidate_quotes(
            trading_client=trading_client,
            option_data_client=option_data_client,
            expiration=expiration,
            minimum_strike=minimum_strike,
            maximum_strike=maximum_strike,
            contract_type=ContractType.PUT,
        )
    )

    if not snapshots:
        raise ValueError(
            "option_candidate_universe_empty"
        )

    return tuple(
        sorted(
            snapshots,
            key=lambda snapshot: (
                snapshot.option_type,
                snapshot.strike,
                snapshot.contract_symbol,
            ),
        )
    )
