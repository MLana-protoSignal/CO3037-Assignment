import joblib
import pandas as pd
import numpy as np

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
    features = df[cat_cols + num_cols]
    target = df["result"].astype(int)

    # Export result file
    resampled_df = pd.DataFrame(features, columns=features)
    resampled_df["result"] = target
    resampled_df.to_csv("cropdata_updated_preprocessed.csv", index=False)

if __name__ == '__main__':
    system_preprocessing("cropdata_updated.csv")