import joblib
import pandas as pd
import numpy as np

def system_preprocessing(path):
    df = pd.read_csv(path)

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

    # Export result file
    resampled_df = pd.DataFrame(features, columns=features)
    resampled_df["result"] = target
    resampled_df.to_csv("cropdata_updated_preprocessed.csv", index=False)
    print("-> Saved preprocessed data in cropdata_updated_preprocessed.csv")

    joblib.dump({
        'feature_names': features
    }, 'preprocessing.pkl')

if __name__ == '__main__':
    system_preprocessing("cropdata_updated.csv")