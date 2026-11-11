import joblib
import pandas as pd
import numpy as np
from lightgbm import LGBMClassifier

def lightGBM_declare (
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
    n_jobs=1,
    importance_type='split'
    ):

    model = LGBMClassifier(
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
        n_jobs=n_jobs,
        importance_type=importance_type
    )

    return model

def lightGBM_train (model=lightGBM_declare(), path="cropdata_updated_preprocessed.csv"):
    df_train = pd.read_csv(path)
    features = df_train.drop(columns="result")
    target = df_train["result"]

    model.fit(X=features, y=target)

    model_name = input("Enter filename to save the model (default = 'lightGBM_model.pkl'): ").strip()
    if not model_name:
        save_name = 'light_GBM_model.pkl'
    else:
        # Automatically add the .pkl if the user does not enter it
        save_name = model_name if model_name.endswith('.pkl') else f"{model_name}.pkl"

    # 5. Save model
    joblib.dump(model, save_name)
    print(f"-> Model successfully saved to '{save_name}'!")

    return model

if __name__ == '__main__':
    lightGBM_declare()
    lightGBM_train()