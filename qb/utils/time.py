"""
Time utilities: calendars, trading day handling, timezone normalization.
"""

from typing import Optional, Set, List
from datetime import datetime, timedelta
import pandas as pd
import numpy as np


class TradingCalendar:
    """Simple trading calendar for US equities."""
    
    # US market holidays (simplified list for 2020-2030)
    US_HOLIDAYS = {
        # 2024
        "2024-01-01", "2024-01-15", "2024-02-19", "2024-03-29",
        "2024-05-27", "2024-06-19", "2024-07-04", "2024-09-02",
        "2024-11-28", "2024-12-25",
        # 2025
        "2025-01-01", "2025-01-20", "2025-02-17", "2025-04-18",
        "2025-05-26", "2025-06-19", "2025-07-04", "2025-09-01",
        "2025-11-27", "2025-12-25",
        # 2026
        "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-10",
        "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07",
        "2026-11-26", "2026-12-25",
    }
    
    def is_trading_day(self, date: pd.Timestamp) -> bool:
        """Check if date is a trading day (weekday, not holiday).
        
        Args:
            date: Date to check.
            
        Returns:
            True if date is a trading day.
        """
        # Weekday: Monday=0, Sunday=6
        if date.weekday() >= 5:  # Saturday or Sunday
            return False
        
        # Holiday
        date_str = date.strftime("%Y-%m-%d")
        if date_str in self.US_HOLIDAYS:
            return False
        
        return True
    
    def trading_days_between(
        self,
        start: pd.Timestamp,
        end: pd.Timestamp,
    ) -> List[pd.Timestamp]:
        """Get list of trading days between two dates (inclusive).
        
        Args:
            start: Start date.
            end: End date.
            
        Returns:
            List of trading days.
        """
        dates = pd.date_range(start, end, freq='D')
        return [d for d in dates if self.is_trading_day(d)]


def normalize_timezone(
    timestamp: pd.Timestamp,
    from_tz: str = "US/Eastern",
    to_tz: str = "UTC",
) -> pd.Timestamp:
    """Normalize timestamp to UTC.
    
    Args:
        timestamp: Timestamp to normalize.
        from_tz: Timezone of input timestamp (default: US/Eastern).
        to_tz: Target timezone (default: UTC).
        
    Returns:
        Normalized timestamp.
    """
    if timestamp.tz is None:
        timestamp = timestamp.tz_localize(from_tz)
    return timestamp.tz_convert(to_tz)


def get_trading_day_offset(
    date: pd.Timestamp,
    offset: int,
    calendar: Optional[TradingCalendar] = None,
) -> pd.Timestamp:
    """Get trading day offset (e.g., 5 trading days from a date).
    
    Args:
        date: Start date.
        offset: Number of trading days to offset (can be negative).
        calendar: Trading calendar (default: US).
        
    Returns:
        Offset date.
    """
    if calendar is None:
        calendar = TradingCalendar()
    
    direction = 1 if offset >= 0 else -1
    count = abs(offset)
    current = date
    
    while count > 0:
        current += timedelta(days=direction)
        if calendar.is_trading_day(current):
            count -= 1
    
    return current


def fill_missing_data(
    data: pd.DataFrame,
    method: str = "forward_fill",
    calendar: Optional[TradingCalendar] = None,
) -> pd.DataFrame:
    """Fill missing trading days in OHLCV data.
    
    Args:
        data: DataFrame with index as pd.Timestamp.
        method: 'forward_fill', 'drop', or 'interpolate'.
        calendar: Trading calendar (default: US).
        
    Returns:
        DataFrame with filled/dropped missing data.
    """
    if calendar is None:
        calendar = TradingCalendar()
    
    if len(data) == 0:
        return data
    
    start = data.index.min()
    end = data.index.max()
    
    # Create trading day index
    trading_days = calendar.trading_days_between(start, end)
    trading_index = pd.DatetimeIndex(trading_days)
    
    data = data.reindex(trading_index)
    
    if method == "forward_fill":
        data = data.fillna(method="pad")
    elif method == "drop":
        data = data.dropna()
    elif method == "interpolate":
        # For OHLCV, forward fill is typically more appropriate
        data = data.fillna(method="pad")
    
    return data
