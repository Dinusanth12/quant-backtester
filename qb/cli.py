"""
Command-line interface for the backtester.

Usage:
    qb run --config config.yaml
    qb report --run-id <run_id>
"""

import argparse
import sys
from pathlib import Path

from qb.config import BacktesterConfig
from qb.data.loader import DataLoader
from qb.core.engine_vectorized import VectorizedEngine
from qb.reporting.report import Reporter
from qb.utils.logging import setup_logging
from qb.utils.validation import ValidationError
from qb.strategies.sma_crossover import SMAStrategy
from qb.strategies.momentum_cs import MomentumStrategy


# Strategy registry
STRATEGIES = {
    'sma_crossover': SMAStrategy,
    'momentum': MomentumStrategy,
}


def cmd_run(args):
    """Execute: qb run --config config.yaml
    
    Args:
        args: Parsed command-line arguments.
    """
    try:
        # Load config
        if not Path(args.config).exists():
            print(f"Error: Config file not found: {args.config}")
            return 1
        
        config = BacktesterConfig.from_yaml(args.config)
        
        # Setup logging
        logger = setup_logging(level=config.log_level)
        
        # Create data loader
        data_loader = DataLoader(config.data)
        data = data_loader.load_universe()
        
        if not data:
            print("Error: Failed to load data")
            return 1
        
        # Instantiate strategy
        strategy_name = config.strategy.name
        if strategy_name not in STRATEGIES:
            print(f"Error: Unknown strategy: {strategy_name}")
            print(f"Available: {', '.join(STRATEGIES.keys())}")
            return 1
        
        StrategyClass = STRATEGIES[strategy_name]
        strategy = StrategyClass(config.strategy.params)
        
        # Run backtest
        engine = VectorizedEngine(config, strategy)
        result = engine.run(data, run_id=config.name)
        
        # Generate report
        reporter = Reporter()
        report = reporter.generate_report(result)
        reporter.print_summary(report)
        
        # Save outputs
        reporter.save_report(result)
        
        print(f"\nResults saved to results/{config.name}")
        return 0
        
    except ValidationError as e:
        print(f"Validation Error: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def cmd_report(args):
    """Execute: qb report --run-id <run_id>
    
    Args:
        args: Parsed command-line arguments.
    """
    try:
        results_dir = Path("results") / args.run_id
        report_file = results_dir / "report.json"
        
        if not report_file.exists():
            print(f"Error: Report not found: {report_file}")
            return 1
        
        import json
        with open(report_file) as f:
            report = json.load(f)
        
        reporter = Reporter()
        reporter.print_summary(report)
        
        return 0
        
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Quant Backtester: Production-grade backtesting framework"
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Command')
    
    # qb run command
    run_parser = subparsers.add_parser('run', help='Run a backtest')
    run_parser.add_argument(
        '--config',
        required=True,
        help='Path to YAML config file'
    )
    run_parser.set_defaults(func=cmd_run)
    
    # qb report command
    report_parser = subparsers.add_parser('report', help='Display report')
    report_parser.add_argument(
        '--run-id',
        required=True,
        help='Run ID (directory name in results/)'
    )
    report_parser.set_defaults(func=cmd_report)
    
    args = parser.parse_args()
    
    if not hasattr(args, 'func'):
        parser.print_help()
        return 1
    
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
