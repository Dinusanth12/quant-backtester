"""
GUI Application for Quant Backtester.

Provides interactive parameter adjustment and results visualization.
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from pathlib import Path
import threading
import json

from qb.config import BacktesterConfig, DataConfig, ExecutionConfig, PortfolioConfig, StrategyConfig, MetricsConfig
from qb.data.loader import DataLoader
from qb.core.engine_vectorized import VectorizedEngine
from qb.strategies.mean_reversion import MeanReversionStrategy
from qb.strategies.momentum_volatility import MomentumVolatilityStrategy
from qb.strategies.multi_factor import MultiFactorStrategy
from qb.reporting.report import Reporter
from qb.utils.logging import setup_logging, get_logger

logger = get_logger(__name__)


class BacktesterGUI:
    """Main GUI Application for Backtester."""
    
    def __init__(self, root):
        """Initialize GUI.
        
        Args:
            root: Tkinter root window.
        """
        self.root = root
        self.root.title("Quant Backtester")
        self.root.geometry("1400x900")
        
        # Setup logging
        setup_logging(level="INFO")
        
        # Strategy registry
        self.strategies = {
            'mean_reversion': MeanReversionStrategy,
            'momentum_volatility': MomentumVolatilityStrategy,
            'multi_factor': MultiFactorStrategy,
        }
        
        # Strategy parameters (min, max, default)
        self.strategy_params = {
            'mean_reversion': {
                'sma_period': (10, 50, 20),
                'bb_std': (1.0, 3.0, 2.0),
                'exit_threshold': (0.001, 0.05, 0.01),
            },
            'momentum_volatility': {
                'momentum_period': (5, 30, 20),
                'volatility_period': (10, 60, 30),
                'momentum_threshold': (0.001, 0.05, 0.02),
                'volatility_percentile': (40, 80, 60),
            },
            'multi_factor': {
                'momentum_period': (5, 20, 10),
                'rsi_period': (7, 28, 14),
                'trend_period': (30, 100, 50),
                'momentum_threshold': (0.001, 0.05, 0.005),
            },
        }
        
        # Create UI
        self._create_widgets()
        
        # Backtest results
        self.last_result = None
    
    def _create_widgets(self) -> None:
        """Create GUI widgets."""
        # Main container
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Left panel (inputs)
        left_frame = ttk.LabelFrame(main_frame, text="Configuration", padding=10)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False, padx=5)
        
        # Tickers
        ttk.Label(left_frame, text="Tickers (comma-separated):").pack(anchor=tk.W)
        self.tickers_var = tk.StringVar(value="SPY,QQQ,IWM")
        ttk.Entry(left_frame, textvariable=self.tickers_var, width=40).pack(fill=tk.X, pady=(0, 10))
        
        # Date range - Quick period selection
        ttk.Label(left_frame, text="Period:").pack(anchor=tk.W)
        self.period_var = tk.StringVar(value="3y")
        period_combo = ttk.Combobox(
            left_frame,
            textvariable=self.period_var,
            values=["1mo", "3mo", "6mo", "1y", "2y", "3y", "5y", "10y", "custom"],
            state="readonly",
            width=37,
        )
        period_combo.pack(fill=tk.X, pady=(0, 10))
        period_combo.bind("<<ComboboxSelected>>", self._on_period_change)
        
        # Custom date range (shown only when "custom" is selected)
        self.date_frame = ttk.Frame(left_frame)
        self.date_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(self.date_frame, text="Start Date (YYYY-MM-DD):").pack(anchor=tk.W)
        self.start_date_var = tk.StringVar(value="2022-01-01")
        ttk.Entry(self.date_frame, textvariable=self.start_date_var, width=40).pack(fill=tk.X, pady=(0, 5))
        
        ttk.Label(self.date_frame, text="End Date (YYYY-MM-DD):").pack(anchor=tk.W)
        self.end_date_var = tk.StringVar(value="2025-12-31")
        ttk.Entry(self.date_frame, textvariable=self.end_date_var, width=40).pack(fill=tk.X, pady=(0, 10))
        
        # Hide custom dates by default
        self.date_frame.pack_forget()
        
        # Strategy selection
        ttk.Label(left_frame, text="Strategy:").pack(anchor=tk.W)
        self.strategy_var = tk.StringVar(value="mean_reversion")
        strategy_combo = ttk.Combobox(
            left_frame,
            textvariable=self.strategy_var,
            values=list(self.strategies.keys()),
            state="readonly",
            width=37,
        )
        strategy_combo.pack(fill=tk.X, pady=(0, 10))
        strategy_combo.bind("<<ComboboxSelected>>", self._on_strategy_change)
        
        # Strategy parameters frame
        ttk.Label(left_frame, text="Strategy Parameters:").pack(anchor=tk.W, pady=(10, 0))
        self.params_frame = ttk.Frame(left_frame)
        self.params_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.param_vars = {}
        self._create_strategy_params()
        
        # Portfolio settings
        ttk.Label(left_frame, text="Initial Capital:").pack(anchor=tk.W)
        self.capital_var = tk.StringVar(value="100000")
        ttk.Entry(left_frame, textvariable=self.capital_var, width=40).pack(fill=tk.X, pady=(0, 10))
        
        # Execution settings
        ttk.Label(left_frame, text="Slippage (bps):").pack(anchor=tk.W)
        self.slippage_var = tk.StringVar(value="2.0")
        ttk.Entry(left_frame, textvariable=self.slippage_var, width=40).pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(left_frame, text="Commission per Share:").pack(anchor=tk.W)
        self.commission_var = tk.StringVar(value="0.001")
        ttk.Entry(left_frame, textvariable=self.commission_var, width=40).pack(fill=tk.X, pady=(0, 10))
        
        # Run button
        self.run_button = ttk.Button(left_frame, text="Run Backtest", command=self._run_backtest)
        self.run_button.pack(fill=tk.X, pady=20)
        
        # Status
        self.status_var = tk.StringVar(value="Ready")
        status_label = ttk.Label(left_frame, textvariable=self.status_var, foreground="blue")
        status_label.pack(anchor=tk.W, pady=(10, 0))
        
        # Right panel (results)
        right_frame = ttk.LabelFrame(main_frame, text="Results", padding=10)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=5)
        
        # Results notebook
        self.results_notebook = ttk.Notebook(right_frame)
        self.results_notebook.pack(fill=tk.BOTH, expand=True)
        
        # Metrics tab
        metrics_frame = ttk.Frame(self.results_notebook)
        self.results_notebook.add(metrics_frame, text="Metrics")
        
        self.metrics_text = scrolledtext.ScrolledText(
            metrics_frame,
            width=60,
            height=30,
            font=("Courier", 9),
        )
        self.metrics_text.pack(fill=tk.BOTH, expand=True)
        
        # Trades tab
        trades_frame = ttk.Frame(self.results_notebook)
        self.results_notebook.add(trades_frame, text="Trades")
        
        self.trades_text = scrolledtext.ScrolledText(
            trades_frame,
            width=60,
            height=30,
            font=("Courier", 8),
        )
        self.trades_text.pack(fill=tk.BOTH, expand=True)
        
        # Equity curve tab
        equity_frame = ttk.Frame(self.results_notebook)
        self.results_notebook.add(equity_frame, text="Equity Curve")
        
        self.equity_text = scrolledtext.ScrolledText(
            equity_frame,
            width=60,
            height=30,
            font=("Courier", 8),
        )
        self.equity_text.pack(fill=tk.BOTH, expand=True)
    
    def _create_strategy_params(self) -> None:
        """Create strategy parameter inputs."""
        # Clear existing
        for widget in self.params_frame.winfo_children():
            widget.destroy()
        self.param_vars = {}
        
        strategy = self.strategy_var.get()
        params = self.strategy_params.get(strategy, {})
        
        for param_name, (min_val, max_val, default) in params.items():
            frame = ttk.Frame(self.params_frame)
            frame.pack(fill=tk.X, pady=2)
            
            ttk.Label(frame, text=f"  {param_name}:").pack(side=tk.LEFT, anchor=tk.W)
            var = tk.StringVar(value=str(default))
            self.param_vars[param_name] = var
            
            ttk.Entry(frame, textvariable=var, width=20).pack(side=tk.RIGHT)
    
    def _on_strategy_change(self, event=None) -> None:
        """Handle strategy change."""
        self._create_strategy_params()
    
    def _on_period_change(self, event=None) -> None:
        """Handle period selection change."""
        if self.period_var.get() == "custom":
            self.date_frame.pack(fill=tk.X, pady=(0, 10))
        else:
            self.date_frame.pack_forget()
    
    def _run_backtest(self) -> None:
        """Run backtest in separate thread."""
        # Disable button during run
        self.run_button.config(state=tk.DISABLED)
        self.status_var.set("Running backtest...")
        
        # Run in thread to avoid blocking UI
        thread = threading.Thread(target=self._backtest_thread)
        thread.daemon = True
        thread.start()
    
    def _backtest_thread(self) -> None:
        """Backtest execution in separate thread."""
        try:
            # Parse inputs
            tickers = [t.strip().upper() for t in self.tickers_var.get().split(',')]
            strategy_name = self.strategy_var.get()
            initial_capital = float(self.capital_var.get())
            slippage = float(self.slippage_var.get())
            commission = float(self.commission_var.get())
            
            # Determine dates based on period or custom selection
            period = self.period_var.get()
            if period == "custom":
                start_date = self.start_date_var.get()
                end_date = self.end_date_var.get()
            else:
                # Use yfinance period format
                start_date = None
                end_date = None
            
            # Get strategy params
            strategy_params = {k: float(v.get()) if '.' in v.get() else int(v.get()) 
                             for k, v in self.param_vars.items()}
            
            self.status_var.set(f"Fetching data for {len(tickers)} tickers...")
            self.root.update()
            
            # Fetch data from yfinance
            import yfinance as yf
            data_dict = {}
            fetch_errors = []
            
            for ticker in tickers:
                self.status_var.set(f"Fetching {ticker}...")
                self.root.update()
                
                try:
                    # Use period if not custom dates
                    if period != "custom":
                        logger.info(f"Fetching {ticker} with period={period}")
                        df = yf.Ticker(ticker).history(period=period)
                    else:
                        logger.info(f"Fetching {ticker} from {start_date} to {end_date}")
                        df = yf.download(ticker, start=start_date, end=end_date, progress=False, auto_adjust=False)
                    
                    if df is None or (isinstance(df, pd.DataFrame) and df.empty):
                        msg = f"No data returned for {ticker}"
                        logger.warning(msg)
                        fetch_errors.append(msg)
                        continue
                    
                    # Handle MultiIndex columns (from download with multiple tickers)
                    if isinstance(df.columns, pd.MultiIndex):
                        df.columns = df.columns.get_level_values(0)
                    
                    # Normalize columns to lowercase
                    df.columns = [str(col).lower().replace(' ', '_') for col in df.columns]
                    
                    # Verify required columns exist
                    required = ['open', 'high', 'low', 'close', 'volume']
                    missing = [col for col in required if col not in df.columns]
                    if missing:
                        msg = f"Missing columns {missing} for {ticker}. Available: {list(df.columns)}"
                        logger.warning(msg)
                        fetch_errors.append(msg)
                        continue
                    
                    # Add adj_close if missing (use close as fallback)
                    if 'adj_close' not in df.columns:
                        if 'adjustclose' in df.columns:
                            df = df.rename(columns={'adjustclose': 'adj_close'})
                        else:
                            df['adj_close'] = df['close']
                    
                    # Ensure datetime index
                    if not isinstance(df.index, pd.DatetimeIndex):
                        df.index = pd.to_datetime(df.index)
                    
                    data_dict[ticker] = df
                    logger.info(f"Successfully loaded {len(df)} rows for {ticker}")
                    
                except Exception as e:
                    msg = f"Error fetching {ticker}: {type(e).__name__}: {str(e)}"
                    logger.error(msg)
                    fetch_errors.append(msg)
                    continue
            
            if not data_dict:
                error_msg = "No data fetched for any tickers.\n\n"
                if fetch_errors:
                    error_msg += "Errors:\n" + "\n".join(fetch_errors[:3])  # Show first 3 errors
                    if len(fetch_errors) > 3:
                        error_msg += f"\n... and {len(fetch_errors)-3} more errors"
                else:
                    error_msg += "Check ticker symbols, internet connection, or try different date ranges."
                raise ValueError(error_msg)
            
            self.status_var.set("Building configuration...")
            self.root.update()
            
            # Get actual date range from loaded data
            all_dates = []
            for df in data_dict.values():
                all_dates.extend(df.index)
            all_dates = sorted(set(all_dates))
            if all_dates:
                start_date = str(all_dates[0].date())
                end_date = str(all_dates[-1].date())
            
            # Create config
            config = BacktesterConfig(
                name=f"gui_backtest_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                data=DataConfig(
                    tickers=tickers,
                    start_date=start_date,
                    end_date=end_date,
                    data_source="yfinance",
                ),
                portfolio=PortfolioConfig(initial_capital=initial_capital),
                execution=ExecutionConfig(
                    slippage_bps=slippage,
                    commission_per_share=commission,
                ),
                strategy=StrategyConfig(name=strategy_name, params=strategy_params),
                metrics=MetricsConfig(),
            )
            
            self.status_var.set("Running backtest...")
            self.root.update()
            
            # Run backtest
            StrategyClass = self.strategies[strategy_name]
            strategy = StrategyClass(strategy_params)
            
            engine = VectorizedEngine(config, strategy)
            result = engine.run(data_dict, run_id=config.name)
            
            self.last_result = result
            
            self.status_var.set("Rendering results...")
            self.root.update()
            
            # Display results
            self._display_results(result, config)
            
            self.status_var.set(f"✓ Backtest complete - {len(result.trades)} trades")
            
        except Exception as e:
            logger.error(f"Backtest error: {e}")
            messagebox.showerror("Backtest Error", str(e))
            self.status_var.set("Error")
        
        finally:
            self.run_button.config(state=tk.NORMAL)
    
    def _display_results(self, result, config) -> None:
        """Display backtest results.
        
        Args:
            result: BacktestResult.
            config: BacktesterConfig.
        """
        # Metrics
        metrics_text = f"""
BACKTEST RESULTS
{'='*60}

Configuration
──────────────────────────────────────────────────────────────
Strategy:        {config.strategy.name}
Tickers:         {', '.join(config.data.tickers)}
Period:          {config.data.start_date} to {config.data.end_date}
Initial Capital: ${config.portfolio.initial_capital:,.2f}

Performance Metrics
──────────────────────────────────────────────────────────────
Total Return:    {result.metrics['total_return']*100:>8.2f}%
CAGR:            {result.metrics.get('cagr', 0)*100:>8.2f}%
Volatility:      {result.metrics.get('annual_volatility', 0)*100:>8.2f}%
Sharpe Ratio:    {result.metrics.get('sharpe_ratio', 0):>8.2f}
Sortino Ratio:   {result.metrics.get('sortino_ratio', 0):>8.2f}
Max Drawdown:    {result.metrics.get('max_drawdown', 0)*100:>8.2f}%
Calmar Ratio:    {result.metrics.get('calmar_ratio', 0):>8.2f}
Win Rate:        {result.metrics.get('win_rate', 0)*100:>8.2f}%
Profit Factor:   {result.metrics.get('profit_factor', 0):>8.2f}

Trade Statistics
──────────────────────────────────────────────────────────────
Total Trades:    {len(result.trades):>8d}
Winning:         {len(result.trades[result.trades['pnl'] > 0]) if len(result.trades) > 0 else 0:>8d}
Losing:          {len(result.trades[result.trades['pnl'] <= 0]) if len(result.trades) > 0 else 0:>8d}
Avg Winner:      ${result.metrics.get('avg_winner', 0):>10,.2f}
Avg Loser:       ${result.metrics.get('avg_loser', 0):>10,.2f}
Avg Hold Days:   {result.metrics.get('avg_holding_days', 0):>8.1f}

Final Results
──────────────────────────────────────────────────────────────
Final NAV:       ${result.metrics['final_nav']:,.2f}
Realized PnL:    ${result.metrics['realized_pnl']:,.2f}
Unrealized PnL:  ${result.metrics.get('unrealized_pnl', 0):,.2f}
"""
        
        self.metrics_text.delete('1.0', tk.END)
        self.metrics_text.insert('1.0', metrics_text)
        
        # Trades
        trades_text = "Trade Ledger\n" + "="*60 + "\n\n"
        if not result.trades.empty:
            for i, (idx, trade) in enumerate(result.trades.iterrows(), 1):
                if i > 50:  # Show first 50
                    break
                trades_text += f"""Trade {i}:
  Ticker: {trade.get('ticker', 'N/A')}
  Entry:  {trade.get('entry_date', '')} @ ${trade.get('entry_price', 0):.2f} ({trade.get('shares', 0):.0f} shares)
  Exit:   {trade.get('exit_date', '')} @ ${trade.get('exit_price', 0):.2f}
  PnL:    ${trade.get('pnl', 0):,.2f} ({trade.get('pnl_percent', 0)*100:.2f}%)
  Hold:   {trade.get('holding_days', 0)} days

"""
        else:
            trades_text += "No trades executed"
        
        self.trades_text.delete('1.0', tk.END)
        self.trades_text.insert('1.0', trades_text)
        
        # Equity curve
        equity_text = "Daily Equity Curve\n" + "="*60 + "\n\n"
        if not result.equity_curve.empty:
            # Format equity curve nicely
            equity_df = result.equity_curve.copy()
            
            # Remove timezone from index for cleaner display
            if hasattr(equity_df.index, 'tz'):
                equity_df.index = equity_df.index.tz_localize(None)
            
            # Calculate daily returns if nav column exists
            if 'nav' in equity_df.columns:
                equity_df['daily_return'] = equity_df['nav'].pct_change() * 100
                equity_df = equity_df[['nav', 'daily_return']]
            
            # Format display
            equity_text += "Date                NAV        Daily Return\n"
            equity_text += "-" * 60 + "\n"
            
            for date_idx, row in equity_df.iterrows():
                date_str = date_idx.strftime('%Y-%m-%d') if hasattr(date_idx, 'strftime') else str(date_idx)
                nav = row.get('nav', 0)
                daily_ret = row.get('daily_return', 0)
                
                # Handle NaN values
                if pd.isna(daily_ret):
                    daily_ret = 0.0
                
                # Add simple bar chart representation
                if daily_ret != 0 and not pd.isna(daily_ret):
                    bar_len = int(abs(float(daily_ret)) * 5)  # Scale for readability
                    bar = '█' * min(bar_len, 20)
                    direction = '▲' if daily_ret > 0 else '▼'
                    equity_text += f"{date_str}  ${nav:>10,.0f}  {daily_ret:>7.2f}%  {direction} {bar}\n"
                else:
                    equity_text += f"{date_str}  ${nav:>10,.0f}  {daily_ret:>7.2f}%\n"
            
            # Summary statistics
            equity_text += "\n" + "="*60 + "\n"
            equity_text += "Summary\n" + "-"*60 + "\n"
            if 'nav' in equity_df.columns:
                nav_col = equity_df['nav']
                equity_text += f"Starting NAV:  ${nav_col.iloc[0]:>12,.0f}\n"
                equity_text += f"Ending NAV:    ${nav_col.iloc[-1]:>12,.0f}\n"
                total_ret = ((nav_col.iloc[-1] / nav_col.iloc[0]) - 1) * 100 if nav_col.iloc[0] > 0 else 0
                equity_text += f"Total Return:  {total_ret:>12.2f}%\n"
        
        self.equity_text.delete('1.0', tk.END)
        self.equity_text.insert('1.0', equity_text)



def main():
    """Main entry point for GUI."""
    root = tk.Tk()
    app = BacktesterGUI(root)
    root.mainloop()


if __name__ == '__main__':
    main()
