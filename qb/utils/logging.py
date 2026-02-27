"""
Logging utilities for structured logging throughout the framework.
"""

import logging
import logging.handlers
from typing import Optional
from pathlib import Path


def setup_logging(
    log_dir: Optional[str] = None,
    level: str = "INFO",
    name: str = "quant_backtester",
) -> logging.Logger:
    """Set up structured logging for the backtester.
    
    Args:
        log_dir: Directory for log files. If None, logs only to console.
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        name: Logger name.
        
    Returns:
        Configured logger instance.
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper()))
    
    # Remove existing handlers to avoid duplicates
    logger.handlers.clear()
    
    # Formatter
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    
    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    # File handler (if log_dir provided)
    if log_dir:
        log_path = Path(log_dir)
        log_path.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.handlers.RotatingFileHandler(
            log_path / f"{name}.log",
            maxBytes=10 * 1024 * 1024,  # 10 MB
            backupCount=5,
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    
    return logger


def get_logger(name: str) -> logging.Logger:
    """Get a logger by name.
    
    Args:
        name: Logger name (typically __name__ from calling module).
        
    Returns:
        Logger instance.
    """
    return logging.getLogger(f"quant_backtester.{name}")
