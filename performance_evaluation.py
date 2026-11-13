from lightGBM_train import lightGBM_declare
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.model_selection import StratifiedKFold, cross_validate
from sklearn.metrics import make_scorer, accuracy_score, precision_score, recall_score, f1_score

# k-fold testing to compare 2 models with input parameters
def model_evaluation(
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

    print(f"----------------------------------------------------------------------------------------------")
    print(f"random_state = 42")
    print(f"boosting_type = {boosting_type}")
    print(f"num_leaves = {num_leaves}")
    print(f"max_depth = {max_depth}")
    print(f"learning_rate = {learning_rate}")
    print(f"n_estimators = {n_estimators}")
    print(f"subsample_for_bin = {subsample_for_bin}")
    print(f"objective = {objective}")
    print(f"class_weight = {class_weight}")
    print(f"min_split_gain = {min_split_gain}")
    print(f"min_child_weight = {min_child_weight}")
    print(f"min_child_samples = {min_child_samples}")
    print(f"subsample = {subsample}")
    print(f"subsample_freq = {subsample_freq}")
    print(f"colsample_bytree = {colsample_bytree}")
    print(f"reg_alpha = {reg_alpha}")
    print(f"reg_lambda = {reg_lambda}")
    print(f"importance_type = {importance_type}")
    print(f"force_col_wise = {force_col_wise}")
    
    # k-Fold divide
    # Classify features and target
    df = pd.read_csv("cropdata_updated.csv")
    features = df.drop(columns="result")
    target = df["result"]
    # Remove noise of dataset in column "result" (Only 0 and 1 in this column)
    df = df[df["result"].isin([0, 1])].copy()

    # Classify features and target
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
    feature_names = cat_cols + num_cols
    features = df[feature_names]
    target = df["result"].astype(int)
    preprocessor = ColumnTransformer(
        transformers=[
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
        ]
    )

    # Divide to k fold before evaluating
    k_fold_divide = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    # Start Performance evaluating
    # Define metrics to use in evaluation
    scoring_metrics =  {
        'accuracy': make_scorer(
            accuracy_score
        ),

        'precision': make_scorer(
            precision_score,
            pos_label=1,
            zero_division=0
        ),

        'recall': make_scorer(
            recall_score,
            pos_label=1,
            zero_division=0
        ),

        'f1': make_scorer(
            f1_score,
            pos_label=1,
            zero_division=0
        )
    }
    # Declare model and evaluate performance
    model = lightGBM_declare(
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
        importance_type=importance_type,
        force_col_wise=force_col_wise,
        verbosity=verbosity
    )
    pipe = Pipeline([
        ("preprocessor", preprocessor),
        ("classifier", model)
    ])
    result = cross_validate(estimator=pipe,X=features,y=target,cv=k_fold_divide,scoring=scoring_metrics,n_jobs=1)

    # Change result data to DataFrame
    PE_result = pd.DataFrame({
        'Metrics   |': [
            'Accuracy Mean   |',
            'Accuracy Variance   |',
            'Precision Mean   |', 
            'Precision Variance   |', 
            'Recall Mean   |', 
            'Recall Variance   |', 
            'F1-Score Mean   |', 
            'F1-Score Variance   |',
            'Training time Mean   |', 
            'Training time Variance   |',
            'Prediction time Mean   |', 
            'Prediction time Variance   |'
        ],
        'Result (lightGBM)': [
            result['test_accuracy'].mean(),
            result['test_accuracy'].var(),
            result['test_precision'].mean(),
            result['test_precision'].var(),
            result['test_recall'].mean(),
            result['test_recall'].var(),
            result['test_f1'].mean(),
            result['test_f1'].var(),
            result['fit_time'].mean(),
            result['fit_time'].var(),
            result['score_time'].mean(),
            result['score_time'].var()
        ]
    })
    PE_result["Result (lightGBM)"] = PE_result["Result (lightGBM)"].map("{:.6f}".format)
    print(PE_result.to_string(index=False))
    print(f"----------------------------------------------------------------------------------------------")
    # Finish Performance evaluating 

if __name__ == "__main__":
    print("\nPlease choose your boosting_type:")
    print("  1. Gradient Boosting Decision Tree")
    print("  2. Dropouts meet Multiple Additive Regression Trees")
    print("  3. Random Forest")
    inputChoice = input("Enter your choice (1/2/3, default = 1): ").strip()
    if inputChoice == '2':
        boosting_type = 'dart'
    elif inputChoice == '3':
        boosting_type = 'rf'
    else:
        boosting_type = 'gbdt'

    inputChoice = str(input("\nEnter your num_leaves (unsigned integer, enter for default = 31): ")).strip()
    try:
        val = int(inputChoice)
        if val > 0:
            num_leaves = int(inputChoice)
        else:
            num_leaves = 31
    except ValueError:
        num_leaves = 31

    inputChoice = str(input("\nEnter your max_depth (integer, enter for default = -1): ")).strip()
    try:
        val = int(inputChoice)
        if val > 0:
            max_depth = int(inputChoice)
        else:
            max_depth = -1
    except ValueError:
        max_depth = -1

    inputChoice = str(input("\nEnter your learning_rate (unsigned float, enter for default = 0.1): ")).strip()
    try:
        val = float(inputChoice)
        if val >= 0.0:
            learning_rate = float(inputChoice)
        else:
            learning_rate = 0.1
    except ValueError:
        learning_rate = 0.1

    inputChoice = str(input("\nEnter your n_estimators (unsigned integer, enter for default = 100): ")).strip()
    try:
        val = int(inputChoice)
        if val >= 0:
            n_estimators = int(inputChoice)
        else:
            n_estimators = 100
    except ValueError:
        n_estimators = 100

    inputChoice = str(input("\nEnter your subsample_for_bin (unsigned integer, enter for default = 200000): ")).strip()
    try:
        val = int(inputChoice)
        if val >= 0:
            subsample_for_bin = int(inputChoice)
        else:
            subsample_for_bin = 200000
    except ValueError:
        subsample_for_bin = 200000
    
    print("\nPlease choose your class_weight:")
    print("  1. None")
    print("  2. balanced")
    inputChoice = input("Enter your choice (1/2, default = 1): ").strip()
    if inputChoice == '2':
        class_weight = 'balanced'
    else:
        class_weight = None

    inputChoice = str(input("\nEnter your min_split_gain (unsigned float, enter for default = 0.0): ")).strip()
    try:
        val = float(inputChoice)
        if val >= 0.0:
            min_split_gain = float(inputChoice)
        else:
            min_split_gain = 0.0
    except ValueError:
        min_split_gain = 0.0

    inputChoice = str(input("\nEnter your min_child_weight (unsigned float, enter for default = 1e-3): ")).strip()
    try:
        val = float(inputChoice)
        if val >= 0.0:
            min_child_weight = float(inputChoice)
        else:
            min_child_weight = 1e-3
    except ValueError:
        min_child_weight = 1e-3

    inputChoice = str(input("\nEnter your min_child_samples (unsigned integer, enter for default = 20): ")).strip()
    try:
        val = int(inputChoice)
        if val >= 0:
            min_child_samples = int(inputChoice)
        else:
            min_child_samples = 20
    except ValueError:
        min_child_samples = 20

    inputChoice = str(input("\nEnter your subsample (unsigned float, enter for default = 1.0): ")).strip()
    try:
        val = float(inputChoice)
        if val >= 0.0:
            subsample = float(inputChoice)
        else:
            subsample = 1.0
    except ValueError:
        subsample = 1.0

    inputChoice = str(input("\nEnter your subsample_freq (unsigned integer, enter for default = 0): ")).strip()
    try:
        val = int(inputChoice)
        if val > 0:
            subsample_freq = int(inputChoice)
        else:
            subsample_freq = 0
    except ValueError:
        subsample_freq = 0

    inputChoice = str(input("\nEnter your colsample_bytree (unsigned float, enter for default = 1.0): ")).strip()
    try:
        val = float(inputChoice)
        if val >= 0.0:
            colsample_bytree = float(inputChoice)
        else:
            colsample_bytree = 1.0
    except ValueError:
        colsample_bytree = 1.0

    inputChoice = str(input("\nEnter your reg_alpha (unsigned float, enter for default = 0.0): ")).strip()
    try:
        val = float(inputChoice)
        if val >= 0.0:
            reg_alpha = float(inputChoice)
        else:
            reg_alpha = 0.0
    except ValueError:
        reg_alpha = 0.0

    inputChoice = str(input("\nEnter your reg_lambda (unsigned float, enter for default = 0.0): ")).strip()
    try:
        val = float(inputChoice)
        if val >= 0.0:
            reg_lambda = float(inputChoice)
        else:
            reg_lambda = 0.0
    except ValueError:
        reg_lambda = 0.0

    print("\nPlease choose your importance_type:")
    print("  1. split")
    print("  2. gain")
    inputChoice = input("Enter your choice (1/2, default = 1): ").strip()
    if inputChoice == '2':
        importance_type = 'gain'
    else:
        importance_type = 'split'

    print("\nPlease choose your boosting_type:")
    print("  1. Gradient Boosting Decision Tree")
    print("  2. Dropouts meet Multiple Additive Regression Trees")
    print("  3. Random Forest")
    inputChoice = input("Enter your choice (1/2/3, default = 1): ").strip()
    if inputChoice == '2':
        boosting_type = 'dart'
    elif inputChoice == '3':
        boosting_type = 'rf'
    else:
        boosting_type = 'gbdt'

    print("\nPlease choose your force_col_wise:")
    print("  1. False")
    print("  2. True")
    inputChoice = input("Enter your choice (1/2, default = 1): ").strip()
    if inputChoice == '2':
        force_col_wise = True
    else:
        force_col_wise = False

    model_evaluation(
        boosting_type=boosting_type,
        num_leaves=num_leaves,
        max_depth=max_depth,
        learning_rate=learning_rate,
        n_estimators=n_estimators,
        subsample_for_bin=subsample_for_bin,
        class_weight=class_weight,
        min_split_gain=min_split_gain,
        min_child_weight=min_child_weight,
        min_child_samples=min_child_samples,
        subsample=subsample,
        subsample_freq=subsample_freq,
        colsample_bytree=colsample_bytree,
        reg_alpha=reg_alpha,
        reg_lambda=reg_lambda,
        importance_type=importance_type,
        force_col_wise=force_col_wise,
        verbosity=1
    )