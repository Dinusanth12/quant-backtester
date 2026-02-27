"""
Parameter sweep framework: grid search, parameter optimization.
"""

from typing import Dict, List, Any, Tuple, Optional
import itertools
import pandas as pd
import json
from pathlib import Path
from hashlib import md5

from qb.config import BacktesterConfig
from qb.core.engine_vectorized import VectorizedEngine, BacktestResult
from qb.strategies.base import BaseStrategy
from qb.utils.logging import get_logger

logger = get_logger(__name__)


class ParameterGrid:
    """Generate grid of parameter combinations."""
    
    @staticmethod
    def generate(param_dict: Dict[str, List[Any]]) -> List[Dict[str, Any]]:
        """Generate all parameter combinations.
        
        Args:
            param_dict: Dict mapping param_name -> list of values.
            
        Returns:
            List of dicts, each representing one combination.
        """
        if not param_dict:
            return [{}]
        
        keys = param_dict.keys()
        values = param_dict.values()
        
        combinations = list(itertools.product(*values))
        
        return [dict(zip(keys, combo)) for combo in combinations]


class ParameterSweeper:
    """Run parameter sweeps (grid search over strategy parameters)."""
    
    def __init__(self, cache_dir: str = ".param_cache") -> None:
        """Initialize sweeper.
        
        Args:
            cache_dir: Directory for caching sweep results.
        """
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
    
    def sweep(
        self,
        config: BacktesterConfig,
        strategy_class: type,
        param_grid: Dict[str, List[Any]],
        data: Dict[str, pd.DataFrame],
        use_cache: bool = True,
    ) -> Tuple[List[Tuple[Dict, BacktestResult]], pd.DataFrame]:
        """Run parameter sweep.
        
        Args:
            config: Backtester config.
            strategy_class: Strategy class to instantiate.
            param_grid: Grid of parameters to sweep.
            data: Historical data for all tickers.
            use_cache: Whether to use cached results.
            
        Returns:
            Tuple of (list of (params, result), summary DataFrame).
        """
        # Generate all parameter combinations
        param_list = ParameterGrid.generate(param_grid)
        logger.info(f"Running sweep over {len(param_list)} parameter combinations")
        
        results = []
        
        for i, params in enumerate(param_list):
            logger.info(f"[{i+1}/{len(param_list)}] Testing params: {params}")
            
            # Check cache
            cache_key = self._get_cache_key(config, params)
            if use_cache:
                cached = self._load_from_cache(cache_key)
                if cached is not None:
                    logger.info("  (cached)")
                    results.append((params, cached))
                    continue
            
            # Run backtest with these params
            config_copy = self._copy_config(config)
            config_copy.strategy.params = params
            
            strategy = strategy_class(params)
            engine = VectorizedEngine(config_copy, strategy)
            
            try:
                result = engine.run(data, run_id=f"{config.name}_sweep_{i+1}")
                results.append((params, result))
                
                # Cache result
                if use_cache:
                    self._save_to_cache(cache_key, result)
                    
            except Exception as e:
                logger.error(f"  Failed: {e}")
                continue
        
        # Summary DataFrame
        summary = self._summarize_results(results, param_list)
        
        return results, summary
    
    def _get_cache_key(
        self,
        config: BacktesterConfig,
        params: Dict[str, Any],
    ) -> str:
        """Generate cache key for a parameter set.
        
        Args:
            config: Config.
            params: Parameters.
            
        Returns:
            Cache key string.
        """
        key_str = f"{config.name}_{config.strategy.name}_{json.dumps(params, sort_keys=True, default=str)}"
        return md5(key_str.encode()).hexdigest()
    
    def _load_from_cache(self, cache_key: str) -> Optional[BacktestResult]:
        """Load cached result.
        
        Args:
            cache_key: Cache key.
            
        Returns:
            BacktestResult or None if not cached.
        """
        cache_file = self.cache_dir / f"{cache_key}.json"
        if not cache_file.exists():
            return None
        
        # Note: Full result serialization would require custom JSON encoder
        # For now, we'll just load metrics
        try:
            with open(cache_file) as f:
                cached_data = json.load(f)
            # Could reconstruct a lightweight result here
            return None  # Placeholder
        except Exception:
            return None
    
    def _save_to_cache(
        self,
        cache_key: str,
        result: BacktestResult,
    ) -> None:
        """Save result to cache.
        
        Args:
            cache_key: Cache key.
            result: Result to cache.
        """
        cache_file = self.cache_dir / f"{cache_key}.json"
        try:
            cache_data = {
                'metrics': result.metrics,
                'config': result.config.to_dict(),
            }
            with open(cache_file, "w") as f:
                json.dump(cache_data, f, default=str)
        except Exception as e:
            logger.warning(f"Failed to cache result: {e}")
    
    @staticmethod
    def _copy_config(config: BacktesterConfig) -> BacktesterConfig:
        """Create a deep copy of config.
        
        Args:
            config: Config to copy.
            
        Returns:
            New config instance.
        """
        import copy
        return copy.deepcopy(config)
    
    @staticmethod
    def _summarize_results(
        results: List[Tuple[Dict, BacktestResult]],
        param_list: List[Dict],
    ) -> pd.DataFrame:
        """Summarize sweep results.
        
        Args:
            results: List of (params, result) tuples.
            param_list: Original parameter list.
            
        Returns:
            Summary DataFrame (params + key metrics).
        """
        rows = []
        
        for params, result in results:
            row = params.copy()
            row['total_return'] = result.metrics['total_return']
            row['realized_pnl'] = result.metrics['realized_pnl']
            row['total_trades'] = result.metrics['total_trades']
            rows.append(row)
        
        if not rows:
            return pd.DataFrame()
        
        return pd.DataFrame(rows)
