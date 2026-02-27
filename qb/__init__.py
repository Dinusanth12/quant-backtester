"""
Quant Backtester: Production-grade backtesting framework for stocks and ETFs.

This package provides a modular, testable backtesting engine with:
- Data ingestion (CSV, yfinance)
- Vectorized simulation engine
- Multiple strategy templates
- Comprehensive metrics and reporting
- Research tools (walk-forward, parameter sweeps)
- ML-driven feature research module
"""

__version__ = "0.1.0"
__author__ = "Research Engineering"

# Core exports
from qb.core.models import Bar, Order, Position, Signal, Trade, CorporateAction
from qb.core.portfolio import Portfolio
from qb.core.engine_vectorized import VectorizedEngine
from qb.strategies.base import BaseStrategy
from qb.config import BacktesterConfig

__all__ = [
    "Bar",
    "Order",
    "Position",
    "Signal",
    "Trade",
    "CorporateAction",
    "Portfolio",
    "VectorizedEngine",
    "BaseStrategy",
    "BacktesterConfig",
]
