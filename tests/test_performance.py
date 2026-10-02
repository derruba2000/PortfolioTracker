from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import numpy as np
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from portfolio_management.db.base import Base
from portfolio_management.db.models import (
    Account,
    AssetClass,
    Broker,
    Portfolio,
    PriceHistory,
    Security,
    Transaction,
    TransactionType,
)
from portfolio_management.services.db_performance import (
    asset_price_history,
    cash_flow_history,
    portfolio_value_history,
    portfolio_value_facets,
)
from portfolio_management.services.performance import (
    benchmark_metrics,
    calculate_mwr,
    calculate_twr,
    correlation_matrix,
    drawdown_curve,
    historical_stress_tests,
    risk_metrics,
)
from portfolio_management.services.analysis_filters import APP_ACCOUNT_MODE_CHOICES
from portfolio_management.services.analytics import LIVE_MODE, SANDBOX_MODE
from portfolio_management.tabs.performance import (
    _default_window,
    _padded_axis_range,
    _portfolio_value_figure,
    _value_facets_figure,
)


def test_performance_data_layer_extracts_values_prices_and_external_flows(
    monkeypatch,
) -> None:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        broker = Broker(name="Broker")
        account = Account(broker=broker, name="Account", currency_code="GBP")
        portfolio = Portfolio(account=account, name="Portfolio")
        security = Security(
            ticker="ETF.L",
            name="ETF",
            asset_class=AssetClass.EQUITY,
            currency_code="GBP",
        )
        session.add_all(
            [
                Transaction(
                    portfolio=portfolio,
                    date=datetime(2026, 1, 1),
                    type=TransactionType.DEPOSIT,
                    quantity=100,
                    price=Decimal("1"),
                    fees=Decimal("0"),
                    total_value=Decimal("100"),
                    currency_exchange_rate=Decimal("1"),
                ),
                Transaction(
                    portfolio=portfolio,
                    security=security,
                    date=datetime(2026, 1, 1),
                    type=TransactionType.BUY,
                    quantity=10,
                    price=Decimal("10"),
                    fees=Decimal("0"),
                    total_value=Decimal("100"),
                    currency_exchange_rate=Decimal("1"),
                ),
                PriceHistory(
                    security=security,
                    date=date(2026, 1, 1),
                    close=Decimal("10"),
                ),
                PriceHistory(
                    security=security,
                    date=date(2026, 1, 2),
                    close=Decimal("11"),
                ),
            ]
        )
        session.commit()

    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    monkeypatch.setattr(
        "portfolio_management.services.db_performance.get_session_factory",
        lambda: factory,
    )

    values = portfolio_value_history(
        reporting_currency="GBP",
        end_date=date(2026, 1, 2),
    )
    flows = cash_flow_history(
        reporting_currency="GBP",
        end_date=date(2026, 1, 2),
    )
    prices = asset_price_history(end_date=date(2026, 1, 2))

    assert list(values["Portfolio Value"]) == [100.0, 110.0]
    facets = portfolio_value_facets(end_date=date(2026, 1, 2))
    for facet in ["Portfolio Accounts", "Asset Categories"]:
        totals = facets[facets["Facet"] == facet].groupby("Date")["Portfolio Value"].sum()
        assert totals.tolist() == [100.0, 110.0]
    assert facets[facets["Group"] == "Cash"]["Portfolio Value"].tolist() == [0.0, 0.0]
    assert portfolio_value_facets(account_mode=SANDBOX_MODE).empty
    assert portfolio_value_facets(portfolio_id=-1).empty
    scoped = portfolio_value_facets(start_date=date(2026, 1, 2), end_date=date(2026, 1, 2))
    assert set(scoped["Date"]) == {"2026-01-02"}
    figure = _value_facets_figure(facets, "Asset Categories", "GBP")
    assert {item.text for item in figure.layout.annotations} == {"Cash", "Equity"}
    assert len(figure.data) == 4
    assert figure.layout.yaxis.tickprefix == "GBP "

    assert flows.to_dict("records") == [{"Date": "2026-01-01", "Cash Flow": 100.0}]
    assert list(prices["Close"]) == [10.0, 11.0]


def test_portfolio_value_without_explicit_cash_uses_full_holding_value(
    monkeypatch,
) -> None:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        broker = Broker(name="Broker")
        account = Account(broker=broker, name="Account", currency_code="USD")
        portfolio = Portfolio(account=account, name="Portfolio")
        security = Security(
            ticker="ETF",
            name="ETF",
            asset_class=AssetClass.EQUITY,
            currency_code="USD",
        )
        session.add_all(
            [
                Transaction(
                    portfolio=portfolio,
                    security=security,
                    date=datetime(2026, 1, 1),
                    type=TransactionType.BUY,
                    quantity=10,
                    price=Decimal("10"),
                    fees=Decimal("0"),
                    total_value=Decimal("100"),
                    currency_exchange_rate=Decimal("1"),
                ),
                PriceHistory(
                    security=security,
                    date=date(2026, 1, 1),
                    close=Decimal("10"),
                ),
                PriceHistory(
                    security=security,
                    date=date(2026, 1, 2),
                    close=Decimal("11"),
                ),
            ]
        )
        session.commit()

    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    monkeypatch.setattr(
        "portfolio_management.services.db_performance.get_session_factory",
        lambda: factory,
    )

    values = portfolio_value_history(
        reporting_currency="USD",
        end_date=date(2026, 1, 2),
    )

    assert list(values["Portfolio Value"]) == [100.0, 110.0]


def test_performance_does_not_double_count_explicit_trade_settlement(
    monkeypatch,
) -> None:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        broker = Broker(name="Hargreaves Lansdown")
        account = Account(
            broker=broker,
            name="Stocks and Shares ISA",
            currency_code="GBP",
        )
        portfolio = Portfolio(account=account, name="Default Portfolio")
        holding_security = Security(
            ticker="VWRP",
            name="Vanguard Funds Plc (VWRP)",
            asset_class=AssetClass.EQUITY,
            currency_code="GBP",
        )
        priced_security = Security(
            ticker="VWRP.L",
            name="Vanguard FTSE All-World UCITS ETF",
            asset_class=AssetClass.EQUITY,
            currency_code="GBP",
        )
        session.add_all(
            [
                Transaction(
                    portfolio=portfolio,
                    date=datetime(2026, 6, 22),
                    type=TransactionType.DEPOSIT,
                    description="Transfer from EDGE Account",
                    quantity=0,
                    price=Decimal("0"),
                    fees=Decimal("0"),
                    total_value=Decimal("1000"),
                    currency_exchange_rate=Decimal("1"),
                ),
                Transaction(
                    portfolio=portfolio,
                    security=holding_security,
                    date=datetime(2026, 6, 23),
                    type=TransactionType.BUY,
                    description="Vanguard Funds Plc (VWRP)",
                    quantity=6,
                    price=Decimal("141.22"),
                    fees=Decimal("0"),
                    total_value=Decimal("847.32"),
                    currency_exchange_rate=Decimal("1"),
                ),
                Transaction(
                    portfolio=portfolio,
                    date=datetime(2026, 6, 23),
                    type=TransactionType.WITHDRAWAL,
                    description="Vanguard Funds Plc (VWRP)",
                    quantity=1,
                    price=Decimal("868.02"),
                    fees=Decimal("0"),
                    total_value=Decimal("868.02"),
                    currency_exchange_rate=Decimal("1"),
                ),
                PriceHistory(
                    security=priced_security,
                    symbol="VWRP.L",
                    date=date(2026, 6, 23),
                    close=Decimal("141.40"),
                ),
                PriceHistory(
                    security=priced_security,
                    symbol="VWRP.L",
                    date=date(2026, 6, 24),
                    close=Decimal("142.06"),
                ),
            ]
        )
        session.commit()
        portfolio_id = portfolio.id

    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    monkeypatch.setattr(
        "portfolio_management.services.db_performance.get_session_factory",
        lambda: factory,
    )

    values = portfolio_value_history(
        reporting_currency="GBP",
        end_date=date(2026, 6, 24),
        portfolio_id=portfolio_id,
    )
    flows = cash_flow_history(
        reporting_currency="GBP",
        end_date=date(2026, 6, 24),
        portfolio_id=portfolio_id,
    )

    assert list(values["Portfolio Value"]) == [1000.0, 980.38, 984.34]
    assert flows.to_dict("records") == [
        {"Date": "2026-06-22", "Cash Flow": 1000.0}
    ]


def test_return_drawdown_and_mwr_calculations() -> None:
    values = pd.DataFrame(
        {
            "Date": ["2025-01-01", "2025-12-31", "2026-01-01"],
            "Portfolio Value": [100.0, 110.0, 99.0],
        }
    )
    flows = pd.DataFrame(
        {"Date": ["2025-01-01"], "Cash Flow": [100.0]}
    )

    twr = calculate_twr(values, flows)
    mwr = calculate_mwr(values.iloc[:2], flows)
    drawdown = drawdown_curve(values)

    assert np.isclose(twr.iloc[1]["TWR"], 0.10)
    assert np.isclose(twr.iloc[2]["TWR"], -0.01)
    assert np.isclose(mwr.iloc[-1]["MWR"], 0.10, atol=0.002)
    assert np.isclose(drawdown.iloc[-1]["Drawdown"], -0.10)


def test_risk_benchmark_correlation_and_stress_metrics() -> None:
    index = pd.date_range("2026-01-01", periods=4)
    portfolio = pd.Series([0.01, -0.01, 0.02, 0.0], index=index)
    benchmark = pd.Series([0.005, -0.005, 0.01, 0.0], index=index)

    risk = risk_metrics(portfolio, benchmark, risk_free_rate=0.0)
    comparison = benchmark_metrics(portfolio, benchmark)
    correlations = correlation_matrix(
        pd.DataFrame(
            {
                "Date": list(index.astype(str)) * 2,
                "Ticker": ["A"] * 4 + ["B"] * 4,
                "Close": [100, 101, 100, 102, 200, 202, 200, 204],
            }
        )
    )
    stress = historical_stress_tests(
        pd.DataFrame(
            {
                "Date": ["2026-01-01", "2026-01-02"],
                "Portfolio Value": [100.0, 80.0],
            }
        ),
        {"Test Shock": (date(2026, 1, 1), date(2026, 1, 2))},
    )

    assert np.isfinite(risk["Volatility"])
    assert np.isclose(risk["Beta"], 2.0)
    assert np.isclose(comparison["R-Squared"], 1.0)
    assert set(correlations.columns) == {"A", "B"}
    assert np.isclose(stress.iloc[0]["Return"], -0.20)


def test_portfolio_value_figure_formats_currency_and_drill_down_name() -> None:
    figure = _portfolio_value_figure(
        pd.DataFrame(
            {
                "Date": ["2026-01-01", "2026-01-02"],
                "Portfolio Value": [1000.0, 1100.0],
            }
        ),
        "EUR",
        "42 | Broker / Account / Growth [LIVE]",
    )

    assert figure.layout.title.text == "Growth Value Evolution"
    assert figure.layout.yaxis.title.text == "Value (EUR)"
    assert figure.layout.yaxis.tickprefix == "EUR "
    assert figure.data[0].name == "Growth"
    assert list(figure.data[0].y) == [1000.0, 1100.0]


def test_default_performance_window_uses_last_30_days_when_available() -> None:
    values = pd.DataFrame(
        {
            "Date": pd.date_range("2026-01-01", periods=60).astype(str),
            "Portfolio Value": np.linspace(1000.0, 1200.0, 60),
        }
    )

    start_date, end_date = _default_window(values)

    assert start_date is not None
    assert end_date is not None
    assert (end_date - start_date).days == 29


def test_default_performance_window_uses_first_available_date_if_short_history() -> None:
    values = pd.DataFrame(
        {
            "Date": ["2026-03-01", "2026-03-10", "2026-03-15"],
            "Portfolio Value": [1000.0, 1020.0, 1010.0],
        }
    )

    start_date, end_date = _default_window(values)

    assert start_date == date(2026, 3, 1)
    assert end_date == date(2026, 3, 15)


def test_dynamic_axis_range_adds_five_percent_padding() -> None:
    lower, upper = _padded_axis_range(pd.Series([100.0, 200.0]))

    assert np.isclose(lower, 95.0)
    assert np.isclose(upper, 205.0)


def test_app_mode_filter_exposes_live_and_test_only() -> None:
    assert APP_ACCOUNT_MODE_CHOICES == [LIVE_MODE, SANDBOX_MODE]


def test_value_facets_percentage_uses_each_groups_start_and_secondary_axis() -> None:
    values = pd.DataFrame({
        "Date": ["2026-01-01", "2026-01-02"] * 3,
        "Facet": ["Portfolio Accounts"] * 6,
        "Group": ["A", "A", "B", "B", "C", "C"],
        "Portfolio Value": [100, 110, 200, 150, 0, 50],
    })
    figure = _value_facets_figure(values, "Portfolio Accounts", "EUR")
    assert np.allclose(figure.data[1].y, [0, 10])
    assert np.allclose(figure.data[3].y, [0, -25])
    assert all(np.isnan(value) for value in figure.data[5].y)
    for index in (0, 2, 4):
        primary, secondary = figure.data[index:index + 2]
        assert primary.xaxis == secondary.xaxis
        assert primary.yaxis != secondary.yaxis
        axis = figure.layout["yaxis" + secondary.yaxis.removeprefix("y")]
        assert axis.overlaying == primary.yaxis
        assert axis.side == "right"
        assert axis.ticksuffix == "%"
