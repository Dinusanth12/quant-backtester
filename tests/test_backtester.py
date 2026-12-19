"""Offline tests: metrics against hand-computed answers, execution costs, and a full engine run
on synthetic prices. Nothing here touches the network."""

import math

import numpy as np
import pandas as pd
import pytest

from qb.config import BacktesterConfig, DataConfig, PortfolioConfig, StrategyConfig
from qb.core.engine_vectorized import VectorizedEngine
from qb.core.execution import CommissionModel, SlippageModel
from qb.metrics.performance import PerformanceMetrics
from qb.strategies.mean_reversion import MeanReversionStrategy
from qb.strategies.momentum_cs import MomentumStrategy
from qb.strategies.momentum_volatility import MomentumVolatilityStrategy
from qb.strategies.multi_factor import MultiFactorStrategy
from qb.strategies.sma_crossover import SMAStrategy


def curve(navs):
    idx = pd.bdate_range("2024-01-01", periods=len(navs))
    return pd.DataFrame({"nav": navs}, index=idx)


# Metrics ------------------------------------------------------------------------------------

def test_total_return_and_drawdown():
    m = PerformanceMetrics(curve([100, 120, 90, 110]))
    assert m.total_return() == pytest.approx(0.10)
    assert m.max_drawdown() == pytest.approx(-0.25)  # 120 -> 90
    assert m.max_drawdown_duration() == 2


def test_cagr_counts_periods_not_bars():
    # 253 daily bars are 252 returns: exactly one year at 252 periods per year.
    navs = 100 * (1.10 ** (np.arange(253) / 252))
    assert PerformanceMetrics(curve(navs)).cagr() == pytest.approx(0.10, abs=1e-9)


def test_flat_curve_has_no_volatility_and_zero_sharpe():
    m = PerformanceMetrics(curve([100.0] * 30))
    assert m.annual_volatility() == 0.0
    assert m.sharpe_ratio() == 0.0


def test_sortino_uses_downside_deviation_over_all_periods():
    rets = np.array([0.02, -0.01, 0.03, -0.02, 0.01])
    navs = 100 * np.concatenate(([1.0], np.cumprod(1 + rets)))
    m = PerformanceMetrics(curve(navs), risk_free_rate=0.0)
    downside = math.sqrt(np.mean(np.minimum(rets, 0.0) ** 2)) * math.sqrt(252)
    assert m.sortino_ratio() == pytest.approx(m.cagr() / downside)


def test_sortino_with_no_losing_period_is_infinite_not_a_magic_number():
    m = PerformanceMetrics(curve([100, 101, 102, 103]), risk_free_rate=0.0)
    assert m.sortino_ratio() == float("inf")


def test_win_rate_and_profit_factor():
    m = PerformanceMetrics(curve([100, 110, 99, 108.9]))  # +10%, -10%, +10%
    assert m.win_rate() == pytest.approx(2 / 3)
    assert m.profit_factor() == pytest.approx(2.0)


# Execution costs ----------------------------------------------------------------------------

def test_fixed_bps_slippage():
    assert SlippageModel(fixed_bps=5).calculate(100, 50.0) == pytest.approx(2.5)


def test_volume_slippage_scales_with_participation():
    s = SlippageModel(model_type="volume_based", volume_ratio=0.1)
    assert s.calculate(1000, 10.0, daily_volume=100_000) == pytest.approx(10.0)  # 10 bps of $10,000
    assert s.calculate(1000, 10.0, daily_volume=0) == 0.0


def test_commission_models():
    assert CommissionModel(per_share_cost=0.005).calculate(200) == pytest.approx(1.0)
    assert CommissionModel(model_type="fixed", fixed_cost=4.95).calculate(1) == pytest.approx(4.95)
    with pytest.raises(ValueError):
        CommissionModel(model_type="nope").calculate(1)


# Engine, end to end -------------------------------------------------------------------------

def synthetic(n=260, seed=3):
    rng = np.random.default_rng(seed)
    t = np.arange(n)
    close = 100 + 15 * np.sin(t / 25) + rng.normal(0, 0.5, n).cumsum() * 0.2
    idx = pd.bdate_range("2023-01-02", periods=n)
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99,
                         "close": close, "volume": 1_000_000}, index=idx)


def run_engine(data, strategy=None):
    cfg = BacktesterConfig(
        name="ci",
        data=DataConfig(tickers=list(data), start_date="2023-01-02", end_date="2023-12-29",
                        data_source="csv", csv_path="unused.csv"),
        portfolio=PortfolioConfig(initial_capital=100_000),
        strategy=StrategyConfig(name="SMAStrategy", params={"fast_period": 5, "slow_period": 20}),
    )
    strategy = strategy or SMAStrategy({"fast_period": 5, "slow_period": 20})
    return VectorizedEngine(cfg, strategy).run(data, "ci")


def test_engine_runs_and_trades_on_synthetic_prices():
    data = {"AAA": synthetic()}
    result = run_engine(data)
    assert len(result.equity_curve) == len(data["AAA"])
    assert result.metrics["total_trades"] > 0
    assert np.isfinite(result.equity_curve["nav"]).all()
    assert (result.equity_curve["nav"] > 0).all()


def test_engine_is_deterministic():
    a = run_engine({"AAA": synthetic()}).equity_curve["nav"]
    b = run_engine({"AAA": synthetic()}).equity_curve["nav"]
    pd.testing.assert_series_equal(a, b)


@pytest.mark.parametrize("strategy", [
    MeanReversionStrategy(),
    MomentumStrategy({"top_n": 1, "lookback_period": 10, "rebalance_freq": 5}),
    MomentumVolatilityStrategy(),
    MultiFactorStrategy(),
], ids=lambda s: type(s).__name__)
def test_every_strategy_runs_through_the_engine(strategy):
    data = {"AAA": synthetic(seed=3), "BBB": synthetic(seed=8)}
    result = run_engine(data, strategy)
    nav = result.equity_curve["nav"]
    assert len(nav) == 260
    assert np.isfinite(nav).all() and (nav > 0).all()


def test_open_position_is_marked_to_market_at_the_end():
    # A steady uptrend: SMA buys once and never sells, so the run ends holding.
    n = 120
    close = np.linspace(100, 160, n)
    idx = pd.bdate_range("2023-01-02", periods=n)
    df = pd.DataFrame({"open": close, "high": close, "low": close, "close": close,
                       "volume": 1_000_000}, index=idx)
    result = run_engine({"UP": df})
    assert result.metrics["unrealized_pnl"] > 0
    assert result.metrics["final_nav"] == pytest.approx(result.equity_curve["nav"].iloc[-1])
    assert result.metrics["total_return"] > 0.2
