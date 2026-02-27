"""
Cross-sectional momentum strategy.

Logic:
- Rank all tickers by recent return (1-month)
- Buy top N (highest momentum)
- Sell bottom N (lowest momentum)
- Rebalance monthly
"""

from typing import Dict, Optional, Any, List, Tuple
import pandas as pd
import numpy as np

from qb.strategies.base import BaseStrategy
from qb.core.models import Signal


class MomentumStrategy(BaseStrategy):
    """Cross-sectional momentum (top/bottom N).
    
    Parameters (in params dict):
        lookback_period: Lookback for return calculation (default: 21, ~1 month)
        top_n: Number of top performers to hold (default: 5)
        bottom_n: Number of bottom performers to short (default: 0)
        rebalance_freq: Rebalance frequency in days (default: 21)
    """
    
    def __init__(self, params: Optional[Dict[str, Any]] = None) -> None:
        """Initialize momentum strategy."""
        super().__init__(params)
        self.lookback_period = self.params.get('lookback_period', 21)
        self.top_n = self.params.get('top_n', 5)
        self.bottom_n = self.params.get('bottom_n', 0)
        self.rebalance_freq = self.params.get('rebalance_freq', 21)
        self.last_rebalance_date = None
        self.current_holdings: List[str] = []
    
    def compute_signals(
        self,
        data: Dict[str, pd.DataFrame],
        current_date: pd.Timestamp,
        current_prices: Dict[str, float],
    ) -> Dict[str, Signal]:
        """Generate momentum signals.
        
        Args:
            data: Full OHLCV data.
            current_date: Current bar date.
            current_prices: Current prices.
            
        Returns:
            Dict mapping ticker -> Signal.
        """
        signals = {}
        
        # Check if we should rebalance
        should_rebalance = False
        if self.last_rebalance_date is None:
            should_rebalance = True
        else:
            days_since = (current_date - self.last_rebalance_date).days
            if days_since >= self.rebalance_freq:
                should_rebalance = True
        
        if should_rebalance:
            # Calculate returns for all tickers
            momentum_scores: List[Tuple[str, float]] = []
            
            for ticker in data.keys():
                hist = self._get_historical_data(
                    data, ticker, current_date, self.lookback_period + 5
                )
                
                if len(hist) < 2:
                    continue
                
                # Calculate return
                start_price = hist['close'].iloc[0]
                end_price = hist['close'].iloc[-1]
                ret = (end_price - start_price) / start_price
                
                momentum_scores.append((ticker, ret))
            
            # Sort by return
            momentum_scores.sort(key=lambda x: x[1], reverse=True)
            
            # Identify top and bottom
            top_tickers = [t[0] for t in momentum_scores[:self.top_n]]
            bottom_tickers = [t[0] for t in momentum_scores[-self.bottom_n:]] if self.bottom_n > 0 else []
            
            new_holdings = top_tickers + bottom_tickers
            
            # Generate signals: SELL old, BUY new
            for ticker in self.current_holdings:
                if ticker not in new_holdings:
                    signals[ticker] = self._create_signal(
                        ticker, current_date, 'SELL', 0.0,
                        metadata={'reason': 'momentum_rebalance'}
                    )
            
            for ticker in new_holdings:
                if ticker not in self.current_holdings:
                    weight = 1.0 / len(new_holdings) if new_holdings else 0.0
                    signals[ticker] = self._create_signal(
                        ticker, current_date, 'BUY', weight,
                        metadata={'reason': 'momentum_rebalance'}
                    )
            
            # Keep current holdings
            for ticker in self.current_holdings:
                if ticker in new_holdings and ticker not in signals:
                    weight = 1.0 / len(new_holdings) if new_holdings else 0.0
                    signals[ticker] = self._create_signal(
                        ticker, current_date, 'HOLD', weight
                    )
            
            self.current_holdings = new_holdings
            self.last_rebalance_date = current_date
        
        else:
            # No rebalance: HOLD current positions
            weight = 1.0 / len(self.current_holdings) if self.current_holdings else 0.0
            for ticker in self.current_holdings:
                signals[ticker] = self._create_signal(
                    ticker, current_date, 'HOLD', weight
                )
        
        # Default HOLD for all other tickers
        for ticker in data.keys():
            if ticker not in signals:
                signals[ticker] = self._create_signal(
                    ticker, current_date, 'HOLD', 0.0
                )
        
        return signals
