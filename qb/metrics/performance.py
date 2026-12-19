"""
Performance metrics calculation: Sharpe, Sortino, max drawdown, etc.
"""

from typing import Dict, Optional, List, Tuple
import pandas as pd
import numpy as np
from scipy import stats

from qb.utils.logging import get_logger

logger = get_logger(__name__)


class PerformanceMetrics:
    """Calculate performance metrics for backtest results."""
    
    def __init__(
        self,
        equity_curve: pd.DataFrame,
        benchmark: Optional[pd.DataFrame] = None,
        risk_free_rate: float = 0.04,
        periods_per_year: int = 252,
    ) -> None:
        """Initialize metrics calculator.
        
        Args:
            equity_curve: DataFrame with 'nav' column (portfolio values over time).
            benchmark: Optional benchmark equity curve for comparison.
            risk_free_rate: Annual risk-free rate for Sharpe/Sortino.
            periods_per_year: Trading periods per year (default: 252 for daily).
        """
        self.equity_curve = equity_curve.copy()
        self.benchmark = benchmark
        self.risk_free_rate = risk_free_rate
        self.periods_per_year = periods_per_year
        
        # Compute returns if not already present
        if 'nav' in self.equity_curve.columns:
            self.equity_curve['returns'] = self.equity_curve['nav'].pct_change()
    
    def calculate_all(self) -> Dict[str, float]:
        """Calculate all metrics.
        
        Returns:
            Dict with metric names and values.
        """
        return {
            'total_return': self.total_return(),
            'cagr': self.cagr(),
            'annual_volatility': self.annual_volatility(),
            'sharpe_ratio': self.sharpe_ratio(),
            'sortino_ratio': self.sortino_ratio(),
            'max_drawdown': self.max_drawdown(),
            'max_drawdown_duration': self.max_drawdown_duration(),
            'calmar_ratio': self.calmar_ratio(),
            'win_rate': self.win_rate(),
            'profit_factor': self.profit_factor(),
            'recovery_factor': self.recovery_factor(),
        }
    
    def total_return(self) -> float:
        """Total return from first to last bar.
        
        Returns:
            Return as decimal (e.g., 0.25 = 25%).
        """
        if len(self.equity_curve) == 0:
            return 0.0
        
        start_nav = self.equity_curve['nav'].iloc[0]
        end_nav = self.equity_curve['nav'].iloc[-1]
        
        return (end_nav - start_nav) / start_nav
    
    def cagr(self) -> float:
        """Compound Annual Growth Rate.
        
        Returns:
            CAGR as decimal.
        """
        if len(self.equity_curve) == 0:
            return 0.0
        
        start_nav = self.equity_curve['nav'].iloc[0]
        end_nav = self.equity_curve['nav'].iloc[-1]
        # N bars span N - 1 return periods.
        n_years = (len(self.equity_curve) - 1) / self.periods_per_year
        
        if n_years <= 0 or start_nav <= 0:
            return 0.0
        
        return (end_nav / start_nav) ** (1 / n_years) - 1
    
    def annual_volatility(self) -> float:
        """Annualized daily volatility.
        
        Returns:
            Annualized volatility as decimal.
        """
        if len(self.equity_curve) < 2:
            return 0.0
        
        daily_returns = self.equity_curve['returns'].dropna()
        
        if len(daily_returns) == 0:
            return 0.0
        
        return daily_returns.std() * np.sqrt(self.periods_per_year)
    
    def sharpe_ratio(self) -> float:
        """Sharpe ratio (excess return / volatility).
        
        Returns:
            Sharpe ratio (annualized).
        """
        excess_return = self.cagr() - self.risk_free_rate
        volatility = self.annual_volatility()
        
        if volatility == 0:
            return 0.0
        
        return excess_return / volatility
    
    def sortino_ratio(self) -> float:
        """Sortino ratio (excess return / downside volatility).
        
        Returns:
            Sortino ratio (annualized).
        """
        if len(self.equity_curve) < 2:
            return 0.0
        
        daily_returns = self.equity_curve['returns'].dropna()
        if len(daily_returns) == 0:
            return 0.0

        # Downside deviation: root mean square of the shortfall below zero, taken over every
        # period (gains count as zero). The std of only the losing days overstates risk on
        # few losses, and a fixed 10.0 for "no losses" was a made-up number.
        shortfall = np.minimum(daily_returns.to_numpy(), 0.0)
        downside_vol = np.sqrt(np.mean(shortfall ** 2)) * np.sqrt(self.periods_per_year)
        excess_return = self.cagr() - self.risk_free_rate

        if downside_vol == 0:
            return float('inf') if excess_return > 0 else 0.0
        return excess_return / downside_vol
    
    def max_drawdown(self) -> float:
        """Maximum drawdown from peak.
        
        Returns:
            Max drawdown as decimal (negative, e.g., -0.30 = 30% drawdown).
        """
        if len(self.equity_curve) == 0:
            return 0.0
        
        cummax = self.equity_curve['nav'].cummax()
        drawdown = (self.equity_curve['nav'] - cummax) / cummax
        
        return drawdown.min()
    
    def max_drawdown_duration(self) -> int:
        """Maximum duration of a drawdown (in bars).
        
        Returns:
            Number of bars.
        """
        if len(self.equity_curve) == 0:
            return 0
        
        cummax = self.equity_curve['nav'].cummax()
        underwater = (self.equity_curve['nav'] - cummax) / cummax
        
        # Find longest sequence of negative underwater values
        max_duration = 0
        current_duration = 0
        
        for val in underwater:
            if val < 0:
                current_duration += 1
                max_duration = max(max_duration, current_duration)
            else:
                current_duration = 0
        
        return max_duration
    
    def calmar_ratio(self) -> float:
        """Calmar ratio = CAGR / |Max Drawdown|.
        
        Returns:
            Calmar ratio.
        """
        max_dd = abs(self.max_drawdown())
        
        if max_dd == 0:
            return 0.0
        
        return self.cagr() / max_dd
    
    def win_rate(self) -> float:
        """Fraction of positive daily returns.
        
        Returns:
            Win rate [0, 1].
        """
        if len(self.equity_curve) < 2:
            return 0.0
        
        daily_returns = self.equity_curve['returns'].dropna()
        
        if len(daily_returns) == 0:
            return 0.0
        
        return (daily_returns > 0).sum() / len(daily_returns)
    
    def profit_factor(self) -> float:
        """Profit factor = |Gains| / |Losses|.
        
        Returns:
            Profit factor.
        """
        if len(self.equity_curve) < 2:
            return 0.0
        
        daily_returns = self.equity_curve['returns'].dropna()
        
        gains = daily_returns[daily_returns > 0].sum()
        losses = abs(daily_returns[daily_returns < 0].sum())
        
        if losses == 0:
            return float('inf') if gains > 0 else 0.0
        
        return gains / losses
    
    def recovery_factor(self) -> float:
        """Recovery factor = Total Return / |Max Drawdown|.
        
        Returns:
            Recovery factor.
        """
        max_dd = abs(self.max_drawdown())
        total_ret = self.total_return()
        
        if max_dd == 0:
            return 0.0
        
        return total_ret / max_dd


class TradeStats:
    """Calculate statistics from trade ledger."""
    
    def __init__(self, trades_df: pd.DataFrame) -> None:
        """Initialize trade stats.
        
        Args:
            trades_df: DataFrame with trade records (from Portfolio.to_dataframe()).
        """
        self.trades_df = trades_df.copy() if not trades_df.empty else pd.DataFrame()
    
    def calculate_all(self) -> Dict[str, float]:
        """Calculate all trade statistics.
        
        Returns:
            Dict with trade stat names and values.
        """
        if self.trades_df.empty:
            return {
                'total_trades': 0,
                'winning_trades': 0,
                'losing_trades': 0,
                'win_rate': 0.0,
                'avg_winner': 0.0,
                'avg_loser': 0.0,
                'profit_factor': 0.0,
                'avg_holding_days': 0.0,
            }
        
        return {
            'total_trades': len(self.trades_df),
            'winning_trades': len(self.trades_df[self.trades_df['pnl'] > 0]),
            'losing_trades': len(self.trades_df[self.trades_df['pnl'] < 0]),
            'win_rate': self.win_rate(),
            'avg_winner': self.avg_winner(),
            'avg_loser': self.avg_loser(),
            'profit_factor': self.profit_factor(),
            'avg_holding_days': self.avg_holding_days(),
        }
    
    def win_rate(self) -> float:
        """Fraction of winning trades.
        
        Returns:
            Win rate [0, 1].
        """
        if len(self.trades_df) == 0:
            return 0.0
        
        winners = len(self.trades_df[self.trades_df['pnl'] > 0])
        return winners / len(self.trades_df)
    
    def avg_winner(self) -> float:
        """Average PnL of winning trades.
        
        Returns:
            Average PnL (dollars).
        """
        winners = self.trades_df[self.trades_df['pnl'] > 0]
        return winners['pnl'].mean() if len(winners) > 0 else 0.0
    
    def avg_loser(self) -> float:
        """Average PnL of losing trades (as negative).
        
        Returns:
            Average PnL (dollars, negative).
        """
        losers = self.trades_df[self.trades_df['pnl'] < 0]
        return losers['pnl'].mean() if len(losers) > 0 else 0.0
    
    def profit_factor(self) -> float:
        """Profit factor = Sum(Wins) / |Sum(Losses)|.
        
        Returns:
            Profit factor.
        """
        total_wins = self.trades_df[self.trades_df['pnl'] > 0]['pnl'].sum()
        total_losses = abs(self.trades_df[self.trades_df['pnl'] < 0]['pnl'].sum())
        
        if total_losses == 0:
            return float('inf') if total_wins > 0 else 0.0
        
        return total_wins / total_losses
    
    def avg_holding_days(self) -> float:
        """Average holding period.
        
        Returns:
            Average days held.
        """
        if len(self.trades_df) == 0:
            return 0.0
        
        return self.trades_df['holding_days'].mean()
