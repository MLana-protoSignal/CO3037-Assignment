import joblib
import pandas as pd
import numpy as np
from lightgbm import LGBMClassifier

def lightGBM_declare (
    boosting_type='gbdt',
    num_leaves=31,
    max_depth=-1,
    learning_rate=0.1,
    n_estimators=100,
    subsample_for_bin=200000,
    objective=None,
    class_weight=None,
    min_split_gain=0.0,
    min_child_weight=0.001,
    min_child_samples=20,
    subsample=1.0,
    subsample_freq=0,
    colsample_bytree=1.0,
    reg_alpha=0.0,
    reg_lambda=0.0,
    importance_type='split',
    force_col_wise=False,
    verbosity=-1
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
        random_state=42,
        n_jobs=1,
        importance_type=importance_type,
        force_col_wise=force_col_wise,
        verbosity=verbosity
    )

    return model

def lightGBM_train (model=lightGBM_declare(), path="cropdata_updated_preprocessed.csv"):
    # Read preprocessed data and classify columns
    df_train = pd.read_csv(path)
    features = df_train.drop(columns="result")
    target = df_train["result"]

    # Fit model
    model.fit(X=features, y=target)

    # Save model
    joblib.dump(model, "lightGBM_model.pkl")

    return model

if __name__ == '__main__':
    model = lightGBM_declare(
        boosting_type='gbdt',
        num_leaves=10,
        max_depth=8,
        learning_rate=0.03,
        n_estimators=300,
        subsample_for_bin=200000,
        objective=None,
        class_weight=None,
        min_split_gain=0.0,
        min_child_weight=0.001,
        min_child_samples=30,
        subsample=0.9,
        subsample_freq=1,
        colsample_bytree=0.8,
        reg_alpha=0.1,
        reg_lambda=1.0,
        importance_type='gain',
        force_col_wise=True,
        verbosity=-1
    )
    lightGBM_train(model=model)