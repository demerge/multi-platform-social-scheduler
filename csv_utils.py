import pandas as pd
import os

REQUIRED_COLUMNS = ["platform", "datetime", "caption", "image_path", "status"]


def load_posts(csv_file):
    """Load the posts CSV, adding any missing columns so older CSVs still work."""
    if not os.path.exists(csv_file):
        raise FileNotFoundError(f"CSV file not found: {csv_file}")

    df = pd.read_csv(csv_file, dtype=str, keep_default_na=False)

    for col in REQUIRED_COLUMNS:
        if col not in df.columns:
            df[col] = ""

    # Normalize blanks
    df["status"] = df["status"].replace("", "pending")
    df["platform"] = df["platform"].str.strip().str.lower()

    return df


def save_posts(df, csv_file):
    """Persist status changes back to the same CSV so re-runs don't repost."""
    df.to_csv(csv_file, index=False)


def mark_status(df, csv_file, index, status, save=True):
    df.at[index, "status"] = status
    if save:
        save_posts(df, csv_file)
