"""
Unified data loader for fetching and preprocessing market data.
"""

from typing import Optional, Dict, List
import pandas as pd
import numpy as np

from qb.config import DataConfig
from qb.data.providers import YFinanceProvider, CSVProvider, DataProvider, MultiProviderLoader
from qb.data.preprocessing import DataPreprocessor
from qb.data.corporate_actions import CorporateActionProcessor
from qb.utils.logging import get_logger
from qb.core.models import Bar

logger = get_logger(__name__)


class DataLoader:
    """Load, validate, and preprocess market data."""
    
    def __init__(self, config: DataConfig) -> None:
        """Initialize data loader.
        
        Args:
            config: DataConfig instance.
        """
        self.config = config
        self._provider = self._create_provider()
        self._loader = MultiProviderLoader(self._provider)
        self._preprocessor = DataPreprocessor()
        self._corporate_actions = CorporateActionProcessor()
    
    def _create_provider(self) -> DataProvider:
        """Create appropriate data provider.
        
        Returns:
            DataProvider instance.
        """
        if self.config.data_source == "yfinance":
            return YFinanceProvider()
        elif self.config.data_source == "csv":
            if not self.config.csv_path:
                raise ValueError("csv_path required for CSV data source")
            return CSVProvider(self.config.csv_path)
        else:
            raise ValueError(f"Unknown data source: {self.config.data_source}")
    
    def load_universe(self) -> Dict[str, pd.DataFrame]:
        """Load market data for configured universe.
        
        Returns:
            Dict mapping ticker -> preprocessed OHLCV DataFrame.
        """
        start = pd.Timestamp(self.config.start_date)
        end = pd.Timestamp(self.config.end_date)
        
        logger.info(
            f"Loading {len(self.config.tickers)} tickers "
            f"from {start.date()} to {end.date()}"
        )
        
        # Fetch raw data
        raw_data = self._loader.fetch_universe(
            self.config.tickers,
            start,
            end,
        )
        
        # Preprocess
        processed = self._preprocessor.preprocess(
            raw_data,
            validate=True,
            drop_invalid=False,
            align_dates=True,
        )
        
        # Optionally adjust for corporate actions
        if self.config.adjust_prices:
            for ticker in processed:
                processed[ticker] = self._corporate_actions.adjust_prices(
                    processed[ticker],
                    ticker,
                    adjustment_method="split_only",
                )
        
        logger.info("Data loading complete")
        return processed
    
    def load_single(
        self,
        ticker: str,
        start_date: Optional[pd.Timestamp] = None,
        end_date: Optional[pd.Timestamp] = None,
    ) -> pd.DataFrame:
        """Load data for a single ticker.
        
        Args:
            ticker: Ticker symbol.
            start_date: Override start date.
            end_date: Override end date.
            
        Returns:
            Preprocessed OHLCV DataFrame.
        """
        if start_date is None:
            start_date = pd.Timestamp(self.config.start_date)
        if end_date is None:
            end_date = pd.Timestamp(self.config.end_date)
        
        logger.info(f"Loading {ticker} from {start_date.date()} to {end_date.date()}")
        
        raw = self._provider.fetch(ticker, start_date, end_date)
        processed = self._preprocessor.preprocess(
            {ticker: raw},
            validate=True,
            drop_invalid=False,
            align_dates=False,
        )
        
        return processed.get(ticker, pd.DataFrame())
    
    def to_bar_array(self, data: Dict[str, pd.DataFrame]) -> Dict[str, np.ndarray]:
        """Convert DataFrames to arrays of Bar objects.
        
        Args:
            data: Dict of DataFrames.
            
        Returns:
            Dict mapping ticker -> array of Bar objects.
        """
        return self._preprocessor.to_bar_array(data)
    
    def register_corporate_action(
        self,
        ticker: str,
        date: pd.Timestamp,
        action_type: str,
        value: float,
    ) -> None:
        """Register a corporate action.
        
        Args:
            ticker: Ticker.
            date: Date of action.
            action_type: 'SPLIT' or 'DIVIDEND'.
            value: Split ratio or dividend per share.
        """
        from qb.core.models import CorporateAction
        action = CorporateAction(ticker, date, action_type, value)
        self._corporate_actions.add_action(action)
