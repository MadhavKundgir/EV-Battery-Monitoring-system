import os
import sys
# Add parent directory to path so src package is resolvable
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import joblib
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from src.logger import setup_logger

def train_soh_prediction_model(data_filepath: str, model_save_path: str) -> None:
    """
    Loads battery data, extracts features, trains a RandomForestRegressor model
    to predict State of Health (SOH), and saves the serialized model.
    """
    logger = setup_logger("ModelTraining")
    logger.info("Initializing SOH Prediction Model Training...")
    
    if not os.path.exists(data_filepath):
        logger.error(f"Training data not found at: {data_filepath}")
        raise FileNotFoundError(f"Training data not found at {data_filepath}")
        
    try:
        # Load dataset
        df = pd.read_csv(data_filepath)
        logger.info(f"Loaded {len(df)} training telemetry rows.")
        
        # Features and target
        # Features: voltage, current, temperature, charge_cycles
        # Target: soh
        feature_cols = ["voltage", "current", "temperature", "charge_cycles"]
        target_col = "soh"
        
        # Verify columns exist
        missing = [c for c in feature_cols + [target_col] if c not in df.columns]
        if missing:
            logger.error(f"Missing required columns for model training: {missing}")
            raise ValueError(f"Missing columns: {missing}")
            
        X = df[feature_cols]
        y = df[target_col]
        
        # Split into training and testing sets
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        logger.info(f"Split data into train size {len(X_train)} and test size {len(X_test)}")
        
        # Initialize model
        # Using a small number of estimators for fast execution and small size
        model = RandomForestRegressor(n_estimators=30, random_state=42, n_jobs=-1)
        
        # Fit model
        logger.info("Fitting RandomForestRegressor model...")
        model.fit(X_train, y_train)
        
        # Evaluate model
        predictions = model.predict(X_test)
        mae = mean_absolute_error(y_test, predictions)
        r2 = r2_score(y_test, predictions)
        
        logger.info(f"Model Evaluation complete:")
        logger.info(f" -> Mean Absolute Error (MAE): {mae:.6f} SOH%")
        logger.info(f" -> R^2 Score: {r2:.6f}")
        
        # Ensure directories exist
        os.makedirs(os.path.dirname(os.path.abspath(model_save_path)), exist_ok=True)
        
        # Save model
        joblib.dump(model, model_save_path)
        logger.info(f"Successfully saved trained SOH prediction model to: {model_save_path}")
        
    except Exception as e:
        logger.error(f"Error occurred during model training: {e}")
        raise

if __name__ == "__main__":
    data_path = os.path.join("data", "sample_battery_data.csv")
    model_path = os.path.join("src", "models", "soh_model.pkl")
    train_soh_prediction_model(data_path, model_path)
