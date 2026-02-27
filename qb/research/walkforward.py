"""
Walk-forward validation framework for robust testing.

Implements time-series cross-validation:
- Train window: initial period for model training
- Test window: out-of-sample evaluation
- Roll forward: shift both windows by step size
"""

from typing import Dict, List, Tuple, Optional
import pandas as pd
from dataclasses import dataclass

from qb.config import BacktesterConfig
from qb.core.engine_vectorized import VectorizedEngine, BacktestResult
from qb.strategies.base import BaseStrategy
from qb.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class WalkForwardPeriod:
    """A single train/test period."""
    
    train_start: pd.Timestamp
    train_end: pd.Timestamp
    test_start: pd.Timestamp
    test_end: pd.Timestamp
    
    def __str__(self) -> str:
        return (
            f"Train: {self.train_start.date()} - {self.train_end.date()}, "
            f"Test: {self.test_start.date()} - {self.test_end.date()}"
        )


class WalkForwardValidator:
    """Walk-forward validation framework."""
    
    def __init__(
        self,
        train_period_days: int = 252,
        test_period_days: int = 63,
        step_days: int = 21,
    ) -> None:
        """Initialize walk-forward validator.
        
        Args:
            train_period_days: Training window length (default: 1 year).
            test_period_days: Test window length (default: ~1 quarter).
            step_days: Forward step (default: 1 month).
        """
        self.train_period = train_period_days
        self.test_period = test_period_days
        self.step = step_days
    
    def get_periods(
        self,
        start_date: pd.Timestamp,
        end_date: pd.Timestamp,
    ) -> List[WalkForwardPeriod]:
        """Generate walk-forward periods.
        
        Args:
            start_date: Backtest start date.
            end_date: Backtest end date.
            
        Returns:
            List of WalkForwardPeriod instances.
        """
        periods = []
        
        # First training window starts at begin
        train_start = start_date
        
        while True:
            train_end = train_start + pd.Timedelta(days=self.train_period)
            test_start = train_end
            test_end = test_start + pd.Timedelta(days=self.test_period)
            
            # Check if test window extends past end
            if test_end > end_date:
                # Last partial period
                test_end = end_date
            
            if test_start >= end_date:
                break
            
            periods.append(WalkForwardPeriod(
                train_start=train_start,
                train_end=train_end,
                test_start=test_start,
                test_end=test_end,
            ))
            
            # Roll forward
            train_start += pd.Timedelta(days=self.step)
        
        return periods
    
    def run(
        self,
        config: BacktesterConfig,
        strategy: BaseStrategy,
        all_data: Dict[str, pd.DataFrame],
    ) -> Tuple[List[BacktestResult], Dict]:
        """Run walk-forward backtest.
        
        Args:
            config: Backtester config.
            strategy: Strategy instance.
            all_data: Full historical data for all tickers.
            
        Returns:
            Tuple of (list of BacktestResult, summary dict).
        """
        start_date = pd.Timestamp(config.data.start_date)
        end_date = pd.Timestamp(config.data.end_date)
        
        periods = self.get_periods(start_date, end_date)
        logger.info(f"Running {len(periods)} walk-forward periods")
        
        results = []
        
        for i, period in enumerate(periods):
            logger.info(f"Period {i+1}/{len(periods)}: {period}")
            
            # Slice data for this period
            period_data = {}
            for ticker, df in all_data.items():
                period_df = df[(df.index >= period.test_start) & (df.index <= period.test_end)]
                if not period_df.empty:
                    period_data[ticker] = period_df
            
            if not period_data:
                logger.warning(f"No data for period {i+1}")
                continue
            
            # Run backtest on test window
            engine = VectorizedEngine(config, strategy)
            result = engine.run(
                period_data,
                run_id=f"{config.name}_wf_{i+1}",
            )
            results.append(result)
        
        # Summary statistics
        summary = self._summarize_results(results)
        
        return results, summary
    
    @staticmethod
    def _summarize_results(results: List[BacktestResult]) -> Dict:
        """Summarize walk-forward results.
        
        Args:
            results: List of backtest results.
            
        Returns:
            Summary dict with aggregate metrics.
        """
        if not results:
            return {}
        
        metrics = []
        for result in results:
            metrics.append(result.metrics)
        
        metrics_df = pd.DataFrame(metrics)
        
        return {
            'n_periods': len(results),
            'avg_total_return': metrics_df['total_return'].mean(),
            'std_total_return': metrics_df['total_return'].std(),
            'avg_trades': metrics_df['total_trades'].mean(),
            'total_realized_pnl': metrics_df['realized_pnl'].sum(),
        }
