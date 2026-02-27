"""
Reporting: generate run reports and summaries.
"""

from typing import Dict, Any, Optional
from pathlib import Path
import json
import pandas as pd
import subprocess

from qb.core.engine_vectorized import BacktestResult
from qb.metrics.performance import PerformanceMetrics, TradeStats
from qb.utils.logging import get_logger

logger = get_logger(__name__)


class Reporter:
    """Generate backtest reports and outputs."""
    
    def __init__(self, output_dir: str = "results") -> None:
        """Initialize reporter.
        
        Args:
            output_dir: Base output directory for all reports.
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def generate_report(
        self,
        result: BacktestResult,
        benchmark_data: Optional[pd.DataFrame] = None,
    ) -> Dict[str, Any]:
        """Generate comprehensive report from backtest result.
        
        Args:
            result: BacktestResult from engine.
            benchmark_data: Optional benchmark equity curve.
            
        Returns:
            Report dict with all metrics and metadata.
        """
        # Performance metrics
        metrics_calc = PerformanceMetrics(
            result.equity_curve,
            benchmark_data,
            risk_free_rate=result.config.metrics.risk_free_rate,
        )
        performance_metrics = metrics_calc.calculate_all()
        
        # Trade stats
        trade_stats_calc = TradeStats(result.trades)
        trade_stats = trade_stats_calc.calculate_all()
        
        # Git info (if available)
        git_info = self._get_git_info()
        
        report = {
            'metadata': {
                'run_id': result.run_id,
                'strategy': result.config.strategy.name,
                'tickers': result.config.data.tickers,
                'start_date': result.config.data.start_date,
                'end_date': result.config.data.end_date,
                'initial_capital': result.config.portfolio.initial_capital,
                'git_commit': git_info.get('commit'),
                'git_branch': git_info.get('branch'),
            },
            'performance': performance_metrics,
            'trade_stats': trade_stats,
            'config': result.config.to_dict(),
        }
        
        return report
    
    def save_report(
        self,
        result: BacktestResult,
        benchmark_data: Optional[pd.DataFrame] = None,
    ) -> Path:
        """Save backtest report and outputs.
        
        Creates a directory structure:
            results/{run_id}/
                - config.yaml
                - report.json
                - equity_curve.csv
                - trades.csv
                - positions.csv
        
        Args:
            result: BacktestResult from engine.
            benchmark_data: Optional benchmark data.
            
        Returns:
            Path to the run directory.
        """
        run_dir = self.output_dir / result.run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        
        # Save config
        result.config.save_yaml(str(run_dir / "config.yaml"))
        
        # Generate and save report
        report = self.generate_report(result, benchmark_data)
        with open(run_dir / "report.json", "w") as f:
            json.dump(report, f, indent=2, default=str)
        
        # Save equity curve
        result.equity_curve.to_csv(run_dir / "equity_curve.csv")
        
        # Save trades
        if not result.trades.empty:
            result.trades.to_csv(run_dir / "trades.csv", index=False)
        
        # Save positions timeline
        if not result.positions_timeline.empty:
            result.positions_timeline.to_csv(run_dir / "positions.csv")
        
        logger.info(f"Report saved to {run_dir}")
        
        return run_dir
    
    def generate_summary(self, report: Dict[str, Any]) -> str:
        """Generate human-readable text summary of report.
        
        Args:
            report: Report dict from generate_report().
            
        Returns:
            Formatted text summary.
        """
        lines = []
        
        lines.append("=" * 70)
        lines.append(f"BACKTEST REPORT: {report['metadata']['run_id']}")
        lines.append("=" * 70)
        
        # Metadata
        lines.append("\nMETADATA")
        lines.append("-" * 70)
        lines.append(f"Strategy:       {report['metadata']['strategy']}")
        lines.append(f"Tickers:        {', '.join(report['metadata']['tickers'])}")
        lines.append(f"Period:         {report['metadata']['start_date']} to {report['metadata']['end_date']}")
        lines.append(f"Initial Capital: ${report['metadata']['initial_capital']:,.2f}")
        
        # Performance metrics
        lines.append("\nPERFORMANCE METRICS")
        lines.append("-" * 70)
        perf = report['performance']
        lines.append(f"Total Return:   {perf['total_return']*100:>8.2f}%")
        lines.append(f"CAGR:           {perf['cagr']*100:>8.2f}%")
        lines.append(f"Volatility:     {perf['annual_volatility']*100:>8.2f}%")
        lines.append(f"Sharpe Ratio:   {perf['sharpe_ratio']:>8.2f}")
        lines.append(f"Sortino Ratio:  {perf['sortino_ratio']:>8.2f}")
        lines.append(f"Max Drawdown:   {perf['max_drawdown']*100:>8.2f}%")
        lines.append(f"Calmar Ratio:   {perf['calmar_ratio']:>8.2f}")
        lines.append(f"Win Rate:       {perf['win_rate']*100:>8.2f}%")
        lines.append(f"Profit Factor:  {perf['profit_factor']:>8.2f}")
        
        # Trade stats
        lines.append("\nTRADE STATISTICS")
        lines.append("-" * 70)
        trades = report['trade_stats']
        lines.append(f"Total Trades:   {trades['total_trades']:>8d}")
        lines.append(f"Winning:        {trades['winning_trades']:>8d}")
        lines.append(f"Losing:         {trades['losing_trades']:>8d}")
        lines.append(f"Win Rate:       {trades['win_rate']*100:>8.2f}%")
        lines.append(f"Avg Winner:     ${trades['avg_winner']:>8,.2f}")
        lines.append(f"Avg Loser:      ${trades['avg_loser']:>8,.2f}")
        lines.append(f"Avg Hold Days:  {trades['avg_holding_days']:>8.1f}")
        
        lines.append("\n" + "=" * 70)
        
        return "\n".join(lines)
    
    def print_summary(self, report: Dict[str, Any]) -> None:
        """Print summary to console.
        
        Args:
            report: Report dict.
        """
        print(self.generate_summary(report))
    
    @staticmethod
    def _get_git_info() -> Dict[str, Optional[str]]:
        """Get current git commit and branch.
        
        Returns:
            Dict with 'commit' and 'branch' keys.
        """
        try:
            commit = subprocess.check_output(
                ["git", "rev-parse", "HEAD"],
                stderr=subprocess.DEVNULL
            ).decode().strip()[:8]
        except Exception:
            commit = None
        
        try:
            branch = subprocess.check_output(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                stderr=subprocess.DEVNULL
            ).decode().strip()
        except Exception:
            branch = None
        
        return {'commit': commit, 'branch': branch}
