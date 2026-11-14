import os
import joblib
import pandas as pd
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder

def lightGBM_predict (
    crop_ID="Wheat",
    soil_type="Black Soil",
    Seedling_Stage="Germination",
    MOI=30,
    temp=32,
    humidity=60
):
    # Check python pickle files
    preprocessor_file = "preprocessor.pkl"
    model_file = "lightGBM_model.pkl"
    if not os.path.exists(preprocessor_file):
        print(f"Error: {preprocessor_file} is not found. Please run preprocessing.py!")
        exit(1)
    if not os.path.exists(model_file):
        print(f"Error: {model_file} is not found. Please run lightGBM_train.py!")
        exit(1)

    # Load preprocessor, feature names and model from python pickle files
    preprocessor = joblib.load(preprocessor_file)['preprocessor']
    feature_names = joblib.load(preprocessor_file)['feature_names']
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
    categorical_data_input = preprocessor.transform(data_input)
    feature_names = preprocessor.get_feature_names_out()
    data_predict = pd.DataFrame(
        categorical_data_input.toarray()
            if hasattr(categorical_data_input, "toarray")
            else categorical_data_input,
        columns=feature_names
    )

    # Prediction and export to probability array (index=0 for result=0 and index=1 for result=1)
    probability = model.predict_proba(data_predict)[0]

    return probability

if __name__ == '__main__':
    # Only for testing, not use this
    pro = lightGBM_predict(
        crop_ID="Chilli",
        soil_type="Clay Soil",
        Seedling_Stage="Flowering",
        MOI=80,
        temp=25,
        humidity=90
    )
    print(f"(0_1): {pro[0]*100:.5f}%")
    print(f"(1_1): {pro[1]*100:.5f}%")
    pro = lightGBM_predict(
        crop_ID="Carrot",
        soil_type="Sandy Soil",
        Seedling_Stage="Vegetative Growth / Root or Tuber Development",
        MOI=60,
        temp=36,
        humidity=70
    )
    print(f"(0_2): {pro[0]*100:.5f}%")
    print(f"(1_2): {pro[1]*100:.5f}%")