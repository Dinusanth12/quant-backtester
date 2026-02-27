"""
Portfolio state machine: cash, positions, PnL tracking.
"""

from typing import Dict, Optional, List, Tuple
from datetime import datetime
import pandas as pd
import numpy as np

from qb.core.models import Position, Order, Trade, Signal, PortfolioSnapshot
from qb.utils.logging import get_logger

logger = get_logger(__name__)


class Portfolio:
    """Portfolio state and position management.
    
    Maintains:
    - Cash balance
    - Position book (avg cost, shares, entry date)
    - Trade ledger (entry/exit)
    - Order queue
    """
    
    def __init__(
        self,
        initial_capital: float,
        max_leverage: float = 1.0,
    ) -> None:
        """Initialize portfolio.
        
        Args:
            initial_capital: Starting cash in dollars.
            max_leverage: Maximum allowed leverage.
        """
        self.initial_capital = initial_capital
        self.max_leverage = max_leverage
        self.cash = initial_capital
        self.positions: Dict[str, Position] = {}
        self.trades: List[Trade] = []
        self.pending_orders: List[Order] = []
        self.filled_orders: List[Order] = []  # Track filled orders
        self.trade_history: List[Dict] = []
        
    @property
    def total_value(self) -> float:
        """Total portfolio value (cash + positions)."""
        return self.cash + sum(p.shares * p.average_cost for p in self.positions.values())
    
    @property
    def leverage(self) -> float:
        """Current leverage (positions / capital)."""
        if self.total_value == 0:
            return 0.0
        position_value = sum(p.shares * p.average_cost for p in self.positions.values())
        return abs(position_value) / self.total_value
    
    @property
    def exposure(self) -> float:
        """Market exposure as % of portfolio."""
        if self.total_value == 0:
            return 0.0
        position_value = sum(p.shares * p.average_cost for p in self.positions.values())
        return position_value / self.total_value
    
    @property
    def n_positions(self) -> int:
        """Number of open positions."""
        return len([p for p in self.positions.values() if p.is_open])
    
    def get_position(self, ticker: str) -> Optional[Position]:
        """Get position for a ticker (None if not held).
        
        Args:
            ticker: Ticker symbol.
            
        Returns:
            Position or None.
        """
        return self.positions.get(ticker)
    
    def add_order(self, order: Order) -> None:
        """Add pending order to queue.
        
        Args:
            order: Order to add.
        """
        self.pending_orders.append(order)
        logger.debug(f"Order queued: {order.ticker} {order.side} {order.quantity}@{order.limit_price or 'MKT'}")
    
    def fill_order(
        self,
        order: Order,
        fill_price: float,
        commission: float,
        slippage: float,
    ) -> None:
        """Execute (fill) an order.
        
        Updates portfolio cash and positions.
        
        Args:
            order: Order being filled.
            fill_price: Execution price per share.
            commission: Commission cost in dollars.
            slippage: Slippage cost in dollars.
        """
        # Skip if already processed (may be called twice)
        if order.status == 'FILLED' and order in self.filled_orders:
            return
        
        ticker = order.ticker
        total_cost = fill_price * order.quantity + commission + slippage
        
        if order.side == 'BUY':
            # Check cash
            if self.cash < total_cost:
                logger.warning(
                    f"Insufficient cash to buy {order.quantity} shares of {ticker}"
                )
                return
            
            # Update cash
            self.cash -= total_cost
            
            # Update position
            if ticker in self.positions:
                pos = self.positions[ticker]
                # Update average cost
                new_avg_cost = (
                    (pos.average_cost * pos.shares + fill_price * order.quantity) /
                    (pos.shares + order.quantity)
                )
                pos.shares += order.quantity
                pos.average_cost = new_avg_cost
            else:
                self.positions[ticker] = Position(
                    ticker=ticker,
                    shares=order.quantity,
                    average_cost=fill_price,
                    entry_date=order.timestamp,
                )
        
        elif order.side == 'SELL':
            if ticker not in self.positions or self.positions[ticker].shares < order.quantity:
                logger.warning(
                    f"Insufficient position to sell {order.quantity} shares of {ticker}"
                )
                return
            
            # Close position (FIFO)
            pos = self.positions[ticker]
            pnl = (fill_price - pos.average_cost) * order.quantity - commission - slippage
            
            pos.shares -= order.quantity
            self.cash += fill_price * order.quantity - commission - slippage
            
            # Log trade
            trade = Trade(
                ticker=ticker,
                entry_date=pos.entry_date,
                entry_price=pos.average_cost,
                exit_date=order.timestamp,
                exit_price=fill_price,
                shares=order.quantity,
                side='LONG',
                pnl=pnl,
                pnl_percent=(pnl / (pos.average_cost * order.quantity)) if pos.average_cost else 0,
                holding_days=(order.timestamp - pos.entry_date).days,
            )
            self.trades.append(trade)
        
        # Mark order filled and track it
        order.status = 'FILLED'
        order.fill_price = fill_price
        order.fill_date = order.timestamp
        self.filled_orders.append(order)
    
    def compute_unrealized_pnl(self, current_prices: Dict[str, float]) -> float:
        """Compute unrealized PnL across all open positions.
        
        Args:
            current_prices: Dict mapping ticker -> current price.
            
        Returns:
            Total unrealized PnL in dollars.
        """
        pnl = 0.0
        for ticker, pos in self.positions.items():
            if not pos.is_open:
                continue
            current_price = current_prices.get(ticker)
            if current_price is not None:
                pnl += (current_price - pos.average_cost) * pos.shares
        return pnl
    
    def get_snapshot(self, timestamp: pd.Timestamp, current_prices: Dict[str, float]) -> PortfolioSnapshot:
        """Get portfolio snapshot at a point in time.
        
        Args:
            timestamp: Current timestamp.
            current_prices: Dict mapping ticker -> current price.
            
        Returns:
            PortfolioSnapshot.
        """
        unrealized_pnl = self.compute_unrealized_pnl(current_prices)
        total_value = self.cash + unrealized_pnl + sum(
            p.average_cost * p.shares for p in self.positions.values() if p.is_open
        )
        
        return PortfolioSnapshot(
            timestamp=timestamp,
            cash=self.cash,
            positions={k: v for k, v in self.positions.items() if v.is_open},
            total_value=total_value,
            leverage=self.leverage,
            exposure=self.exposure,
        )
    
    def get_realized_pnl(self) -> float:
        """Get total realized PnL from closed trades.
        
        Returns:
            Realized PnL in dollars.
        """
        return sum(t.pnl for t in self.trades)
    
    def to_dataframe(self) -> pd.DataFrame:
        """Convert trade history to DataFrame.
        
        Returns:
            DataFrame with columns: ticker, entry_date, entry_price, 
                                   exit_date, exit_price, shares, pnl, pnl_pct
        """
        if not self.trades:
            return pd.DataFrame()
        
        data = []
        for trade in self.trades:
            data.append({
                'ticker': trade.ticker,
                'entry_date': trade.entry_date,
                'entry_price': trade.entry_price,
                'exit_date': trade.exit_date,
                'exit_price': trade.exit_price,
                'shares': trade.shares,
                'pnl': trade.pnl,
                'pnl_pct': trade.pnl_percent,
                'holding_days': trade.holding_days,
            })
        
        return pd.DataFrame(data)
