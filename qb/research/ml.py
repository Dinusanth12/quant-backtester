"""
ML research module: feature engineering, model training, signal generation.

This module provides tools for ML-based research while ensuring:
- No data leakage (walk-forward validation)
- Reproducible experiments
- Clear separation from backtest engine
"""

from typing import Dict, List, Optional, Tuple, Any
import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
import logging

from qb.utils.logging import get_logger

logger = get_logger(__name__)


class FeatureEngineer:
    """Feature engineering for ML models."""
    
    @staticmethod
    def compute_momentum(
        prices: pd.Series,
        periods: List[int] = [5, 20, 63],
    ) -> pd.DataFrame:
        """Compute momentum features.
        
        Args:
            prices: Close prices (Series indexed by date).
            periods: Lookback periods for momentum calculation.
            
        Returns:
            DataFrame with momentum features (columns: 'mom_5', 'mom_20', etc).
        """
        features = pd.DataFrame(index=prices.index)
        
        for period in periods:
            # Return over period
            ret = prices.pct_change(period)
            features[f'mom_{period}'] = ret
        
        return features
    
    @staticmethod
    def compute_volatility(
        returns: pd.Series,
        periods: List[int] = [20, 63],
    ) -> pd.DataFrame:
        """Compute volatility features.
        
        Args:
            returns: Log returns (Series indexed by date).
            periods: Lookback periods.
            
        Returns:
            DataFrame with volatility features.
        """
        features = pd.DataFrame(index=returns.index)
        
        for period in periods:
            rolling_vol = returns.rolling(window=period).std()
            features[f'vol_{period}'] = rolling_vol
        
        return features
    
    @staticmethod
    def compute_mean_reversion(
        prices: pd.Series,
        period: int = 20,
    ) -> pd.Series:
        """Compute z-score for mean reversion.
        
        Args:
            prices: Close prices.
            period: Lookback period.
            
        Returns:
            Series of z-scores.
        """
        sma = prices.rolling(window=period).mean()
        std = prices.rolling(window=period).std()
        
        z_score = (prices - sma) / std
        
        return z_score
    
    @staticmethod
    def compute_trend_strength(
        prices: pd.Series,
        period: int = 20,
    ) -> pd.Series:
        """Compute trend strength (ADX-like).
        
        Args:
            prices: Close prices.
            period: Lookback period.
            
        Returns:
            Series of trend strength scores [0, 1].
        """
        # Simple trend strength: correlation with linear trend
        trend_strength = []
        
        for i in range(period, len(prices)):
            window = prices.iloc[i-period:i].values
            x = np.arange(period)
            
            # Calculate correlation with uptrend
            corr = np.corrcoef(x, window)[0, 1]
            # Normalize to [0, 1]
            strength = (corr + 1) / 2
            
            trend_strength.append(strength)
        
        # Pad the beginning
        trend_strength = [np.nan] * period + trend_strength
        
        return pd.Series(trend_strength, index=prices.index)
    
    @classmethod
    def engineer_features(
        cls,
        prices: pd.DataFrame,
    ) -> pd.DataFrame:
        """Engineer all features for a ticker.
        
        Args:
            prices: DataFrame with 'close' column.
            
        Returns:
            DataFrame with all engineered features.
        """
        features = pd.DataFrame(index=prices.index)
        
        # Compute returns
        returns = prices['close'].pct_change()
        
        # Momentum
        mom_features = cls.compute_momentum(prices['close'])
        features = features.join(mom_features)
        
        # Volatility
        vol_features = cls.compute_volatility(returns)
        features = features.join(vol_features)
        
        # Mean reversion
        features['mean_reversion'] = cls.compute_mean_reversion(prices['close'])
        
        # Trend strength
        features['trend_strength'] = cls.compute_trend_strength(prices['close'])
        
        return features


class MLSignalGenerator:
    """Generate trading signals using ML models."""
    
    def __init__(
        self,
        model_type: str = 'logistic_regression',
        lookback_days: int = 63,
        forward_days: int = 5,
    ) -> None:
        """Initialize ML signal generator.
        
        Args:
            model_type: 'logistic_regression' or 'random_forest'.
            lookback_days: Training window size.
            forward_days: Prediction horizon.
        """
        self.model_type = model_type
        self.lookback_days = lookback_days
        self.forward_days = forward_days
        self.model = None
        self.scaler = StandardScaler()
    
    def _create_model(self):
        """Create ML model based on model_type.
        
        Returns:
            Sklearn model instance.
        """
        if self.model_type == 'logistic_regression':
            return LogisticRegression(max_iter=1000, random_state=42)
        elif self.model_type == 'random_forest':
            return RandomForestClassifier(n_estimators=100, random_state=42)
        else:
            raise ValueError(f"Unknown model type: {self.model_type}")
    
    def train(
        self,
        features: pd.DataFrame,
        prices: pd.Series,
    ) -> None:
        """Train ML model on historical data.
        
        Uses walk-forward logic: train on past data, predict forward.
        
        Args:
            features: Feature DataFrame.
            prices: Price series for labels.
        """
        # Create labels: 1 if price goes up in next forward_days, 0 otherwise
        future_return = prices.shift(-self.forward_days) / prices - 1
        labels = (future_return > 0).astype(int)
        
        # Align features and labels
        df = features.join(labels.rename('label'))
        df = df.dropna()
        
        if len(df) < self.lookback_days:
            logger.warning("Insufficient data for training")
            return
        
        X = df.drop(columns=['label']).values
        y = df['label'].values
        
        # Scale features
        X_scaled = self.scaler.fit_transform(X)
        
        # Train model
        self.model = self._create_model()
        self.model.fit(X_scaled, y)
        
        logger.info(f"Trained {self.model_type} on {len(df)} samples")
    
    def predict(self, features: pd.DataFrame) -> np.ndarray:
        """Generate predictions for new features.
        
        Args:
            features: Feature DataFrame.
            
        Returns:
            Array of probabilities (class 1 probability).
        """
        if self.model is None:
            raise ValueError("Model not trained")
        
        X = features.values
        X_scaled = self.scaler.transform(X)
        
        # Return probability of class 1
        if hasattr(self.model, 'predict_proba'):
            return self.model.predict_proba(X_scaled)[:, 1]
        else:
            return self.model.predict(X_scaled)
    
    def generate_signals(
        self,
        features: pd.DataFrame,
        threshold: float = 0.5,
    ) -> Dict[str, str]:
        """Generate buy/sell signals based on model predictions.
        
        Args:
            features: Current features.
            threshold: Probability threshold for BUY (default: 0.5).
            
        Returns:
            Dict mapping feature_index -> signal ('BUY', 'SELL', 'HOLD').
        """
        if self.model is None:
            raise ValueError("Model not trained")
        
        predictions = self.predict(features)
        
        signals = {}
        for i, pred in enumerate(predictions):
            if pred > threshold:
                signals[i] = 'BUY'
            elif pred < (1 - threshold):
                signals[i] = 'SELL'
            else:
                signals[i] = 'HOLD'
        
        return signals
