"""
Data providers: yfinance, CSV loaders, etc.
"""

from typing import Optional, Dict, List
from abc import ABC, abstractmethod
import pandas as pd

from qb.utils.logging import get_logger

logger = get_logger(__name__)


class DataProvider(ABC):
    """Abstract base class for data providers."""
    
    @abstractmethod
    def fetch(
        self,
        ticker: str,
        start_date: pd.Timestamp,
        end_date: pd.Timestamp,
    ) -> pd.DataFrame:
        """Fetch OHLCV data for a ticker.
        
        Args:
            ticker: Security ticker.
            start_date: Start date (inclusive).
            end_date: End date (inclusive).
            
        Returns:
            DataFrame with columns [open, high, low, close, volume, adj_close].
            Index is pd.DatetimeIndex with trading dates.
        """
        pass


class YFinanceProvider(DataProvider):
    """Data provider using yfinance."""
    
    def __init__(self, interval: str = "1d") -> None:
        """Initialize yfinance provider.
        
        Args:
            interval: Data interval ('1d', '1h', '1m', etc.).
        """
        import yfinance
        self.yf = yfinance
        self.interval = interval
    
    def fetch(
        self,
        ticker: str,
        start_date: pd.Timestamp,
        end_date: pd.Timestamp,
    ) -> pd.DataFrame:
        """Fetch data from yfinance.
        
        Args:
            ticker: Stock ticker.
            start_date: Start date.
            end_date: End date.
            
        Returns:
            OHLCV DataFrame.
        """
        try:
            data = self.yf.download(
                ticker,
                start=start_date.strftime("%Y-%m-%d"),
                end=end_date.strftime("%Y-%m-%d"),
                interval=self.interval,
                progress=False,
                auto_adjust=False,
            )
            
            # Handle unexpected return types
            if data is None or isinstance(data, tuple) or not isinstance(data, pd.DataFrame):
                logger.warning(f"Unexpected data type for {ticker}: {type(data)}")
                return pd.DataFrame()
            
            if data.empty:
                logger.warning(f"No data found for {ticker}")
                return pd.DataFrame()
            
            # Handle MultiIndex columns (yfinance returns (column, ticker) tuples)
            if isinstance(data.columns, pd.MultiIndex):
                # Get first level (the actual column names)
                data.columns = data.columns.get_level_values(0)
            
            # Ensure columns are strings before lowercasing
            data.columns = [str(col).lower().replace(' ', '_') for col in data.columns]
            
            # Handle single ticker (returns Series instead of DataFrame)
            if isinstance(data.index, pd.MultiIndex):
                data = data.loc[ticker]
            
            # Ensure we have the required columns
            required = ['open', 'high', 'low', 'close', 'volume']
            for col in required:
                if col not in data.columns:
                    logger.warning(f"Available columns for {ticker}: {list(data.columns)}")
                    raise ValueError(f"Missing required column: {col}")
            
            # Keep only OHLCV + adj_close
            keep_cols = required + ['adj_close']
            data = data[[c for c in keep_cols if c in data.columns]]
            
            # Ensure datetime index
            if not isinstance(data.index, pd.DatetimeIndex):
                data.index = pd.to_datetime(data.index)
            
            return data
            
        except Exception as e:
            logger.error(f"Error fetching {ticker} from yfinance: {e}")
            raise


class CSVProvider(DataProvider):
    """Data provider using CSV files."""
    
    def __init__(
        self,
        base_path: str,
        filename_template: str = "{ticker}.csv",
    ) -> None:
        """Initialize CSV provider.
        
        Args:
            base_path: Base directory for CSV files.
            filename_template: Template for filenames (e.g., "{ticker}.csv").
        """
        self.base_path = base_path
        self.filename_template = filename_template
    
    def fetch(
        self,
        ticker: str,
        start_date: pd.Timestamp,
        end_date: pd.Timestamp,
    ) -> pd.DataFrame:
        """Fetch data from CSV.
        
        Args:
            ticker: Ticker (used to find CSV file).
            start_date: Start date.
            end_date: End date.
            
        Returns:
            OHLCV DataFrame.
        """
        filepath = f"{self.base_path}/{self.filename_template.format(ticker=ticker)}"
        
        try:
            data = pd.read_csv(filepath, index_col=0, parse_dates=True)
            
            # Normalize column names to lowercase
            data.columns = [col.lower() for col in data.columns]
            
            # Filter by date range
            data = data[(data.index >= start_date) & (data.index <= end_date)]
            
            if data.empty:
                logger.warning(f"No data found for {ticker} in CSV")
                return pd.DataFrame()
            
            return data
            
        except FileNotFoundError:
            logger.error(f"CSV file not found: {filepath}")
            raise
        except Exception as e:
            logger.error(f"Error reading CSV for {ticker}: {e}")
            raise


class MultiProviderLoader:
    """Load data from multiple providers for a universe of tickers."""
    
    def __init__(self, primary_provider: DataProvider) -> None:
        """Initialize multi-provider loader.
        
        Args:
            primary_provider: Primary data provider.
        """
        self.primary_provider = primary_provider
        self._cache: Dict[str, pd.DataFrame] = {}
    
    def fetch_universe(
        self,
        tickers: List[str],
        start_date: pd.Timestamp,
        end_date: pd.Timestamp,
        use_cache: bool = True,
    ) -> Dict[str, pd.DataFrame]:
        """Fetch data for multiple tickers.
        
        Args:
            tickers: List of tickers.
            start_date: Start date.
            end_date: End date.
            use_cache: Whether to use cached data.
            
        Returns:
            Dict mapping ticker -> OHLCV DataFrame.
        """
        result = {}
        
        for ticker in tickers:
            cache_key = f"{ticker}_{start_date.date()}_{end_date.date()}"
            
            if use_cache and cache_key in self._cache:
                result[ticker] = self._cache[cache_key]
                continue
            
            try:
                data = self.primary_provider.fetch(ticker, start_date, end_date)
                result[ticker] = data
                
                if use_cache:
                    self._cache[cache_key] = data
                    
            except Exception as e:
                logger.error(f"Failed to fetch {ticker}: {e}")
                result[ticker] = pd.DataFrame()
        
        return result
    
    def clear_cache(self) -> None:
        """Clear the data cache."""
        self._cache.clear()
        logger.info("Data cache cleared")
