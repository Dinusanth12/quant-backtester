"""
Base strategy class for all strategy implementations.

Strategies inherit from BaseStrategy and implement compute_signals().
Strategies receive prices and dates but have NO access to portfolio state
(ensuring reproducibility and preventing lookahead bias).
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import pandas as pd
import numpy as np

from qb.core.models import Signal
from qb.utils.logging import get_logger

logger = get_logger(__name__)


class BaseStrategy(ABC):
    """Abstract base class for trading strategies.
    
    Strategies are pure signal generators: they take market data
    and produce buy/sell/hold signals. They have no state and
    make deterministic decisions based on input data only.
    """
    
    def __init__(self, params: Optional[Dict[str, Any]] = None) -> None:
        """Initialize strategy.
        
        Args:
            params: Strategy-specific parameters.
        """
        self.params = params or {}
        self.logger = get_logger(self.__class__.__name__)
    
    @abstractmethod
    def compute_signals(
        self,
        data: Dict[str, pd.DataFrame],
        current_date: pd.Timestamp,
        current_prices: Dict[str, float],
    ) -> Dict[str, Signal]:
        """Generate trading signals for the current date.
        
        This method is called once per bar and should return
        signals for all tickers in the universe.
        
        Args:
            data: Dict mapping ticker -> full OHLCV DataFrame (all history).
            current_date: Current bar date.
            current_prices: Current prices {ticker -> float}.
            
        Returns:
            Dict mapping ticker -> Signal. Omitted tickers default to HOLD.
        """
        pass
    
    def _get_historical_data(
        self,
        data: Dict[str, pd.DataFrame],
        ticker: str,
        current_date: pd.Timestamp,
        lookback_days: int,
    ) -> pd.DataFrame:
        """Get historical data up to current_date (inclusive).
        
        Helper method for strategies to access historical window.
        
        Args:
            data: Full data dict.
            ticker: Ticker to get data for.
            current_date: Reference date.
            lookback_days: Number of days to look back.
            
        Returns:
            DataFrame slice from [current_date - lookback_days, current_date].
        """
        if ticker not in data:
            return pd.DataFrame()
        
        df = data[ticker]
        
        # Filter to current_date and earlier
        df_up_to_now = df[df.index <= current_date]
        
        if df_up_to_now.empty:
            return pd.DataFrame()
        
        # Keep last N rows
        return df_up_to_now.tail(lookback_days)
    
    def _create_signal(
        self,
        ticker: str,
        date: pd.Timestamp,
        action: str,
        weight: float = 0.0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Signal:
        """Create a signal (helper method).
        
        Args:
            ticker: Ticker.
            date: Signal date.
            action: 'BUY', 'SELL', or 'HOLD'.
            weight: Position weight [0, 1] (0=no position, 1=full).
            metadata: Additional metadata (score, reasoning, etc).
            
        Returns:
            Signal instance.
        """
        return Signal(
            ticker=ticker,
            date=date,
            action=action,
            weight=weight,
            metadata=metadata or {},
        )
