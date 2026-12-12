
import pandas as pd
import numpy as np

from pathlib import Path


RAW = Path("data/raw")
INTERIM = Path("data/interim")
REPORTS = Path("reports")

INTERIM.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)


FILES = {
    "hk": RAW / "hk/HK-dataset-final.csv",

    "oyster_train": (
        RAW / "oyster/data_aug_full_rule_50k_train.csv"
    ),

    "oyster_test": (
        RAW / "oyster/data_aug_full_rule_50k_test(1).csv"
    ),

    "cobia_train": (
        RAW / "cobia/data_aug_full_rule_50k_train(1).csv"
    ),

    "cobia_test": (
        RAW / "cobia/data_aug_full_rule_50k_test(2).csv"
    )
}


def clean_column_names(df):

    df = df.copy()

    df.columns = (
        df.columns
        .str.strip()
    )

    return df


def normalize_text_columns(df):

    df = df.copy()

    for col in df.select_dtypes(
        include=["object", "string"]
    ).columns:

        df[col] = df[col].apply(
            lambda x: x.strip()
            if isinstance(x, str)
            else x
        )

    return df


def convert_numeric_columns(df, exclude=None):

    df = df.copy()

    exclude = exclude or []

    for col in df.columns:

        if col in exclude:
            continue

        if df[col].dtype == "object":
            converted = pd.to_numeric(
                df[col],
                errors="coerce"
            )

            # Chỉ chuyển khi dữ liệu thực sự có dạng số
            if converted.notna().sum() > 0:
                df[col] = converted

    return df



def clean_hk(df):

    df = clean_column_names(df)
    df = normalize_text_columns(df)

    df["Dates"] = pd.to_datetime(
        df["Dates"],
        errors="coerce"
    )

    return df


def clean_generic(df):

    df = clean_column_names(df)
    df = normalize_text_columns(df)

    return df


def create_quality_report(df, name):

    report = pd.DataFrame({
        "dtype": df.dtypes.astype(str),
        "missing_count": df.isna().sum(),
        "missing_percent": (
            df.isna().mean() * 100
        ).round(2),
        "unique_count": df.nunique(dropna=True)
    })

    report.to_csv(
        REPORTS / f"{name}_quality.csv"
    )

    print(f"\n===== {name} =====")
    print("Shape:", df.shape)
    print("Duplicates:", df.duplicated().sum())
    print(report.to_string())


def flag_numeric_outliers(df, name):

    df = df.copy()

    numeric_cols = df.select_dtypes(
        include=np.number
    ).columns

    flags = []

    for col in numeric_cols:

        series = df[col].dropna()

        if len(series) < 10:
            continue

        q1 = series.quantile(0.25)
        q3 = series.quantile(0.75)

        iqr = q3 - q1

        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr

        flag_name = f"{col}_outlier"

        df[flag_name] = (
            (df[col] < lower) |
            (df[col] > upper)
        )

        flags.append({
            "feature": col,
            "lower_bound": lower,
            "upper_bound": upper,
            "outlier_count": int(
                df[flag_name].sum()
            )
        })

    pd.DataFrame(flags).to_csv(
        REPORTS / f"{name}_outliers.csv",
        index=False
    )

    return df


def run_cleaning(name, path):

    print("\nProcessing:", name)

    df = pd.read_csv(
        path,
        low_memory=False
    )


    if name == "hk":
        df = clean_hk(df)

    else:
        df = clean_generic(df)

    create_quality_report(df, name)

    # Đánh dấu ngoại lai, không tự động xóa
    df = flag_numeric_outliers(df, name)

    # Kiểm tra duplicate
    duplicate_count = int(
        df.duplicated().sum()
    )

    print("Duplicate rows:", duplicate_count)

    # Lưu dữ liệu đã chuẩn hóa
    output = INTERIM / f"{name}_clean.csv"

    df.to_csv(
        output,
        index=False
    )

    print("Saved:", output)


if __name__ == "__main__":

    for name, path in FILES.items():

        if not path.exists():
            print("File not found:", path)
            continue

        try:
            run_cleaning(name, path)

        except Exception as error:
            print(
                f"Error processing {name}:",
                error
            )

    print("\nAll datasets processed!")
