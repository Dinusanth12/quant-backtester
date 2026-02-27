"""
Simple Moving Average Crossover strategy.

Logic:
- Generate BUY signal when fast MA crosses above slow MA
- Generate SELL signal when fast MA crosses below slow MA
"""

from typing import Dict, Optional, Any
import pandas as pd
import numpy as np

from qb.strategies.base import BaseStrategy
from qb.core.models import Signal


class SMAStrategy(BaseStrategy):
    """Simple Moving Average Crossover.
    
    Parameters (in params dict):
        fast_period: Fast MA period (default: 20)
        slow_period: Slow MA period (default: 50)
        min_price: Minimum price to trade (filter very cheap stocks)
    """
    
    def __init__(self, params: Optional[Dict[str, Any]] = None) -> None:
        """Initialize SMA strategy."""
        super().__init__(params)
        self.fast_period = self.params.get('fast_period', 20)
        self.slow_period = self.params.get('slow_period', 50)
        self.min_price = self.params.get('min_price', 1.0)
        self.last_signals: Dict[str, str] = {}  # Track last signal for crossover
    
    def compute_signals(
        self,
        data: Dict[str, pd.DataFrame],
        current_date: pd.Timestamp,
        current_prices: Dict[str, float],
    ) -> Dict[str, Signal]:
        """Generate SMA crossover signals.
        
        Args:
            data: Full OHLCV data for all tickers.
            current_date: Current bar date.
            current_prices: Current close prices.
            
        Returns:
            Dict mapping ticker -> Signal.
        """
        signals = {}
        
        for ticker, price in current_prices.items():
            # Skip if price too low
            if price < self.min_price:
                continue
            
            # Get historical data
            hist = self._get_historical_data(
                data, ticker, current_date, self.slow_period + 10
            )
            
            if len(hist) < self.slow_period:
                # Not enough data
                signals[ticker] = self._create_signal(
                    ticker, current_date, 'HOLD', 0.0
                )
                continue
            
            # Compute MAs
            fast_ma = hist['close'].rolling(window=self.fast_period).mean().iloc[-1]
            slow_ma = hist['close'].rolling(window=self.slow_period).mean().iloc[-1]
            
            # Check for NaN
            if pd.isna(fast_ma) or pd.isna(slow_ma):
                signals[ticker] = self._create_signal(
                    ticker, current_date, 'HOLD', 0.0
                )
                continue
            
            # Determine signal
            last_signal = self.last_signals.get(ticker, 'HOLD')
            
            if fast_ma > slow_ma and last_signal != 'BUY':
                action = 'BUY'
                weight = 1.0
                self.last_signals[ticker] = 'BUY'
            elif fast_ma < slow_ma and last_signal != 'SELL':
                action = 'SELL'
                weight = 0.0
                self.last_signals[ticker] = 'SELL'
            else:
                action = 'HOLD'
                weight = 1.0 if last_signal == 'BUY' else 0.0
            
            signals[ticker] = self._create_signal(
                ticker, current_date, action, weight,
                metadata={
                    'fast_ma': float(fast_ma),
                    'slow_ma': float(slow_ma),
                    'spread': float(fast_ma - slow_ma),
                }
            )
        
        return signals
