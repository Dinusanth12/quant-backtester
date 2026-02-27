"""
Core data models for the backtesting engine.

This module defines immutable data structures for bars, orders, positions,
signals, trades, and corporate actions.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, Literal, Optional
from datetime import datetime

import pandas as pd
import numpy as np


@dataclass(frozen=True)
class Bar:
    """OHLCV bar with optional adjusted prices.
    
    Represents a single time bar (e.g., daily) of price data for a security.
    Stores both raw and adjusted prices when available.
    
    Attributes:
        timestamp: UTC datetime of the bar.
        open: Opening price.
        high: High price.
        low: Low price.
        close: Closing price.
        volume: Trading volume in shares.
        adj_close: Adjusted closing price (for splits/dividends).
    """
    timestamp: pd.Timestamp
    open: float
    high: float
    low: float
    close: float
    volume: int
    adj_close: Optional[float] = None

    def __post_init__(self) -> None:
        """Validate bar data."""
        if not (self.low <= self.close <= self.high and 
                self.low <= self.open <= self.high):
            raise ValueError(
                f"Invalid OHLC values for {self.timestamp}: "
                f"O={self.open}, H={self.high}, L={self.low}, C={self.close}"
            )
        if self.volume < 0:
            raise ValueError(f"Negative volume not allowed: {self.volume}")


@dataclass(frozen=True)
class CorporateAction:
    """Corporate action (dividend or split).
    
    Attributes:
        ticker: Security ticker.
        date: Ex-date (UTC).
        action_type: 'DIVIDEND' or 'SPLIT'.
        value: Dividend per share or split multiplier.
    """
    ticker: str
    date: pd.Timestamp
    action_type: Literal['DIVIDEND', 'SPLIT']
    value: float

    def __post_init__(self) -> None:
        """Validate corporate action."""
        if self.action_type == 'SPLIT' and self.value <= 0:
            raise ValueError(f"Split multiplier must be positive: {self.value}")
        if self.action_type == 'DIVIDEND' and self.value < 0:
            raise ValueError(f"Dividend cannot be negative: {self.value}")


@dataclass
class Order:
    """Pending or filled order.
    
    Attributes:
        ticker: Security ticker.
        timestamp: Order creation time (UTC).
        side: 'BUY' or 'SELL'.
        quantity: Number of shares.
        order_type: 'MARKET' or 'LIMIT'.
        limit_price: Required for LIMIT orders.
        status: Current order status.
        fill_price: Executed price (None if not filled).
        fill_date: Execution date (None if not filled).
    """
    ticker: str
    timestamp: pd.Timestamp
    side: Literal['BUY', 'SELL']
    quantity: float
    order_type: Literal['MARKET', 'LIMIT']
    limit_price: Optional[float] = None
    status: Literal['PENDING', 'FILLED', 'CANCELLED'] = 'PENDING'
    fill_price: Optional[float] = None
    fill_date: Optional[pd.Timestamp] = None

    def __post_init__(self) -> None:
        """Validate order."""
        if self.quantity <= 0:
            raise ValueError(f"Quantity must be positive: {self.quantity}")
        if self.order_type == 'LIMIT' and self.limit_price is None:
            raise ValueError("LIMIT orders require limit_price")
        if self.order_type == 'LIMIT' and self.limit_price <= 0:
            raise ValueError(f"Limit price must be positive: {self.limit_price}")


@dataclass
class Position:
    """Current position in a ticker.
    
    Attributes:
        ticker: Security ticker.
        shares: Current share count (can be negative for short).
        average_cost: Average cost per share.
        entry_date: Date position was opened.
    """
    ticker: str
    shares: float
    average_cost: float
    entry_date: pd.Timestamp

    @property
    def is_open(self) -> bool:
        """Check if position is open (non-zero shares)."""
        return abs(self.shares) > 1e-8


@dataclass
class Signal:
    """Strategy signal for a security.
    
    Attributes:
        ticker: Security ticker.
        date: Signal date (UTC).
        action: 'BUY', 'SELL', or 'HOLD'.
        weight: Position weight (0.0 to 1.0, can exceed for leverage).
        limit_price: Optional limit price for execution.
        metadata: Additional signal metadata (e.g., score, reasoning).
    """
    ticker: str
    date: pd.Timestamp
    action: Literal['BUY', 'SELL', 'HOLD']
    weight: float
    limit_price: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validate signal."""
        if self.weight < 0:
            raise ValueError(f"Weight cannot be negative: {self.weight}")


@dataclass
class Trade:
    """Executed trade (entry or exit).
    
    Attributes:
        ticker: Security ticker.
        entry_date: Entry date.
        entry_price: Entry price.
        exit_date: Exit date (None if still open).
        exit_price: Exit price (None if still open).
        shares: Number of shares traded.
        side: 'LONG' or 'SHORT'.
        pnl: Profit/loss in dollars.
        pnl_percent: Profit/loss as percentage.
        holding_days: Days held (0 if still open).
    """
    ticker: str
    entry_date: pd.Timestamp
    entry_price: float
    shares: float
    side: Literal['LONG', 'SHORT'] = 'LONG'
    exit_date: Optional[pd.Timestamp] = None
    exit_price: Optional[float] = None
    pnl: float = 0.0
    pnl_percent: float = 0.0
    holding_days: int = 0

    def is_closed(self) -> bool:
        """Check if trade is closed."""
        return self.exit_date is not None and self.exit_price is not None


@dataclass
class ExecutionResult:
    """Result of order execution.
    
    Attributes:
        order: The order that was executed.
        slippage_cost: Slippage cost in dollars.
        commission: Commission paid in dollars.
        total_cost: slippage + commission.
    """
    order: Order
    slippage_cost: float
    commission: float

    @property
    def total_cost(self) -> float:
        """Total execution cost."""
        return self.slippage_cost + self.commission


@dataclass
class PortfolioSnapshot:
    """Portfolio state at a point in time.
    
    Attributes:
        timestamp: Snapshot time.
        cash: Available cash.
        positions: Open positions.
        total_value: Total portfolio value (cash + positions).
        leverage: Current leverage ratio.
        exposure: Current market exposure (as % of portfolio).
    """
    timestamp: pd.Timestamp
    cash: float
    positions: Dict[str, Position]
    total_value: float
    leverage: float
    exposure: float
