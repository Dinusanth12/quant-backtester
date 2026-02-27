"""
Momentum with Volatility Filter strategy.

Logic:
- BUY when: Momentum (ROC) is strong AND volatility is low
- SELL when: Momentum weakens OR volatility spikes
- Volatility filter prevents buying in high-risk regimes

Professional use case: Widely used in CTAs (Commodity Trading Advisors) and hedge funds.
Combines trend-following with risk control.
"""

from typing import Dict, Optional, Any
import pandas as pd
import numpy as np

from qb.strategies.base import BaseStrategy
from qb.core.models import Signal


class MomentumVolatilityStrategy(BaseStrategy):
    """Momentum with Volatility Filter.
    
    Parameters (in params dict):
        momentum_period: Period for momentum calculation (default: 20)
        volatility_period: Period for volatility calculation (default: 30)
        momentum_threshold: Min momentum to buy (default: 0.02 = 2%)
        volatility_percentile: Buy only if vol < Nth percentile (default: 60)
        exit_momentum_threshold: Exit when momentum falls below this (default: 0.0)
    """
    
    def __init__(self, params: Optional[Dict[str, Any]] = None) -> None:
        """Initialize momentum-volatility strategy."""
        super().__init__(params)
        self.momentum_period = self.params.get('momentum_period', 20)
        self.volatility_period = self.params.get('volatility_period', 30)
        self.momentum_threshold = self.params.get('momentum_threshold', 0.02)
        self.volatility_percentile = self.params.get('volatility_percentile', 60)
        self.exit_momentum_threshold = self.params.get('exit_momentum_threshold', 0.0)
        self.positions: Dict[str, bool] = {}  # Track if holding
    
    def compute_signals(
        self,
        data: Dict[str, pd.DataFrame],
        current_date: pd.Timestamp,
        current_prices: Dict[str, float],
    ) -> Dict[str, Signal]:
        """Generate momentum-volatility signals.
        
        Args:
            data: Full OHLCV data for all tickers.
            current_date: Current bar date.
            current_prices: Current close prices.
            
        Returns:
            Dict mapping ticker -> Signal.
        """
        signals = {}
        
        # First pass: calculate volatility percentile across universe
        all_volatilities = []
        ticker_volatilities = {}
        
        for ticker in data.keys():
            hist = self._get_historical_data(
                data, ticker, current_date, self.volatility_period + 10
            )
            
            if len(hist) < self.volatility_period:
                ticker_volatilities[ticker] = np.inf
                continue
            
            # Calculate returns volatility
            returns = hist['close'].pct_change().dropna()
            vol = returns.std()
            ticker_volatilities[ticker] = vol
            all_volatilities.append(vol)
        
        # Get volatility threshold (percentile across universe)
        if all_volatilities:
            vol_threshold = np.percentile(all_volatilities, self.volatility_percentile)
        else:
            vol_threshold = np.inf
        
        # Generate signals for each ticker
        for ticker, price in current_prices.items():
            hist = self._get_historical_data(
                data, ticker, current_date, self.momentum_period + 10
            )
            
            if len(hist) < self.momentum_period:
                signals[ticker] = self._create_signal(
                    ticker, current_date, 'HOLD', 0.0
                )
                continue
            
            # Calculate momentum (Rate of Change)
            start_price = hist['close'].iloc[0]
            end_price = hist['close'].iloc[-1]
            momentum = (end_price - start_price) / start_price
            
            # Get volatility
            vol = ticker_volatilities.get(ticker, np.inf)
            
            # Check if holding
            is_holding = self.positions.get(ticker, False)
            
            # Entry: Strong momentum + Low volatility
            if not is_holding:
                if momentum >= self.momentum_threshold and vol <= vol_threshold:
                    action = 'BUY'
                    weight = 1.0
                    self.positions[ticker] = True
                else:
                    action = 'HOLD'
                    weight = 0.0
            
            # Exit: Weak momentum OR High volatility spike
            else:
                if momentum < self.exit_momentum_threshold or vol > vol_threshold:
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
                    'volatility': float(vol),
                    'vol_threshold': float(vol_threshold),
                    'momentum_threshold': self.momentum_threshold,
                }
            )
        
        return signals
