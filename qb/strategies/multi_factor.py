"""
Multi-Factor Signal strategy combining Momentum, RSI, and Trend.

Logic:
- Momentum: Recent price momentum (ROC)
- RSI: Relative Strength Index for momentum confirmation (30-70 bands)
- Trend: Long-term trend direction (50-day MA)
- BUY: Strong momentum + RSI not extreme + trending up
- SELL: Weak momentum OR RSI overbought OR trend breaks down

Professional use case: Used by systematic hedge funds and algo traders.
Combines multiple technical factors for robust signals.
"""

from typing import Dict, Optional, Any
import pandas as pd
import numpy as np

from qb.strategies.base import BaseStrategy
from qb.core.models import Signal


class MultiFactorStrategy(BaseStrategy):
    """Multi-Factor Strategy: Momentum + RSI + Trend.
    
    Parameters (in params dict):
        momentum_period: Momentum lookback (default: 10)
        rsi_period: RSI period (default: 14)
        trend_period: Long-term trend MA period (default: 50)
        rsi_oversold: RSI oversold threshold (default: 30)
        rsi_overbought: RSI overbought threshold (default: 70)
        momentum_threshold: Min momentum to trigger signal (default: 0.005)
    """
    
    def __init__(self, params: Optional[Dict[str, Any]] = None) -> None:
        """Initialize multi-factor strategy."""
        super().__init__(params)
        self.momentum_period = self.params.get('momentum_period', 10)
        self.rsi_period = self.params.get('rsi_period', 14)
        self.trend_period = self.params.get('trend_period', 50)
        self.rsi_oversold = self.params.get('rsi_oversold', 30)
        self.rsi_overbought = self.params.get('rsi_overbought', 70)
        self.momentum_threshold = self.params.get('momentum_threshold', 0.005)
        self.positions: Dict[str, bool] = {}
    
    def _calculate_rsi(self, prices: np.ndarray, period: int = 14) -> float:
        """Calculate RSI (Relative Strength Index)."""
        if len(prices) < period + 1:
            return 50.0
        
        deltas = np.diff(prices[-period-1:])
        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)
        
        avg_gain = np.mean(gains)
        avg_loss = np.mean(losses)
        
        if avg_loss == 0:
            return 100.0 if avg_gain > 0 else 50.0
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return float(rsi)
    
    def compute_signals(
        self,
        data: Dict[str, pd.DataFrame],
        current_date: pd.Timestamp,
        current_prices: Dict[str, float],
    ) -> Dict[str, Signal]:
        """Generate multi-factor signals.
        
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
                data, ticker, current_date,
                max(self.momentum_period, self.rsi_period, self.trend_period) + 20
            )
            
            if len(hist) < max(self.momentum_period, self.rsi_period, self.trend_period):
                signals[ticker] = self._create_signal(
                    ticker, current_date, 'HOLD', 0.0
                )
                continue
            
            closes = hist['close'].values
            
            # Factor 1: Momentum (Rate of Change)
            momentum = (closes[-1] - closes[-self.momentum_period-1]) / closes[-self.momentum_period-1]
            
            # Factor 2: RSI
            rsi = self._calculate_rsi(closes, self.rsi_period)
            
            # Factor 3: Trend (MA)
            trend_ma = np.mean(closes[-self.trend_period:])
            trend_direction = 1 if closes[-1] > trend_ma else -1
            
            is_holding = self.positions.get(ticker, False)
            
            # Combined signal logic
            # BUY: Positive momentum + RSI not oversold + Trending up + RSI not overbought
            if not is_holding:
                momentum_signal = momentum >= self.momentum_threshold
                rsi_signal = self.rsi_oversold < rsi < self.rsi_overbought
                trend_signal = trend_direction > 0
                
                if momentum_signal and rsi_signal and trend_signal:
                    action = 'BUY'
                    weight = 1.0
                    self.positions[ticker] = True
                else:
                    action = 'HOLD'
                    weight = 0.0
            
            # SELL: Weak momentum OR RSI extreme OR Trend breaks
            else:
                momentum_signal = momentum >= self.momentum_threshold
                rsi_signal = self.rsi_oversold < rsi < self.rsi_overbought
                trend_signal = trend_direction > 0
                
                # Exit if any factor turns negative
                if not (momentum_signal and rsi_signal and trend_signal):
                    action = 'SELL'
                    weight = 0.0
                    self.positions[ticker] = False
                else:
                    action = 'HOLD'
                    weight = 1.0
            
            signals[ticker] = self._create_signal(
                ticker, current_date, action, weight,
                metadata={
                    'momentum': float(momentum),
                    'rsi': float(rsi),
                    'trend_direction': int(trend_direction),
                    'trend_ma': float(trend_ma),
                    'rsi_range': f"{self.rsi_oversold}-{self.rsi_overbought}",
                }
            )
        
        return signals
