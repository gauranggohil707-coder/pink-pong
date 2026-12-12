"""Feature engineering, leak-free customer-history transformer, and sklearn preprocessors."""

from __future__ import annotations

from bisect import insort
from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from src.config import LEAKAGE_AND_ID_COLS
from src.data_prep import clean_dataframe

NUMERIC_FEATURES: list[str] = [
    "terms_days",
    "posting_to_due_days",
    "doc_create_to_posting_days",
    "doc_create_to_due_days",
    "baseline_to_posting_days",
    "due_month",
    "due_dayofweek",
    "due_day",
    "due_quarter",
    "due_is_month_end",
    "posting_month",
    "posting_dayofweek",
    "posting_is_month_end",
    "log_total_open_amount",
    "total_open_amount",
    "business_year",
    # Leakage-safe customer history features
    "cust_hist_count",
    "cust_hist_mean_delay",
    "cust_hist_smoothed_mean",
    "cust_hist_median_delay",
    "cust_hist_std_delay",
    "cust_hist_late_rate",
]

CATEGORICAL_FEATURES: list[str] = [
    "business_code",
    "invoice_currency",
    "cust_payment_terms",
    "document type",
    "customer_group",
    "cust_number",
]


class RawInvoiceCleaner(BaseEstimator, TransformerMixin):
    """Validate and clean raw dataset-schema DataFrames inside a scikit-learn Pipeline."""

    def fit(self, X: pd.DataFrame, y: Any = None) -> "RawInvoiceCleaner":
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        if not isinstance(X, pd.DataFrame):
            X = pd.DataFrame(X)
        cleaned = clean_dataframe(X, compute_target=False)
        drop_cols = [c for c in LEAKAGE_AND_ID_COLS if c in cleaned.columns]
        if drop_cols:
            cleaned = cleaned.drop(columns=drop_cols)
        return cleaned


class InvoiceFeatureEngineer(BaseEstimator, TransformerMixin):
    """Create deterministic date-gap, calendar, amount, and normalized customer features."""

    def fit(self, X: pd.DataFrame, y: Any = None) -> "InvoiceFeatureEngineer":
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        df = X.copy()

        df["terms_days"] = (df["due_in_date"] - df["baseline_create_date"]).dt.days.astype(float)
        df["posting_to_due_days"] = (df["due_in_date"] - df["posting_date"]).dt.days.astype(float)
        df["doc_create_to_posting_days"] = (
            df["posting_date"] - df["document_create_date"]
        ).dt.days.astype(float)
        df["doc_create_to_due_days"] = (
            df["due_in_date"] - df["document_create_date"]
        ).dt.days.astype(float)
        df["baseline_to_posting_days"] = (
            df["posting_date"] - df["baseline_create_date"]
        ).dt.days.astype(float)

        df["due_month"] = df["due_in_date"].dt.month.astype(float)
        df["due_dayofweek"] = df["due_in_date"].dt.day_of_week.astype(float)
        df["due_day"] = df["due_in_date"].dt.day.astype(float)
        df["due_quarter"] = df["due_in_date"].dt.quarter.astype(float)
        df["due_is_month_end"] = df["due_in_date"].dt.is_month_end.astype(float)

        df["posting_month"] = df["posting_date"].dt.month.astype(float)
        df["posting_dayofweek"] = df["posting_date"].dt.day_of_week.astype(float)
        df["posting_is_month_end"] = df["posting_date"].dt.is_month_end.astype(float)

        df["total_open_amount"] = np.clip(df["total_open_amount"].astype(float), 0.0, None)
        df["log_total_open_amount"] = np.log1p(df["total_open_amount"])
        df["business_year"] = df["business_year"].astype(float)

        # Keep posting_date temporarily for causal expanding window in CustomerHistoryTransformer
        return df


class CustomerHistoryTransformer(BaseEstimator, TransformerMixin):
    """Compute leakage-safe customer delay history statistics.

    During fit_transform(X, y) on training data:
        Uses a strictly causal expanding window grouped by (cust_number, posting_date),
        so an invoice on date `t` only sees targets from invoices of the same customer
        with `posting_date < t`. First-time customers fall back to global train statistics.

    During transform(X) on validation, test, or inference data:
        Looks up statistics learned from the entire training set by `cust_number`,
        falling back to `customer_group` statistics and then global training statistics
        for unseen customers.
    """

    def __init__(self, prior_weight: float = 5.0) -> None:
        self.prior_weight = prior_weight

    def _compute_global_stats(self, y_arr: np.ndarray) -> None:
        self.global_mean_ = float(np.mean(y_arr))
        self.global_median_ = float(np.median(y_arr))
        std_val = float(np.std(y_arr, ddof=1)) if len(y_arr) > 1 else 0.0
        self.global_std_ = std_val
        self.global_late_rate_ = float(np.mean(y_arr > 0))

    def _aggregate_table(self, keys: pd.Series, y_arr: np.ndarray) -> dict[str, dict[str, float]]:
        tmp = pd.DataFrame({"key": keys.values, "y": y_arr})
        tmp["late"] = (tmp["y"] > 0).astype(float)
        grouped = tmp.groupby("key")["y"].agg(["count", "mean", "median", "std"]).reset_index()
        late_rates = tmp.groupby("key")["late"].mean().rename("late_rate").reset_index()
        merged = grouped.merge(late_rates, on="key", how="left")

        table: dict[str, dict[str, float]] = {}
        for row in merged.itertuples(index=False):
            cnt = float(row.count)
            mean_val = float(row.mean)
            smoothed = (cnt * mean_val + self.prior_weight * self.global_mean_) / (
                cnt + self.prior_weight
            )
            std_val = float(row.std) if cnt >= 2 and not np.isnan(row.std) else self.global_std_
            table[str(row.key)] = {
                "count": cnt,
                "mean": mean_val,
                "smoothed_mean": float(smoothed),
                "median": float(row.median),
                "std": std_val,
                "late_rate": float(row.late_rate),
            }
        return table

    def fit(self, X: pd.DataFrame, y: Any) -> "CustomerHistoryTransformer":
        if y is None:
            raise ValueError("CustomerHistoryTransformer.fit requires target y.")
        y_arr = np.asarray(y, dtype=float)
        self._compute_global_stats(y_arr)
        self.customer_stats_ = self._aggregate_table(X["cust_number"], y_arr)
        self.group_stats_ = self._aggregate_table(X["customer_group"], y_arr)
        return self

    def fit_transform(self, X: pd.DataFrame, y: Any = None) -> pd.DataFrame:
        self.fit(X, y)
        y_arr = np.asarray(y, dtype=float)

        n = len(X)
        hist_count = np.zeros(n, dtype=float)
        hist_mean = np.full(n, self.global_mean_, dtype=float)
        hist_smoothed = np.full(n, self.global_mean_, dtype=float)
        hist_median = np.full(n, self.global_median_, dtype=float)
        hist_std = np.full(n, self.global_std_, dtype=float)
        hist_late = np.full(n, self.global_late_rate_, dtype=float)

        work = pd.DataFrame(
            {
                "pos": np.arange(n),
                "cust_number": X["cust_number"].values,
                "posting_date": X["posting_date"].values,
                "y": y_arr,
            }
        ).sort_values(["cust_number", "posting_date", "pos"], kind="mergesort")

        # Strictly causal expanding window per customer across distinct posting_date steps
        for _, cust_df in work.groupby("cust_number", sort=False):
            seen_sorted: list[float] = []
            running_sum = 0.0
            running_sq_sum = 0.0
            running_late = 0

            dates = cust_df["posting_date"].values
            ys = cust_df["y"].values
            positions = cust_df["pos"].values

            start = 0
            m_rows = len(cust_df)
            while start < m_rows:
                cur_date = dates[start]
                end = start + 1
                while end < m_rows and dates[end] == cur_date:
                    end += 1

                cnt = len(seen_sorted)
                if cnt > 0:
                    mean_v = running_sum / cnt
                    smoothed_v = (cnt * mean_v + self.prior_weight * self.global_mean_) / (
                        cnt + self.prior_weight
                    )
                    mid = cnt // 2
                    if cnt % 2 == 1:
                        med_v = seen_sorted[mid]
                    else:
                        med_v = 0.5 * (seen_sorted[mid - 1] + seen_sorted[mid])

                    if cnt >= 2:
                        var_v = max(0.0, (running_sq_sum - (running_sum * running_sum) / cnt) / (cnt - 1))
                        std_v = float(np.sqrt(var_v))
                    else:
                        std_v = self.global_std_
                    late_v = running_late / cnt

                    batch_pos = positions[start:end]
                    hist_count[batch_pos] = float(cnt)
                    hist_mean[batch_pos] = mean_v
                    hist_smoothed[batch_pos] = smoothed_v
                    hist_median[batch_pos] = med_v
                    hist_std[batch_pos] = std_v
                    hist_late[batch_pos] = late_v

                for val in ys[start:end]:
                    fval = float(val)
                    insort(seen_sorted, fval)
                    running_sum += fval
                    running_sq_sum += fval * fval
                    if fval > 0:
                        running_late += 1

                start = end

        out = X.copy()
        out["cust_hist_count"] = hist_count
        out["cust_hist_mean_delay"] = hist_mean
        out["cust_hist_smoothed_mean"] = hist_smoothed
        out["cust_hist_median_delay"] = hist_median
        out["cust_hist_std_delay"] = hist_std
        out["cust_hist_late_rate"] = hist_late
        return self._select_model_columns(out)

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        n = len(X)
        hist_count = np.zeros(n, dtype=float)
        hist_mean = np.full(n, self.global_mean_, dtype=float)
        hist_smoothed = np.full(n, self.global_mean_, dtype=float)
        hist_median = np.full(n, self.global_median_, dtype=float)
        hist_std = np.full(n, self.global_std_, dtype=float)
        hist_late = np.full(n, self.global_late_rate_, dtype=float)

        cust_keys = X["cust_number"].astype(str).tolist()
        group_keys = X["customer_group"].astype(str).tolist()

        for i, (ckey, gkey) in enumerate(zip(cust_keys, group_keys)):
            stats = self.customer_stats_.get(ckey) or self.group_stats_.get(gkey)
            if stats is not None:
                hist_count[i] = stats["count"] if ckey in self.customer_stats_ else 0.0
                hist_mean[i] = stats["mean"]
                hist_smoothed[i] = stats["smoothed_mean"]
                hist_median[i] = stats["median"]
                hist_std[i] = stats["std"]
                hist_late[i] = stats["late_rate"]

        out = X.copy()
        out["cust_hist_count"] = hist_count
        out["cust_hist_mean_delay"] = hist_mean
        out["cust_hist_smoothed_mean"] = hist_smoothed
        out["cust_hist_median_delay"] = hist_median
        out["cust_hist_std_delay"] = hist_std
        out["cust_hist_late_rate"] = hist_late
        return self._select_model_columns(out)

    @staticmethod
    def _select_model_columns(df: pd.DataFrame) -> pd.DataFrame:
        cols = NUMERIC_FEATURES + CATEGORICAL_FEATURES
        return df[cols].copy()


def build_column_preprocessor(kind: str) -> ColumnTransformer:
    """Build ColumnTransformer suited to linear ('linear') or tree ('tree') estimators."""
    if kind == "linear":
        num_pipe = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
            ]
        )
        cat_pipe = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="constant", fill_value="missing")),
                ("onehot", OneHotEncoder(handle_unknown="ignore", min_frequency=5)),
            ]
        )
    elif kind == "tree":
        num_pipe = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
            ]
        )
        cat_pipe = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="constant", fill_value="missing")),
                (
                    "ordinal",
                    OrdinalEncoder(
                        handle_unknown="use_encoded_value",
                        unknown_value=-1,
                        encoded_missing_value=-1,
                    ),
                ),
            ]
        )
    else:
        raise ValueError(f"Unknown preprocessor kind: {kind!r}. Expected 'linear' or 'tree'.")

    return ColumnTransformer(
        transformers=[
            ("num", num_pipe, NUMERIC_FEATURES),
            ("cat", cat_pipe, CATEGORICAL_FEATURES),
        ],
        remainder="drop",
    )


def build_full_pipeline(estimator: Any, preprocessor_kind: str) -> Pipeline:
    """Assemble an end-to-end Pipeline accepting raw dataset columns directly."""
    return Pipeline(
        steps=[
            ("cleaner", RawInvoiceCleaner()),
            ("engineer", InvoiceFeatureEngineer()),
            ("customer_history", CustomerHistoryTransformer(prior_weight=5.0)),
            ("preprocessor", build_column_preprocessor(preprocessor_kind)),
            ("model", estimator),
        ]
    )
