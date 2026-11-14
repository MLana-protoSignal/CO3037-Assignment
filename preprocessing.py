import joblib
import pandas as pd
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from scipy.sparse import issparse

def system_preprocessing(path="cropdata_updated.csv"):
    # Read data from file *.csv
    df = pd.read_csv(path)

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

    # Preprocessing classification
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

    # Fit and transform all data in features
    features_processed = preprocessor.fit_transform(features)
    categorical_feature_names = preprocessor.get_feature_names_out()
    categorical_feature_names = (
        pd.Index(categorical_feature_names)
        .str.strip()
        .str.replace(r"\s+", "_", regex=True)
    )

    # Save preprocessed data to file .csv
    if issparse(features_processed):
        features_processed = features_processed.toarray()

    processed_df = pd.DataFrame(features_processed, columns=categorical_feature_names, index=df.index)
    processed_df["result"] = target
    processed_df.to_csv("cropdata_updated_preprocessed.csv", index=False)

    # Save step and categorical_feature_names to python pickle file
    joblib.dump({
        'preprocessor': preprocessor,
        'feature_names': categorical_feature_names
    }, 'preprocessor.pkl')

if __name__ == '__main__':
    system_preprocessing()