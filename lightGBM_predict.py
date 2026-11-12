import os
import joblib
import pandas as pd
import numpy as np

def lightGBM_predict (
    crop_ID="Wheat",
    soil_type="Black Soil",
    Seedling_Stage="Germination",
    MOI=30,
    temp=32,
    humidity=60
):
    # Check file python pickle of the model
    model_file = "lightGBM_model.pkl"
    if not os.path.exists(model_file):
        print(f"Error: {model_file} is not found. Please run lightGBM_train.py!")
        exit(1)

    # Load model from lightGBM_model.pkl
    model = joblib.load(model_file)

    # Make DataFrame of input data before prediction
    data_input = pd.DataFrame([{
        "crop ID": crop_ID,
        "soil_type": soil_type,
        "Seedling Stage": Seedling_Stage,
        "MOI": MOI,
        "temp": temp,
        "humidity": humidity
    }])

    # Prediction and export to probability array (index=0 for result=0 and index=1 for result=1)
    probability = model.predict_proba(data_input)[0][1]

    return probability

if __name__ == '__main__':
    lightGBM_predict()