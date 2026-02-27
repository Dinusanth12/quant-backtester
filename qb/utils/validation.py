"""
Input validation utilities.
"""

from typing import Any, List, Dict, Optional
import pandas as pd


class ValidationError(Exception):
    """Raised when validation fails."""
    pass


def validate_tickers(tickers: Any) -> List[str]:
    """Validate and normalize ticker list.
    
    Args:
        tickers: List of ticker strings or comma-separated string.
        
    Returns:
        List of uppercase ticker strings.
        
    Raises:
        ValidationError: If tickers are invalid.
    """
    if isinstance(tickers, str):
        tickers = [t.strip().upper() for t in tickers.split(",")]
    elif isinstance(tickers, list):
        tickers = [str(t).strip().upper() for t in tickers]
    else:
        raise ValidationError(f"Tickers must be string or list, got {type(tickers)}")
    
    if not tickers or any(not t for t in tickers):
        raise ValidationError("Tickers list cannot be empty or contain empty strings")
    
    return tickers


def validate_date_range(
    start_date: Optional[pd.Timestamp],
    end_date: Optional[pd.Timestamp],
) -> tuple[Optional[pd.Timestamp], Optional[pd.Timestamp]]:
    """Validate and normalize date range.
    
    Args:
        start_date: Start date (None = earliest available).
        end_date: End date (None = latest available).
        
    Returns:
        Tuple of (start_date, end_date).
        
    Raises:
        ValidationError: If dates are invalid.
    """
    if start_date is not None and not isinstance(start_date, pd.Timestamp):
        try:
            start_date = pd.Timestamp(start_date)
        except Exception as e:
            raise ValidationError(f"Invalid start_date: {e}")
    
    if end_date is not None and not isinstance(end_date, pd.Timestamp):
        try:
            end_date = pd.Timestamp(end_date)
        except Exception as e:
            raise ValidationError(f"Invalid end_date: {e}")
    
    if start_date is not None and end_date is not None:
        if start_date >= end_date:
            raise ValidationError(f"start_date ({start_date}) >= end_date ({end_date})")
    
    return start_date, end_date


def validate_positive(value: Any, name: str, allow_zero: bool = False) -> float:
    """Validate that a value is positive.
    
    Args:
        value: Value to validate.
        name: Name of the value (for error messages).
        allow_zero: Whether to allow zero.
        
    Returns:
        The validated value as float.
        
    Raises:
        ValidationError: If value is invalid.
    """
    try:
        val = float(value)
    except (TypeError, ValueError) as e:
        raise ValidationError(f"{name} must be numeric, got {value}") from e
    
    if allow_zero:
        if val < 0:
            raise ValidationError(f"{name} must be >= 0, got {val}")
    else:
        if val <= 0:
            raise ValidationError(f"{name} must be > 0, got {val}")
    
    return val


def validate_probability(value: Any, name: str) -> float:
    """Validate that a value is a valid probability [0, 1].
    
    Args:
        value: Value to validate.
        name: Name of the value.
        
    Returns:
        The validated value as float.
        
    Raises:
        ValidationError: If value is not in [0, 1].
    """
    try:
        val = float(value)
    except (TypeError, ValueError) as e:
        raise ValidationError(f"{name} must be numeric, got {value}") from e
    
    if not (0 <= val <= 1):
        raise ValidationError(f"{name} must be in [0, 1], got {val}")
    
    return val


def validate_config_dict(
    config: Any,
    required_keys: List[str],
    name: str = "config",
) -> Dict[str, Any]:
    """Validate that a config dict has required keys.
    
    Args:
        config: Dictionary to validate.
        required_keys: List of required keys.
        name: Name of config (for error messages).
        
    Returns:
        The validated config dict.
        
    Raises:
        ValidationError: If config is invalid.
    """
    if not isinstance(config, dict):
        raise ValidationError(f"{name} must be a dict, got {type(config)}")
    
    missing = [k for k in required_keys if k not in config]
    if missing:
        raise ValidationError(f"{name} missing required keys: {missing}")
    
    return config
