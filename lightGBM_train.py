import joblib
import pandas as pd
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import Pipeline
from lightgbm import LGBMClassifier

def lightGBM_train (
    boosting_type='gbdt',
    num_leaves=31,
    max_depth=-1,
    learning_rate=0.04,
    n_estimators=220,
    subsample_for_bin=200000,
    objective=None,
    class_weight=None,
    min_split_gain=0,
    min_child_weight=1e-3,
    min_child_samples=20,
    subsample=1,
    subsample_freq=0,
    colsample_bytree=1,
    reg_alpha=0,
    reg_lambda=0,
    random_state=42,
    n_jobs=1
    ):

    df = pd.read_csv("ropdata_updated_preprocessed.csv")
    
    # Loại bỏ dữ liệu nhiễu
    df = df[df["result"] != '2']
    
    # Chọn feature và target
    cat_cols = [
        "crop ID",
        "soil_type",
        "Seedling Stage"
    ]
    num_cols = [
        "MOI",
        "temp",
        "humidity"
    ]
    features = df[cat_cols + num_cols]
    target = df["result"].astype(int)
    
    preprocessor = ColumnTransformer([
        (
            "categorical",
            OneHotEncoder(handle_unknown="ignore"),
            cat_cols
        ),
        (
            "numerical",
            "passthrough",
            num_cols
        )
    ])

    model = Pipeline([
        ("preprocessor", preprocessor),

        ("classifier", LGBMClassifier(
            boosting_type=boosting_type,
            num_leaves=num_leaves,
            max_depth=max_depth,
            learning_rate=learning_rate,
            n_estimators=n_estimators,
            subsample_for_bin=subsample_for_bin,
            objective=objective,
            class_weight=class_weight,
            min_split_gain=min_split_gain,
            min_child_weight=min_child_weight,
            min_child_samples=min_child_samples,
            subsample=subsample,
            subsample_freq=subsample_freq,
            colsample_bytree=colsample_bytree,
            reg_alpha=reg_alpha,
            reg_lambda=reg_lambda,
            random_state=random_state,
            n_jobs=n_jobs
        ))
    ])

    model.fit(X=features, y=target)

    model_name_input = input("Enter filename to save the model (default = 'lightGBM_model.pkl'): ").strip()
    if not model_name_input:
        save_filename = 'light_GBM_model.pkl'
    else:
        # Automatically add the .pkl if the user does not enter it
        save_filename = model_name_input if model_name_input.endswith('.pkl') else f"{model_name_input}.pkl"

    # 5. Save model
    joblib.dump(model, save_filename)
    print(f"-> Model successfully saved to '{save_filename}'!")

if __name__ == '__main__':
    lightGBM_train()