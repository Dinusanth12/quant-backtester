"""
Execution models: slippage, commission, order filling.
"""

from typing import Literal, Optional
from dataclasses import dataclass
import numpy as np

from qb.core.models import Order, ExecutionResult
from qb.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class SlippageModel:
    """Model for execution slippage.
    
    Attributes:
        model_type: 'fixed_bps' or 'volume_based'.
        fixed_bps: Slippage in basis points (if fixed_bps model).
        volume_ratio: For volume_based: slippage = volume_ratio * (order_qty / avg_daily_volume)
    """
    model_type: str = "fixed_bps"
    fixed_bps: float = 1.0
    volume_ratio: float = 0.1
    
    def calculate(
        self,
        quantity: float,
        price: float,
        daily_volume: Optional[int] = None,
    ) -> float:
        """Calculate slippage in dollars.
        
        Args:
            quantity: Number of shares.
            price: Price per share.
            daily_volume: Daily volume (for volume-based model).
            
        Returns:
            Slippage cost in dollars.
        """
        if self.model_type == "fixed_bps":
            # Slippage = 0.01% * 100 bps
            return quantity * price * (self.fixed_bps / 10000)
        
        elif self.model_type == "volume_based":
            if daily_volume is None or daily_volume == 0:
                return 0.0
            
            volume_pct = quantity / daily_volume
            slippage_bps = self.volume_ratio * volume_pct * 10000
            return quantity * price * (slippage_bps / 10000)
        
        else:
            raise ValueError(f"Unknown slippage model: {self.model_type}")


@dataclass
class CommissionModel:
    """Model for trading commissions.
    
    Attributes:
        model_type: 'per_share', 'fixed', or 'tiered'.
        per_share_cost: Commission per share (if per_share model).
        fixed_cost: Fixed commission per order (if fixed model).
        tiers: List of (min_shares, cost_per_share) tuples (if tiered model).
    """
    model_type: str = "per_share"
    per_share_cost: float = 0.001
    fixed_cost: float = 0.0
    tiers: list = None
    
    def __post_init__(self) -> None:
        """Validate commission model."""
        if self.tiers is None:
            self.tiers = []
    
    def calculate(self, quantity: float) -> float:
        """Calculate commission in dollars.
        
        Args:
            quantity: Number of shares.
            
        Returns:
            Commission in dollars.
        """
        if self.model_type == "per_share":
            return quantity * self.per_share_cost
        
        elif self.model_type == "fixed":
            return self.fixed_cost
        
        elif self.model_type == "tiered":
            # Find applicable tier
            for min_qty, cost_per_share in self.tiers:
                if quantity >= min_qty:
                    return quantity * cost_per_share
            return 0.0
        
        else:
            raise ValueError(f"Unknown commission model: {self.model_type}")


class OrderExecutor:
    """Execute orders with slippage and commission."""
    
    def __init__(
        self,
        slippage: Optional[SlippageModel] = None,
        commission: Optional[CommissionModel] = None,
    ) -> None:
        """Initialize executor.
        
        Args:
            slippage: Slippage model.
            commission: Commission model.
        """
        self.slippage = slippage or SlippageModel()
        self.commission = commission or CommissionModel()
    
    def execute(
        self,
        order: Order,
        fill_price: float,
        daily_volume: Optional[int] = None,
    ) -> ExecutionResult:
        """Execute an order.
        
        Args:
            order: Order to execute.
            fill_price: Execution price.
            daily_volume: Daily volume for slippage calculation.
            
        Returns:
            ExecutionResult with fill details.
        """
        # Calculate slippage
        slippage_cost = self.slippage.calculate(
            order.quantity,
            fill_price,
            daily_volume,
        )
        
        # Calculate commission
        commission = self.commission.calculate(order.quantity)
        
        # Fill order
        filled_order = Order(
            ticker=order.ticker,
            timestamp=order.timestamp,
            side=order.side,
            quantity=order.quantity,
            order_type=order.order_type,
            limit_price=order.limit_price,
            status='FILLED',
            fill_price=fill_price,
            fill_date=order.timestamp,  # Filled at next bar's close
        )
        
        return ExecutionResult(
            order=filled_order,
            slippage_cost=slippage_cost,
            commission=commission,
        )
    
    def calculate_execution_price(
        self,
        order: Order,
        bar_close: float,
        daily_volume: Optional[int] = None,
    ) -> float:
        """Calculate actual execution price including slippage.
        
        For market orders, this is close ± slippage.
        
        Args:
            order: Order.
            bar_close: Bar close price.
            daily_volume: Daily volume.
            
        Returns:
            Effective execution price per share.
        """
        if order.side == 'BUY':
            # Buyer pays more (slippage is negative impact)
            slippage_ratio = self.slippage.calculate(
                order.quantity,
                bar_close,
                daily_volume,
            ) / (order.quantity * bar_close)
            return bar_close * (1 + slippage_ratio)
        else:  # SELL
            # Seller gets less
            slippage_ratio = self.slippage.calculate(
                order.quantity,
                bar_close,
                daily_volume,
            ) / (order.quantity * bar_close)
            return bar_close * (1 - slippage_ratio)
