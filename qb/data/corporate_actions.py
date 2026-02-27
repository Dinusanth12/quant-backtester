"""
Corporate actions (splits, dividends) handling.
"""

from typing import List, Dict, Tuple
from dataclasses import dataclass
import pandas as pd
import numpy as np

from qb.core.models import CorporateAction
from qb.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class AdjustmentFactors:
    """Price adjustment factors for splits and dividends."""
    
    split_multiplier: float = 1.0
    dividend_adjustment: float = 0.0
    
    @property
    def total_factor(self) -> float:
        """Combined adjustment factor."""
        return self.split_multiplier


class CorporateActionProcessor:
    """Process corporate actions (splits, dividends) in price data.
    
    Handles:
    - Stock splits: Adjust all prices backward in time
    - Dividends: Track but typically use adjusted close from provider
    """
    
    def __init__(self) -> None:
        """Initialize processor."""
        self.actions: Dict[str, List[CorporateAction]] = {}
    
    def add_action(self, action: CorporateAction) -> None:
        """Add a corporate action.
        
        Args:
            action: CorporateAction to add.
        """
        if action.ticker not in self.actions:
            self.actions[action.ticker] = []
        self.actions[action.ticker].append(action)
        # Keep sorted by date
        self.actions[action.ticker].sort(key=lambda x: x.date)
    
    def load_from_dataframe(
        self,
        df: pd.DataFrame,
        ticker_col: str = "ticker",
        date_col: str = "date",
        action_col: str = "action_type",
        value_col: str = "value",
    ) -> None:
        """Load corporate actions from DataFrame.
        
        Args:
            df: DataFrame with corporate actions.
            ticker_col: Column name for ticker.
            date_col: Column name for date.
            action_col: Column name for action type.
            value_col: Column name for value.
        """
        for _, row in df.iterrows():
            action = CorporateAction(
                ticker=row[ticker_col],
                date=pd.Timestamp(row[date_col]),
                action_type=row[action_col],
                value=row[value_col],
            )
            self.add_action(action)
    
    def get_adjustment_factor(
        self,
        ticker: str,
        date: pd.Timestamp,
    ) -> AdjustmentFactors:
        """Get cumulative adjustment factor for a date.
        
        Calculates cumulative effect of all corporate actions
        from start of data to given date.
        
        Args:
            ticker: Security ticker.
            date: Reference date.
            
        Returns:
            AdjustmentFactors for that date.
        """
        if ticker not in self.actions:
            return AdjustmentFactors()
        
        split_mult = 1.0
        div_adj = 0.0
        
        for action in self.actions[ticker]:
            if action.date > date:
                break
            
            if action.action_type == 'SPLIT':
                split_mult *= action.value
            elif action.action_type == 'DIVIDEND':
                div_adj += action.value
        
        return AdjustmentFactors(
            split_multiplier=split_mult,
            dividend_adjustment=div_adj,
        )
    
    def adjust_prices(
        self,
        prices: pd.DataFrame,
        ticker: str,
        adjustment_method: str = "split_only",
    ) -> pd.DataFrame:
        """Adjust prices for corporate actions.
        
        Args:
            prices: DataFrame with OHLCV data (index = dates).
            ticker: Ticker symbol.
            adjustment_method: 'split_only' or 'historical_adjustment'.
                - split_only: Adjust for splits, keep dividends in dividend column
                - historical_adjustment: Backward adjust all prices for splits
            
        Returns:
            Adjusted prices DataFrame.
        """
        if ticker not in self.actions or len(self.actions[ticker]) == 0:
            return prices.copy()
        
        prices = prices.copy()
        
        if adjustment_method == "split_only":
            # Apply backward adjustments for splits only
            for i, date in enumerate(prices.index):
                factor = self.get_adjustment_factor(ticker, date)
                if factor.split_multiplier != 1.0:
                    # Adjust OHLC prices backward
                    for col in ['open', 'high', 'low', 'close']:
                        if col in prices.columns:
                            prices.loc[date, col] /= factor.split_multiplier
                    if 'volume' in prices.columns:
                        prices.loc[date, 'volume'] *= factor.split_multiplier
        
        return prices
    
    def print_summary(self, ticker: str) -> None:
        """Print summary of corporate actions for a ticker.
        
        Args:
            ticker: Ticker to summarize.
        """
        if ticker not in self.actions:
            logger.info(f"No corporate actions for {ticker}")
            return
        
        logger.info(f"\nCorporate Actions for {ticker}:")
        for action in self.actions[ticker]:
            logger.info(
                f"  {action.date.date()}: {action.action_type} = {action.value}"
            )
