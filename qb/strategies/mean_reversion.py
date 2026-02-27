"""
Mean Reversion strategy using Bollinger Bands.

Logic:
- Identify overbought/oversold using Bollinger Bands (deviations from moving average)
- BUY when price hits lower band (oversold) or crosses above it
- SELL when price hits upper band (overbought) or crosses below it
- Exit when price reverts to mean (SMA)

Professional use case: Popular in hedge funds for tactical allocation.
"""

from typing import Dict, Optional, Any
import pandas as pd
import numpy as np

from qb.strategies.base import BaseStrategy
from qb.core.models import Signal


class MeanReversionStrategy(BaseStrategy):
    """Mean Reversion using Bollinger Bands.
    
    Parameters (in params dict):
        sma_period: SMA period for mean (default: 20)
        bb_std: Number of standard deviations for bands (default: 2.0)
        exit_threshold: Percent from mean to exit (default: 0.01 = 1%)
    """
    
    def __init__(self, params: Optional[Dict[str, Any]] = None) -> None:
        """Initialize mean reversion strategy."""
        super().__init__(params)
        self.sma_period = self.params.get('sma_period', 20)
        self.bb_std = self.params.get('bb_std', 2.0)
        self.exit_threshold = self.params.get('exit_threshold', 0.01)
        self.positions: Dict[str, str] = {}  # Track entry state
    
    def compute_signals(
        self,
        data: Dict[str, pd.DataFrame],
        current_date: pd.Timestamp,
        current_prices: Dict[str, float],
    ) -> Dict[str, Signal]:
        """Generate mean reversion signals using Bollinger Bands.
        
        Args:
            data: Full OHLCV data for all tickers.
            current_date: Current bar date.
            current_prices: Current close prices.
            
        Returns:
            Dict mapping ticker -> Signal.
        """
        signals = {}
        
        for ticker, price in current_prices.items():
            # Get historical data
            hist = self._get_historical_data(
                data, ticker, current_date, self.sma_period + 20
            )
            
            if len(hist) < self.sma_period:
                signals[ticker] = self._create_signal(
                    ticker, current_date, 'HOLD', 0.0
                )
                continue
            
            closes = hist['close'].values
            
            # Calculate Bollinger Bands
            sma = np.mean(closes[-self.sma_period:])
            std = np.std(closes[-self.sma_period:])
            
            upper_band = sma + self.bb_std * std
            lower_band = sma - self.bb_std * std
            
            current_pos = self.positions.get(ticker, 'FLAT')
            
            # Entry logic
            if current_pos == 'FLAT':
                if price <= lower_band:
                    # Oversold: BUY
                    action = 'BUY'
                    weight = 1.0
                    self.positions[ticker] = 'LONG'
                elif price >= upper_band:
                    # Overbought: SELL (if shorting allowed)
                    action = 'SELL'
                    weight = 0.0
                    self.positions[ticker] = 'SHORT'
                else:
                    action = 'HOLD'
                    weight = 0.0
            
            # Exit logic
            elif current_pos == 'LONG':
                # Exit when price reverts toward mean
                distance_from_mean = (price - sma) / sma
                if distance_from_mean <= self.exit_threshold:
                    action = 'SELL'
                    weight = 0.0
                    self.positions[ticker] = 'FLAT'
                else:
                    action = 'HOLD'
                    weight = 1.0
            
            elif current_pos == 'SHORT':
                distance_from_mean = (sma - price) / sma
                if distance_from_mean <= self.exit_threshold:
                    action = 'BUY'
                    weight = 0.0
                    self.positions[ticker] = 'FLAT'
                else:
                    action = 'HOLD'
                    weight = 0.0
            
            else:
                action = 'HOLD'
                weight = 0.0
            
            signals[ticker] = self._create_signal(
                ticker, current_date, action, weight,
                metadata={
                    'sma': float(sma),
                    'upper_band': float(upper_band),
                    'lower_band': float(lower_band),
                    'current_price': float(price),
                    'std': float(std),
                }
            )
        
        return signals
