"""
Vectorized backtesting engine: fast simulation for daily/hourly bars.

Core algorithm:
1. Load data for all tickers
2. For each bar in time:
   a. Generate signals (vectorized)
   b. Process orders and fills
   c. Update portfolio state
   d. Record metrics
"""

from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
import pandas as pd
import numpy as np

from qb.core.models import Bar, Signal
from qb.core.portfolio import Portfolio
from qb.core.execution import OrderExecutor, SlippageModel, CommissionModel
from qb.config import BacktesterConfig
from qb.strategies.base import BaseStrategy
from qb.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class BacktestResult:
    """Result of a single backtest run."""
    
    run_id: str
    config: BacktesterConfig
    portfolio: Portfolio
    equity_curve: pd.DataFrame  # timestamp -> total_value
    positions_timeline: pd.DataFrame  # timestamp x ticker -> position
    metrics: Dict
    trades: pd.DataFrame


class VectorizedEngine:
    """Fast vectorized backtesting engine."""
    
    def __init__(
        self,
        config: BacktesterConfig,
        strategy: BaseStrategy,
        executor: Optional[OrderExecutor] = None,
    ) -> None:
        """Initialize backtesting engine.
        
        Args:
            config: Backtester configuration.
            strategy: Strategy instance (implements BaseStrategy).
            executor: OrderExecutor (uses config defaults if None).
        """
        self.config = config
        self.strategy = strategy
        
        # Create executor from config
        if executor is None:
            slippage = SlippageModel(
                model_type="fixed_bps",
                fixed_bps=config.execution.slippage_bps,
            )
            commission = CommissionModel(
                model_type="per_share",
                per_share_cost=config.execution.commission_per_share,
                fixed_cost=config.execution.min_commission,
            )
            executor = OrderExecutor(slippage, commission)
        
        self.executor = executor
        self.portfolio = Portfolio(
            config.portfolio.initial_capital,
            config.portfolio.max_leverage,
        )
        
        # Results tracking
        self.equity_timeline: List[Tuple[pd.Timestamp, float]] = []
        self.positions_timeline: List[Dict] = []
        self.nav_timeline: List[float] = []
        self.last_prices: Dict[str, float] = {}
    
    def run(
        self,
        data: Dict[str, pd.DataFrame],
        run_id: str,
    ) -> BacktestResult:
        """Run backtest.
        
        Args:
            data: Dict mapping ticker -> OHLCV DataFrame (index=dates).
            run_id: Run identifier.
            
        Returns:
            BacktestResult with all outputs.
        """
        logger.info(f"Starting backtest {run_id}")
        
        # Get common date range
        dates = sorted(set.union(*[set(df.index) for df in data.values()]))
        tickers = list(data.keys())
        
        logger.info(f"Backtesting {len(tickers)} tickers, {len(dates)} trading days")
        
        # Main loop
        for idx, current_date in enumerate(dates):
            # Get current bars for all tickers
            current_data = {}
            for ticker in tickers:
                if current_date in data[ticker].index:
                    current_data[ticker] = data[ticker].loc[current_date]
                else:
                    continue
            
            if not current_data:
                continue
            
            # Get current prices (close)
            current_prices = {
                ticker: float(row['close']) for ticker, row in current_data.items()
            }
            
            # Process pending orders from yesterday
            self._process_pending_orders(current_date, current_data)
            
            # Generate signals
            signals = self.strategy.compute_signals(
                data,
                current_date,
                current_prices,
            )
            
            # Process signals -> orders
            self._process_signals(signals, current_date, current_data)
            
            # Record state
            self._record_state(current_date, current_prices)
            
            # Logging
            if (idx + 1) % 250 == 0:
                logger.info(
                    f"Processed {idx + 1} bars, NAV=${self.portfolio.total_value:.2f}, "
                    f"Positions: {self.portfolio.n_positions}"
                )
        
        logger.info("Backtest complete")
        
        # Compile results
        return self._compile_results(run_id)
    
    def _process_pending_orders(
        self,
        current_date: pd.Timestamp,
        current_data: Dict[str, pd.Series],
    ) -> None:
        """Process and fill pending orders.
        
        Args:
            current_date: Current bar date.
            current_data: Current bar data {ticker -> Series}.
        """
        filled_orders = []
        
        for order in self.portfolio.pending_orders:
            if order.ticker not in current_data:
                continue
            
            bar = current_data[order.ticker]
            close_price = float(bar['close'])
            volume = int(bar['volume'])
            
            # Check limit order
            if order.order_type == 'LIMIT':
                if order.side == 'BUY' and close_price > order.limit_price:
                    continue  # Not filled
                if order.side == 'SELL' and close_price < order.limit_price:
                    continue  # Not filled
            
            # Fill market orders at close
            result = self.executor.execute(
                order,
                close_price,
                daily_volume=volume,
            )

            # Orders are sized on the signal bar. The fill bar's price plus slippage and
            # commission can push the cost past available cash, and fill_order then rejected
            # the whole order, so full-weight strategies never traded. Buy what the cash covers.
            if order.side == 'BUY':
                cost = (result.order.fill_price * result.order.quantity
                        + result.commission + result.slippage_cost)
                if cost > self.portfolio.cash > 0:
                    order.quantity *= (self.portfolio.cash / cost) * 0.999
                    result = self.executor.execute(order, close_price, daily_volume=volume)
            
            # Update portfolio
            self.portfolio.fill_order(
                result.order,
                result.order.fill_price,
                result.commission,
                result.slippage_cost,
            )
            
            filled_orders.append(order)
        
        # Remove filled orders
        self.portfolio.pending_orders = [
            o for o in self.portfolio.pending_orders if o not in filled_orders
        ]
    
    def _process_signals(
        self,
        signals: Dict[str, Signal],
        current_date: pd.Timestamp,
        current_data: Dict[str, pd.Series],
    ) -> None:
        """Convert signals to orders.
        
        Args:
            signals: Dict mapping ticker -> Signal.
            current_date: Current date.
            current_data: Current bar data {ticker -> Series}.
        """
        for ticker, signal in signals.items():
            if signal.action == 'HOLD':
                continue
            
            pos = self.portfolio.get_position(ticker)
            current_shares = pos.shares if pos else 0.0
            
            # Get current price from data
            if ticker not in current_data:
                continue
            
            bar = current_data[ticker]
            current_price = float(bar['close'])
            
            # Simple logic: BUY if action='BUY', SELL all if action='SELL'
            if signal.action == 'BUY':
                # Calculate order size (simplified: equal weight)
                target_value = self.portfolio.initial_capital * signal.weight
                # Use current price for sizing
                qty = target_value / current_price
                
                # Skip if quantity is too small (avoid zero-share orders)
                if qty < 0.01:
                    continue
                
                from qb.core.models import Order
                order = Order(
                    ticker=ticker,
                    timestamp=current_date,
                    side='BUY',
                    quantity=qty,
                    order_type='MARKET',
                )
                self.portfolio.add_order(order)
            
            elif signal.action == 'SELL' and current_shares > 0:
                from qb.core.models import Order
                order = Order(
                    ticker=ticker,
                    timestamp=current_date,
                    side='SELL',
                    quantity=current_shares,
                    order_type='MARKET',
                )
                self.portfolio.add_order(order)
    
    def _record_state(
        self,
        current_date: pd.Timestamp,
        current_prices: Dict[str, float],
    ) -> None:
        """Record portfolio state for this bar.
        
        Args:
            current_date: Current date.
            current_prices: Current prices {ticker -> price}.
        """
        self.last_prices.update(current_prices)
        snapshot = self.portfolio.get_snapshot(current_date, current_prices)
        self.equity_timeline.append((current_date, snapshot.total_value))
        self.nav_timeline.append(snapshot.total_value)
        
        # Record positions
        pos_dict = {'date': current_date}
        for ticker, pos in snapshot.positions.items():
            pos_dict[ticker] = pos.shares
        self.positions_timeline.append(pos_dict)
    
    def _compile_results(self, run_id: str) -> BacktestResult:
        """Compile backtest results.
        
        Args:
            run_id: Run identifier.
            
        Returns:
            BacktestResult.
        """
        from qb.metrics.performance import PerformanceMetrics, TradeStats
        
        # Equity curve
        if self.equity_timeline:
            dates, values = zip(*self.equity_timeline)
            values_array = np.array(values)
            nav_array = np.concatenate(([self.config.portfolio.initial_capital], values_array[:-1]))
            returns = (values_array - nav_array) / nav_array
            
            equity_df = pd.DataFrame({
                'date': dates,
                'nav': values,
                'returns': returns,
            })
            equity_df = equity_df.set_index('date')
        else:
            equity_df = pd.DataFrame()
        
        # Positions
        if self.positions_timeline:
            positions_df = pd.DataFrame(self.positions_timeline)
            positions_df = positions_df.set_index('date')
        else:
            positions_df = pd.DataFrame()
        
        # Trades
        trades_df = self.portfolio.to_dataframe()
        
        # Calculate metrics (basic). NAV comes from the marked-to-market equity curve;
        # portfolio.total_value values open positions at cost and misses unrealized PnL.
        initial = self.config.portfolio.initial_capital
        final_nav = self.nav_timeline[-1] if self.nav_timeline else self.portfolio.total_value
        metrics = {
            'total_trades': len(self.portfolio.trades),
            'realized_pnl': self.portfolio.get_realized_pnl(),
            'final_nav': final_nav,
            'total_return': (final_nav - initial) / initial,
        }
        
        # Add performance metrics from equity curve
        if not equity_df.empty:
            perf = PerformanceMetrics(equity_df)
            perf_metrics = perf.calculate_all()
            metrics.update(perf_metrics)
        
        # Add trade statistics
        if not trades_df.empty:
            trade_stats = TradeStats(trades_df)
            trade_metrics = trade_stats.calculate_all()
            metrics.update(trade_metrics)
        else:
            # Add default trade metrics if no trades
            metrics.update({
                'winning_trades': 0,
                'losing_trades': 0,
                'avg_winner': 0.0,
                'avg_loser': 0.0,
                'avg_holding_days': 0.0,
            })
        
        # Unrealized PnL: open positions marked at the last close seen for each ticker.
        unrealized_pnl = 0.0
        for ticker, pos in self.portfolio.positions.items():
            if pos.shares > 0:
                last = self.last_prices.get(ticker, pos.average_cost)
                unrealized_pnl += pos.shares * (last - pos.average_cost)
        metrics['unrealized_pnl'] = unrealized_pnl
        
        return BacktestResult(
            run_id=run_id,
            config=self.config,
            portfolio=self.portfolio,
            equity_curve=equity_df,
            positions_timeline=positions_df,
            metrics=metrics,
            trades=trades_df,
        )
