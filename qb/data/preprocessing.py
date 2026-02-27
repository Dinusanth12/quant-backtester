"""
Data preprocessing: validation, normalization, gap filling.
"""

from typing import Optional, Dict, Tuple
import pandas as pd
import numpy as np

from qb.core.models import Bar
from qb.utils.logging import get_logger
from qb.utils.time import TradingCalendar, fill_missing_data

logger = get_logger(__name__)


class DataValidator:
    """Validate OHLCV data for integrity."""
    
    @staticmethod
    def validate_bar(row: pd.Series, ticker: str) -> bool:
        """Validate a single bar.
        
        Args:
            row: Series with OHLCV data.
            ticker: Ticker for error messages.
            
        Returns:
            True if valid, False otherwise.
        """
        try:
            open_price = float(row['open'])
            high = float(row['high'])
            low = float(row['low'])
            close = float(row['close'])
            volume = int(row['volume'])
            
            # Check OHLC relationships
            if not (low <= min(open_price, close) and max(open_price, close) <= high):
                logger.warning(
                    f"{ticker}: OHLC violation at {row.name}: "
                    f"O={open_price}, H={high}, L={low}, C={close}"
                )
                return False
            
            if volume < 0:
                logger.warning(f"{ticker}: Negative volume at {row.name}: {volume}")
                return False
            
            return True
            
        except (ValueError, KeyError) as e:
            logger.warning(f"{ticker}: Error validating bar at {row.name}: {e}")
            return False
    
    @staticmethod
    def validate_dataframe(
        df: pd.DataFrame,
        ticker: str,
        drop_invalid: bool = False,
    ) -> pd.DataFrame:
        """Validate entire OHLCV DataFrame.
        
        Args:
            df: DataFrame with OHLCV data.
            ticker: Ticker for logging.
            drop_invalid: Whether to drop invalid rows.
            
        Returns:
            Validated DataFrame (may be subset if drop_invalid=True).
        """
        if df.empty:
            logger.warning(f"{ticker}: Empty DataFrame")
            return df
        
        # Check for required columns
        required = ['open', 'high', 'low', 'close', 'volume']
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"{ticker}: Missing columns: {missing}")
        
        # Validate each bar
        valid_mask = df.apply(
            lambda row: DataValidator.validate_bar(row, ticker),
            axis=1,
        )
        
        if drop_invalid:
            n_dropped = (~valid_mask).sum()
            if n_dropped > 0:
                logger.info(f"{ticker}: Dropped {n_dropped} invalid bars")
            df = df[valid_mask]
        
        return df


class DataPreprocessor:
    """Preprocess market data: fill gaps, normalize, etc."""
    
    def __init__(
        self,
        calendar: Optional[TradingCalendar] = None,
        fill_method: str = "forward_fill",
    ) -> None:
        """Initialize preprocessor.
        
        Args:
            calendar: Trading calendar (default: US).
            fill_method: Method to fill missing data.
        """
        self.calendar = calendar or TradingCalendar()
        self.fill_method = fill_method
    
    def preprocess(
        self,
        data: Dict[str, pd.DataFrame],
        validate: bool = True,
        drop_invalid: bool = False,
        align_dates: bool = True,
    ) -> Dict[str, pd.DataFrame]:
        """Preprocess a universe of data.
        
        Args:
            data: Dict mapping ticker -> DataFrame.
            validate: Whether to validate data.
            drop_invalid: Whether to drop invalid rows.
            align_dates: Whether to align all tickers to common date range.
            
        Returns:
            Preprocessed data dict.
        """
        processed = {}
        
        # Validate and fill gaps for each ticker
        for ticker, df in data.items():
            logger.info(f"Preprocessing {ticker}: {len(df)} rows")
            
            if validate:
                df = DataValidator.validate_dataframe(df, ticker, drop_invalid)
            
            # Normalize column names
            df.columns = [c.lower() for c in df.columns]
            
            # Ensure datetime index
            if not isinstance(df.index, pd.DatetimeIndex):
                df.index = pd.to_datetime(df.index)
            
            # Remove duplicates (keep last)
            df = df[~df.index.duplicated(keep='last')]
            
            # Sort by date
            df = df.sort_index()
            
            # Fill missing trading days
            df = fill_missing_data(df, method=self.fill_method, calendar=self.calendar)
            
            processed[ticker] = df
        
        # Align date ranges
        if align_dates and processed:
            start_date = min(df.index.min() for df in processed.values())
            end_date = max(df.index.max() for df in processed.values())
            
            aligned = {}
            for ticker, df in processed.items():
                df = df[(df.index >= start_date) & (df.index <= end_date)]
                aligned[ticker] = df
            
            processed = aligned
            logger.info(f"Aligned data to {start_date.date()} - {end_date.date()}")
        
        return processed
    
    @staticmethod
    def to_bar_array(
        data: Dict[str, pd.DataFrame],
    ) -> Dict[str, np.ndarray]:
        """Convert DataFrames to arrays of Bar objects.
        
        Args:
            data: Dict of DataFrames.
            
        Returns:
            Dict mapping ticker -> array of Bar objects.
        """
        result = {}
        
        for ticker, df in data.items():
            bars = []
            for idx, row in df.iterrows():
                bar = Bar(
                    timestamp=idx,
                    open=float(row['open']),
                    high=float(row['high']),
                    low=float(row['low']),
                    close=float(row['close']),
                    volume=int(row['volume']),
                    adj_close=float(row.get('adj_close', row['close'])),
                )
                bars.append(bar)
            
            result[ticker] = np.array(bars, dtype=object)
        
        return result
