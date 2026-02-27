"""
Configuration module for backtester.

Handles YAML configuration loading and validation.
"""

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional
from pathlib import Path
import yaml

from qb.utils.validation import (
    validate_tickers,
    validate_positive,
    validate_probability,
    ValidationError,
)


@dataclass
class DataConfig:
    """Data layer configuration.
    
    Attributes:
        tickers: List of ticker symbols.
        start_date: Start date (YYYY-MM-DD format).
        end_date: End date (YYYY-MM-DD format).
        data_source: 'csv' or 'yfinance'.
        csv_path: Path to CSV file (if csv source).
        adjust_prices: Whether to adjust for splits/dividends.
    """
    tickers: List[str]
    start_date: str
    end_date: str
    data_source: str = "yfinance"
    csv_path: Optional[str] = None
    adjust_prices: bool = True

    def __post_init__(self) -> None:
        """Validate data config."""
        self.tickers = validate_tickers(self.tickers)
        if self.data_source == "csv" and not self.csv_path:
            raise ValidationError("csv_path required when data_source='csv'")


@dataclass
class ExecutionConfig:
    """Execution model configuration.
    
    Attributes:
        slippage_bps: Slippage in basis points.
        commission_per_share: Commission per share traded.
        min_commission: Minimum commission per order.
    """
    slippage_bps: float = 1.0
    commission_per_share: float = 0.001
    min_commission: float = 0.0

    def __post_init__(self) -> None:
        """Validate execution config."""
        self.slippage_bps = validate_positive(self.slippage_bps, "slippage_bps", allow_zero=True)
        self.commission_per_share = validate_positive(
            self.commission_per_share, "commission_per_share", allow_zero=True
        )
        self.min_commission = validate_positive(
            self.min_commission, "min_commission", allow_zero=True
        )


@dataclass
class PortfolioConfig:
    """Portfolio configuration.
    
    Attributes:
        initial_capital: Initial cash in dollars.
        max_leverage: Maximum leverage ratio.
        rebalance_frequency: 'daily', 'weekly', 'monthly'.
        position_sizing: 'equal_weight', 'volatility_target', 'risk_parity'.
    """
    initial_capital: float
    max_leverage: float = 1.0
    rebalance_frequency: str = "daily"
    position_sizing: str = "equal_weight"

    def __post_init__(self) -> None:
        """Validate portfolio config."""
        self.initial_capital = validate_positive(self.initial_capital, "initial_capital")
        self.max_leverage = validate_positive(self.max_leverage, "max_leverage")


@dataclass
class StrategyConfig:
    """Strategy configuration.
    
    Attributes:
        name: Strategy class name.
        params: Strategy-specific parameters.
    """
    name: str
    params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MetricsConfig:
    """Metrics configuration.
    
    Attributes:
        benchmark_ticker: Benchmark for comparison (e.g., 'SPY').
        min_periods: Minimum periods for rolling metrics.
        risk_free_rate: Annual risk-free rate for Sharpe/Sortino.
    """
    benchmark_ticker: str = "SPY"
    min_periods: int = 252
    risk_free_rate: float = 0.04

    def __post_init__(self) -> None:
        """Validate metrics config."""
        self.risk_free_rate = validate_probability(self.risk_free_rate, "risk_free_rate")


@dataclass
class BacktesterConfig:
    """Top-level backtester configuration.
    
    Attributes:
        name: Run name/ID.
        data: Data configuration.
        execution: Execution model configuration.
        portfolio: Portfolio configuration.
        strategy: Strategy configuration.
        metrics: Metrics configuration.
        seed: Random seed for reproducibility.
        log_level: Logging level.
    """
    name: str
    data: DataConfig
    portfolio: PortfolioConfig
    strategy: StrategyConfig
    execution: ExecutionConfig = field(default_factory=ExecutionConfig)
    metrics: MetricsConfig = field(default_factory=MetricsConfig)
    seed: int = 42
    log_level: str = "INFO"

    @classmethod
    def from_yaml(cls, path: str) -> "BacktesterConfig":
        """Load configuration from YAML file.
        
        Args:
            path: Path to YAML config file.
            
        Returns:
            BacktesterConfig instance.
            
        Raises:
            ValidationError: If config is invalid.
        """
        with open(path) as f:
            raw_config = yaml.safe_load(f)
        
        if not isinstance(raw_config, dict):
            raise ValidationError("Config file must contain a YAML dict")
        
        try:
            # Build nested configs
            data_cfg = DataConfig(**raw_config.get("data", {}))
            execution_cfg = ExecutionConfig(**raw_config.get("execution", {}))
            portfolio_cfg = PortfolioConfig(**raw_config.get("portfolio", {}))
            strategy_cfg = StrategyConfig(**raw_config.get("strategy", {}))
            metrics_cfg = MetricsConfig(**raw_config.get("metrics", {}))
            
            return cls(
                name=raw_config.get("name", "backtest_run"),
                data=data_cfg,
                execution=execution_cfg,
                portfolio=portfolio_cfg,
                strategy=strategy_cfg,
                metrics=metrics_cfg,
                seed=raw_config.get("seed", 42),
                log_level=raw_config.get("log_level", "INFO"),
            )
        except (KeyError, TypeError, ValueError) as e:
            raise ValidationError(f"Invalid config: {e}") from e

    def to_dict(self) -> Dict[str, Any]:
        """Convert config to dictionary.
        
        Returns:
            Dict representation of config.
        """
        result = {
            "name": self.name,
            "data": asdict(self.data),
            "execution": asdict(self.execution),
            "portfolio": asdict(self.portfolio),
            "strategy": asdict(self.strategy),
            "metrics": asdict(self.metrics),
            "seed": self.seed,
            "log_level": self.log_level,
        }
        return result

    def save_yaml(self, path: str) -> None:
        """Save configuration to YAML file.
        
        Args:
            path: Output file path.
        """
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            yaml.dump(self.to_dict(), f, default_flow_style=False)
