import pandas as pd
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from scipy.sparse import issparse

def system_preprocessing(path):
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

    # Fit and transform all data in feature
    X_processed = preprocessor.fit_transform(features)
    feature_names = preprocessor.get_feature_names_out()
    feature_names = (
        pd.Index(feature_names)
        .str.strip()
        .str.replace(r"\s+", "_", regex=True)
    )

    # 8. Chuyển về dạng DataFrame
    if issparse(X_processed):
        X_processed = X_processed.toarray()

    processed_df = pd.DataFrame(X_processed, columns=feature_names, index=df.index)
    processed_df["result"] = target
    processed_df.to_csv("cropdata_updated_preprocessed.csv", index=False)

if __name__ == '__main__':
    system_preprocessing("cropdata_updated.csv")