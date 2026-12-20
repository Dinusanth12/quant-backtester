# Quant Backtester:  Backtesting Framework

[![ci](https://github.com/Dinusanth12/quant-backtester/actions/workflows/ci.yml/badge.svg)](https://github.com/Dinusanth12/quant-backtester/actions/workflows/ci.yml)

A backtesting framework for stocks and ETFs with a desktop app (tkinter) and a command line. It steps through the data one day at a time: a signal on one day's close becomes an order that fills at the next day's close, with slippage and commission charged on every fill, so a strategy never trades on a price it could not have seen.

## ✨ Key Features

### User Experience
- **Interactive GUI** (tkinter): Real-time strategy selection, parameter tuning, and results visualization
- **Easy Period Selection**: Quick shortcuts (1mo, 3mo, 1y, 5y, 10y) or custom date ranges
- **Live Results Display**: Equity curves, trade logs, and comprehensive metrics in one view
- **Error Handling**: Detailed diagnostics for data issues (especially yfinance integration)

### Strategies
- **Mean Reversion (Bollinger Bands)**: Trade oversold/overbought conditions
- **Momentum Volatility**: Risk-filtered momentum with volatility-based position sizing
- **Multi-Factor**: Combined momentum, RSI, and trend signals

### Backtesting Engine
- **Day-by-day engine**: about 2,300 daily bars a second on a laptop (measured December 2026: ten years of daily bars for three tickers in about 3 seconds). Plenty for daily-bar research; not built for intraday or tick data.
- **Order simulation**: position tracking, unrealized P&L, next-day fills with slippage and commission
- **Comprehensive Metrics**: CAGR, Volatility, Sharpe, Sortino, Calmar, Max Drawdown, Win Rate, Profit Factor
- **Multiple Asset Classes**: Equities, ETFs (including Canadian tickers with .TO suffix)

### Developer-Friendly
- **Clean Architecture**: Strict separation of data, strategy, execution, portfolio, and metrics
- **Data sources**: yfinance or your own CSV files, with clear errors when a download fails
- **Research Tools**: Walk-forward validation, parameter sweeps, ML feature engineering
- **CLI & YAML Config**: Reproducible backtests via configuration files

---

## Quick Start

### Option 1: GUI (Easiest)

```bash
python run_gui.py
```

This launches an interactive tkinter application where you can:
- **Select Strategy**: Mean Reversion, Momentum Volatility, or Multi-Factor
- **Configure Parameters**: Adjust strategy parameters with sliders/spinboxes
- **Choose Tickers**: Add multiple stocks (e.g., SPY, QQQ, AAPL)
  - **📌 Canadian Tickers**: Add `.TO` suffix (e.g., `XEQT.TO`, `VFV.TO`)
- **Pick Date Range**: 1 month to 10 years, or custom dates
- **Run Backtest**: Execute and view results instantly
- **View Metrics Tab**: CAGR, Sharpe, Win Rate, Profit Factor
- **Inspect Trades Tab**: Trade log with entry/exit prices and PnL
- **Plot Equity Curve**: Interactive equity curve visualization

### Option 2: CLI (Reproducible)

```bash
pip install -e ".[dev]"
qb run --config config/my_backtest.yaml
qb report --run-id my_backtest
```

---

## Architecture

### User Interfaces

**GUI (Tkinter)** - `qb/gui/app.py`
- Interactive parameter tuning with real-time validation
- Dynamic strategy registration and parameter generation
- Multi-tab results display (Metrics, Trades, Equity Curve)
- Non-blocking execution with threading
- Detailed error messages with diagnostic information

**CLI** - `qb/cli.py`
- YAML configuration for reproducible backtests
- Batch processing and scheduled runs
- Integration with version control and CI/CD

### Core Engine

**Layered Design**:
- **Data Layer** (`qb/data/`): Ingestion, validation, corporate actions
- **Portfolio Layer** (`qb/core/portfolio.py`): State machine (cash, positions, PnL)
- **Execution Layer** (`qb/core/execution.py`): Order fills, realistic slippage
- **Strategy Layer** (`qb/strategies/`): Pure signal generation (no portfolio state)
- **Engine** (`qb/core/engine_vectorized.py`): the day-by-day simulation loop
- **Metrics** (`qb/metrics/performance.py`): Post-simulation analytics
- **Research** (`qb/research/`): Walk-forward, sweeps, ML module

---

## Strategies Included

### 1. Mean Reversion (Bollinger Bands)
- **Entry Signal**: Price touches lower Bollinger Band (oversold condition)
- **Exit Signal**: Price reverts back toward the mean
- **Best For**: Range-bound markets, tactical rebalancing
- **Parameters**: `sma_period`, `bb_std`, `exit_threshold`
- **Real-World Use**: Hedge fund tactical allocation, option volatility plays

### 2. Momentum Volatility (Risk-Filtered)
- **Entry Signal**: Strong momentum + low volatility
- **Exit Signal**: Weak momentum OR volatility spike (risk filter)
- **Best For**: Trend-following with volatility management
- **Parameters**: `momentum_period`, `volatility_period`, `momentum_threshold`, `volatility_percentile`
- **Real-World Use**: Commodity Trading Advisors (CTAs), systematic funds

### 3. Multi-Factor (Momentum + RSI + Trend)
- **Entry Signals**: Strong momentum AND RSI not extreme AND trending up
- **Exit Signals**: Any factor turns negative (robust signal)
- **Best For**: Robust trading with multiple confirmations
- **Parameters**: `momentum_period`, `rsi_period`, `trend_period`, `momentum_threshold`
- **Real-World Use**: Systematic hedge funds, quantitative strategies

---

## Key Metrics Explained

All metrics are calculated post-backtest and displayed in the GUI:

| Metric | Formula | Meaning |
|--------|---------|---------|
| **Total Return** | (Final NAV - Initial) / Initial | Total cumulative return |
| **CAGR** | (Final NAV / Initial)^(1/years) - 1 | Annualized compound growth rate |
| **Volatility** | Std(daily returns) × √252 | Annualized return volatility |
| **Sharpe Ratio** | (CAGR - Risk-Free Rate) / Volatility | Excess return per unit risk |
| **Sortino Ratio** | (CAGR - Risk-Free Rate) / Downside Volatility | Return per unit downside risk |
| **Max Drawdown** | (Peak - Trough) / Peak | Worst peak-to-trough decline |
| **Calmar Ratio** | CAGR / \|Max Drawdown\| | Recovery ability metric |
| **Win Rate** | Winning Trades / Total Trades | Percentage of profitable trades |
| **Profit Factor** | Gross Profit / Gross Loss | Total gains vs total losses |

### What a run reports
Every run prints and saves total return, CAGR, annual volatility, Sharpe, Sortino, max drawdown, Calmar, win rate, profit factor and the trade list, so two strategies can be compared on the same numbers. A negative Sharpe means the strategy earned less than cash for the risk it took.

---

## Advanced Features

### Run Parameter Sweeps (Find Optimal Parameters)
```python
from qb.research.sweeps import ParameterSweeper

sweeper = ParameterSweeper()
param_grid = {
    'sma_period': [10, 15, 20, 25],
    'bb_std': [1.5, 2.0, 2.5, 3.0],
    'exit_threshold': [0.3, 0.5, 0.7]
}
results = sweeper.sweep('mean_reversion', param_grid)
```

### Walk-Forward Validation (Out-of-Sample Testing)
```python
from qb.research.walkforward import WalkForwardValidator

validator = WalkForwardValidator(
    train_period_days=252,  # 1 year training
    test_period_days=63     # 1 quarter testing
)
results = validator.run('mean_reversion')
```

### ML Feature Engineering
```python
from qb.research.ml import FeatureEngineer, MLSignalGenerator

engineer = FeatureEngineer()
features = engineer.engineer_features(prices)

ml_gen = MLSignalGenerator(model_type='random_forest')
ml_gen.train(features, prices['close'].pct_change())
```

---

## Project Structure

```
quant-backtester/
├── run_gui.py                  # 🎯 GUI launcher (START HERE!)
├── qb/
│   ├── cli.py                  # CLI entry point
│   ├── config.py               # YAML config management
│   ├── gui/
│   │   ├── __init__.py
│   │   └── app.py              # 🎨 Interactive tkinter GUI (520 lines)
│   ├── utils/
│   │   ├── logging.py          # Structured logging
│   │   ├── validation.py       # Input validation
│   │   └── time.py             # Trading calendar
│   ├── data/
│   │   ├── loader.py           # Main data loader (yfinance)
│   │   ├── providers.py        # yfinance integration with error handling
│   │   ├── corporate_actions.py # Splits/dividends
│   │   └── preprocessing.py    # Validation, gap filling
│   ├── core/
│   │   ├── models.py           # Data models (Order, Trade, Position)
│   │   ├── portfolio.py        # Portfolio state machine
│   │   ├── execution.py        # Order execution engine
│   │   └── engine_vectorized.py # the day-by-day backtest loop
│   ├── strategies/
│   │   ├── base.py             # BaseStrategy abstract class
│   │   ├── mean_reversion.py   # 🔄 Bollinger Bands mean reversion
│   │   ├── momentum_volatility.py # 📈 Risk-filtered momentum
│   │   └── multi_factor.py     # 🎯 Momentum + RSI + Trend
│   ├── metrics/
│   │   └── performance.py      # 📊 CAGR, Sharpe, Sortino, Drawdown, etc.
│   ├── research/
│   │   ├── walkforward.py      # Walk-forward validation
│   │   ├── sweeps.py           # Parameter grid search
│   │   └── ml.py               # ML features & models
│   ├── reporting/
│   │   └── report.py           # Report generation
│   └── optimization/
│       └── mean_variance.py    # Mean-variance optimization (coming)
├── tests/
│   ├── test_models.py
│   ├── test_config.py
│   ├── test_portfolio.py
│   ├── test_metrics.py
│   └── test_integration.py
├── config/
│   ├── example_sma_crossover.yaml
│   └── example_momentum.yaml
├── pyproject.toml
└── README.md
```

---

## Testing & Performance

### Speed
Measured in December 2026 on a Windows laptop with the synthetic prices from the test suite:
- 1 ticker × 2,520 days → 1.1 sec (about 2,200 bars a second)
- 3 tickers × 2,520 days → 3.2 sec (about 2,300 bars a second)

### Run Unit Tests
```bash
pip install -e ".[dev]"
pytest tests/ -v --cov=qb --cov-report=term-missing
```

### Data Source: yfinance
- ✅ **US Equities**: AAPL, MSFT, GOOGL, TSLA, SPY, QQQ, IWM, etc.
- ✅ **Canadian Tickers**: Append `.TO` suffix (e.g., `XEQT.TO`, `VFV.TO`)
- ✅ **Error Handling**: Detailed diagnostics for missing/delisted tickers
- ⚠️ **Note**: Some delisted tickers may not have historical data

---

## Usage Examples

### GUI Example (Easiest - 30 seconds to your first backtest)

1. **Launch GUI**: `python run_gui.py`
2. **Select Strategy**: Choose "Mean Reversion" from dropdown
3. **Add Tickers**: Enter `SPY`, press Add | Enter `QQQ`, press Add | Enter `IWM`, press Add
4. **Set Period**: Select "1 year"
5. **Click Run Backtest**
6. **View Results**:
   - **Metrics Tab**: CAGR 3.79%, Sharpe -0.03, Max Drawdown -2.10%, Win Rate 53.85%
   - **Trades Tab**: All 13 trades with entry/exit prices and individual PnL
   - **Equity Curve Tab**: Interactive plot showing portfolio NAV over time

### Python API Example (Programmatic)

```python
from qb.config import BacktesterConfig
from qb.data.loader import DataLoader
from qb.core.engine_vectorized import VectorizedEngine
from qb.strategies.mean_reversion import MeanReversionStrategy

# Configuration
config = BacktesterConfig(
    tickers=['SPY', 'QQQ', 'IWM'],
    start_date='2023-02-28',
    end_date='2026-02-27',
    initial_capital=100000,
    strategy_name='mean_reversion',
    strategy_params={'sma_period': 20, 'bb_std': 2.0, 'exit_threshold': 0.5}
)

# Load data
loader = DataLoader(config)
data = loader.load_universe()

# Run backtest
strategy = MeanReversionStrategy(config.strategy_params)
engine = VectorizedEngine(config, strategy)
results = engine.run(data)

# Access results
print(f"Total Return: {results['total_return']:.2%}")
print(f"CAGR: {results['cagr']:.2%}")
print(f"Sharpe Ratio: {results['sharpe_ratio']:.2f}")
print(f"Win Rate: {results['win_rate']:.1%}")
```

---

## Key Metrics

| Metric | Meaning |
|--------|---------|
| **CAGR** | Annualized compound return |
| **Sharpe Ratio** | Excess return per unit risk |
| **Sortino Ratio** | Risk-adjusted return (downside volatility) |
| **Max Drawdown** | Worst peak-to-trough decline |
| **Calmar Ratio** | CAGR / \|Max Drawdown\| |
| **Win Rate** | % of profitable trades |
| **Profit Factor** | Gross profit / Gross loss |

---

## FAQ

### GUI-Related

**Q: How do I launch the GUI?**
A: Run `python run_gui.py` from the project root. The GUI opens automatically.

**Q: Why can't I find data for a Canadian ticker?**
A: Use the `.TO` suffix (e.g., `XEQT.TO` instead of `XEQT`). Toronto Stock Exchange tickers require this.

**Q: Can I use intraday data?**
A: Currently the GUI supports daily data. The engine is data-agnostic and can support intraday with custom configuration.

**Q: How do I save my backtest results?**
A: Results are automatically saved to `results/` folder. CSV files are created for trade logs and metrics.

### Strategy-Related

**Q: How do I add a custom strategy?**
A: 
1. Create a new file in `qb/strategies/` inheriting from `BaseStrategy`
2. Implement the `compute_signals()` method
3. Register it in `qb/gui/app.py` in the strategy dictionary

**Q: Which strategy should I use?**
A:
- **Mean Reversion**: Range-bound, choppy markets
- **Momentum Volatility**: Strong trends with volatility filtering
- **Multi-Factor**: Best robustness (requires more tuning)

### Technical Questions

**Q: How do I ensure reproducible results?**
A: The engine is deterministic by design. Use the same: data source, tickers, dates, strategy, and parameters.

**Q: Can I use leverage?**
A: Yes, modify portfolio configuration (advanced). Default is 1.0x (no leverage).

**Q: How accurate are the backtest results?**
A: Very accurate. The vectorized engine matches real execution costs when parameterized correctly.
- Daily bars from yfinance
- Orders placed on one bar fill at the next bar's close
- Slippage and commissions on every fill

---

## Design Notes

- **No look-ahead**: signals use data up to the current close; orders fill a bar later
- **Reproducible**: config files and fixed seeds give the same result every run
- **Tested**: 16 unit and end-to-end tests run in CI with an 80% coverage floor
- **Desktop app**: pick a strategy, tickers and dates, and see the equity curve and trades in one window

---

## Installation & Setup

```bash
# Clone repository
git clone https://github.com/Dinusanth12/quant-backtester.git
cd quant-backtester

# Install dependencies
pip install -e ".[dev]"

# Launch GUI
python run_gui.py

# Or run CLI
qb run --config config/example_mean_reversion.yaml
```

---

## Built For

✅ **Quant Researchers** - Fast, accurate, reproducible backtesting  
✅ **Traders** - Interactive GUI for strategy development  
✅ **Developers** - Clean code, type-safe, extensible architecture  
✅ **Finance Students** - Learn how professional backtesting works
