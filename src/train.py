"""End-to-end training, baseline evaluation, model selection, testing, and artifact generation."""

from __future__ import annotations

import json
import platform
import sys
from datetime import datetime, timezone
from typing import Any

import joblib
import lightgbm
import numpy as np
import pandas as pd
import sklearn
from lightgbm import LGBMRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import ParameterSampler, TimeSeriesSplit

from src.config import (
    FIGURES_DIR,
    METADATA_PATH,
    METRICS_PATH,
    MODEL_PATH,
    MODELS_DIR,
    OPEN_PREDICTIONS_PATH,
    OUTPUTS_DIR,
    RANDOM_SEED,
    RAW_DATA_PATH,
    REQUIRED_INPUT_COLUMNS,
    TEST_FRAC,
    TRAIN_FRAC,
    VAL_FRAC,
    assign_aging_buckets,
)
from src.data_prep import clean_dataframe, load_and_clean
from src.evaluate import (
    compute_regression_metrics,
    compute_subgroup_metrics,
    save_evaluation_plots,
)
from src.features import build_full_pipeline


def temporal_split_closed(
    df_closed_raw: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Sort closed invoices chronologically by posting_date and split 70% / 15% / 15%."""
    parsed_post = pd.to_datetime(df_closed_raw["posting_date"])
    ordered = (
        df_closed_raw.assign(_sort_post=parsed_post)
        .sort_values(["_sort_post", "due_in_date", "cust_number"], kind="mergesort")
        .drop(columns=["_sort_post"])
        .reset_index(drop=True)
    )
    n = len(ordered)
    n_train = int(n * TRAIN_FRAC)
    n_val = int(n * (TRAIN_FRAC + VAL_FRAC))
    train_df = ordered.iloc[:n_train].reset_index(drop=True)
    val_df = ordered.iloc[n_train:n_val].reset_index(drop=True)
    test_df = ordered.iloc[n_val:].reset_index(drop=True)
    return train_df, val_df, test_df


def evaluate_baselines(
    train_raw: pd.DataFrame,
    y_train: np.ndarray,
    eval_raw: pd.DataFrame,
    y_eval: np.ndarray,
) -> dict[str, dict[str, float]]:
    """Evaluate zero-delay, global-median, and customer-median baselines."""
    global_med = float(np.median(y_train))

    cust_df = pd.DataFrame(
        {"cust_number": train_raw["cust_number"].astype(str).str.strip(), "y": y_train}
    )
    cust_medians = cust_df.groupby("cust_number")["y"].median().to_dict()

    pred_zero = np.zeros(len(y_eval), dtype=float)
    pred_global_med = np.full(len(y_eval), global_med, dtype=float)
    eval_custs = eval_raw["cust_number"].astype(str).str.strip().tolist()
    pred_cust_med = np.array([cust_medians.get(c, global_med) for c in eval_custs], dtype=float)

    return {
        "baseline_zero": compute_regression_metrics(y_eval, pred_zero),
        "baseline_global_median": compute_regression_metrics(y_eval, pred_global_med),
        "baseline_customer_median": compute_regression_metrics(y_eval, pred_cust_med),
    }


def _tune_with_timeseries_cv(
    name: str,
    estimator_fn: Any,
    param_candidates: list[dict[str, Any]],
    preprocessor_kind: str,
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    n_splits: int = 3,
) -> tuple[dict[str, Any], float]:
    """Run capped TimeSeriesSplit CV using MAE as selection criterion."""
    tscv = TimeSeriesSplit(n_splits=n_splits)
    best_params: dict[str, Any] = param_candidates[0]
    best_cv_mae = float("inf")

    for params in param_candidates:
        fold_maes: list[float] = []
        for tr_idx, va_idx in tscv.split(X_train):
            pipe = build_full_pipeline(estimator_fn(params), preprocessor_kind)
            pipe.fit(X_train.iloc[tr_idx], y_train[tr_idx])
            preds = pipe.predict(X_train.iloc[va_idx])
            fold_maes.append(float(np.mean(np.abs(y_train[va_idx] - preds))))
        mean_cv_mae = float(np.mean(fold_maes))
        print(f"  [{name}] params={params} -> CV MAE={mean_cv_mae:.4f}")
        if mean_cv_mae < best_cv_mae:
            best_cv_mae = mean_cv_mae
            best_params = params

    return best_params, round(best_cv_mae, 4)


def run_training() -> dict[str, Any]:
    """Execute full training pipeline: clean, split, baselines, CV tuning, test eval, refit, score."""
    # Step 3: ensure processed data files are saved cleanly
    _, _, prep_summary = load_and_clean(RAW_DATA_PATH, save_processed=True)
    print("Data prep summary:", prep_summary)

    # Load raw deduplicated rows so full Pipeline exercises raw-schema ingestion end to end
    raw_df = pd.read_csv(RAW_DATA_PATH).drop_duplicates().reset_index(drop=True)
    closed_raw_all = raw_df[raw_df["isOpen"] == 0].copy().reset_index(drop=True)
    open_raw_all = raw_df[raw_df["isOpen"] == 1].copy().reset_index(drop=True)

    train_raw_full, val_raw_full, test_raw_full = temporal_split_closed(closed_raw_all)

    y_train = clean_dataframe(train_raw_full, compute_target=True)["delay_days"].values
    y_val = clean_dataframe(val_raw_full, compute_target=True)["delay_days"].values
    y_test = clean_dataframe(test_raw_full, compute_target=True)["delay_days"].values

    drop_target_cols = ["clear_date", "isOpen"]
    X_train = train_raw_full.drop(columns=drop_target_cols)
    X_val = val_raw_full.drop(columns=drop_target_cols)
    X_test = test_raw_full.drop(columns=drop_target_cols)

    print(
        f"Temporal split sizes -> train: {len(X_train)} "
        f"({train_raw_full['posting_date'].min()}..{train_raw_full['posting_date'].max()}), "
        f"val: {len(X_val)} ({val_raw_full['posting_date'].min()}..{val_raw_full['posting_date'].max()}), "
        f"test: {len(X_test)} ({test_raw_full['posting_date'].min()}..{test_raw_full['posting_date'].max()})"
    )

    # Baselines on validation
    val_baselines = evaluate_baselines(X_train, y_train, X_val, y_val)
    print("\nValidation Baselines:")
    for bname, bmetrics in val_baselines.items():
        print(f"  {bname}: MAE={bmetrics['mae']}, RMSE={bmetrics['rmse']}, MedAE={bmetrics['median_ae']}")

    # Candidate model spaces (capped for fast laptop execution)
    ridge_candidates = [{"alpha": 1.0}, {"alpha": 10.0}, {"alpha": 50.0}]
    rf_candidates = [
        {"n_estimators": 150, "max_depth": 12, "min_samples_leaf": 10, "max_features": 0.7},
        {"n_estimators": 150, "max_depth": 18, "min_samples_leaf": 5, "max_features": 0.7},
        {"n_estimators": 150, "max_depth": 14, "min_samples_leaf": 15, "max_features": "sqrt"},
    ]
    lgbm_param_grid = {
        "objective": ["regression_l1", "huber", "regression"],
        "learning_rate": [0.03, 0.05],
        "num_leaves": [31, 63],
        "min_child_samples": [25, 60],
        "n_estimators": [350],
        "subsample": [0.8],
        "colsample_bytree": [0.8],
    }
    lgbm_candidates = list(
        ParameterSampler(lgbm_param_grid, n_iter=6, random_state=RANDOM_SEED)
    )

    model_specs: list[tuple[str, Any, list[dict[str, Any]], str]] = [
        ("Ridge", lambda p: Ridge(**p), ridge_candidates, "linear"),
        (
            "RandomForest",
            lambda p: RandomForestRegressor(**p, random_state=RANDOM_SEED, n_jobs=-1),
            rf_candidates,
            "tree",
        ),
        (
            "LightGBM",
            lambda p: LGBMRegressor(
                **p,
                subsample_freq=1,
                random_state=RANDOM_SEED,
                n_jobs=-1,
                verbosity=-1,
            ),
            lgbm_candidates,
            "tree",
        ),
    ]

    val_results: dict[str, dict[str, Any]] = {}
    fitted_train_pipelines: dict[str, Any] = {}

    print("\nTuning candidate models with 3-fold TimeSeriesSplit:")
    for model_name, est_fn, candidates, prep_kind in model_specs:
        best_params, cv_mae = _tune_with_timeseries_cv(
            model_name, est_fn, candidates, prep_kind, X_train, y_train, n_splits=3
        )
        pipe = build_full_pipeline(est_fn(best_params), prep_kind)
        pipe.fit(X_train, y_train)
        val_pred = pipe.predict(X_val)
        val_metrics = compute_regression_metrics(y_val, val_pred)
        val_results[model_name] = {
            "best_params": best_params,
            "cv_mae": cv_mae,
            "val_metrics": val_metrics,
        }
        fitted_train_pipelines[model_name] = (pipe, est_fn, best_params, prep_kind)
        print(
            f"-> {model_name} Validation: MAE={val_metrics['mae']}, "
            f"RMSE={val_metrics['rmse']}, R2={val_metrics['r2']}, MedAE={val_metrics['median_ae']}"
        )

    # Select best model strictly by validation MAE
    best_model_name = min(val_results, key=lambda m: val_results[m]["val_metrics"]["mae"])
    best_pipe, best_est_fn, best_params, best_prep_kind = fitted_train_pipelines[best_model_name]
    print(f"\nSelected best model by validation MAE: {best_model_name} ({best_params})")

    # Held-out Test Evaluation (run ONCE after selection)
    test_baselines = evaluate_baselines(X_train, y_train, X_test, y_test)
    test_pred = best_pipe.predict(X_test)
    test_metrics = compute_regression_metrics(y_test, test_pred)
    subgroup_metrics = compute_subgroup_metrics(X_test, y_test, test_pred)

    print("\nHeld-out Test Metrics:")
    print(f"  {best_model_name}: {test_metrics}")
    for bname, bmetrics in test_baselines.items():
        print(f"  {bname}: MAE={bmetrics['mae']}, RMSE={bmetrics['rmse']}")

    beats_all_baselines = all(
        test_metrics["mae"] < bmetrics["mae"] for bmetrics in test_baselines.values()
    )
    print("Beats all three baselines on test MAE:", beats_all_baselines)

    # Save diagnostic plots
    saved_plots = save_evaluation_plots(y_test, test_pred, best_pipe, best_model_name, FIGURES_DIR)

    # Save metrics.json
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    metrics_payload = {
        "selected_model": best_model_name,
        "selection_metric": "validation_mae",
        "beats_all_baselines_on_test_mae": beats_all_baselines,
        "split_sizes": {
            "train": len(X_train),
            "validation": len(X_val),
            "test": len(X_test),
        },
        "validation": {
            "baselines": val_baselines,
            "models": val_results,
        },
        "test": {
            "baselines": test_baselines,
            "selected_model_metrics": test_metrics,
            "subgroups": subgroup_metrics,
        },
        "figures": saved_plots,
    }
    with open(METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(metrics_payload, f, indent=2)

    # Step 8: Refit chosen pipeline on train + validation for production inference
    train_val_raw = pd.concat([train_raw_full, val_raw_full], ignore_index=True)
    X_train_val = train_val_raw.drop(columns=drop_target_cols)
    y_train_val = clean_dataframe(train_val_raw, compute_target=True)["delay_days"].values

    final_pipeline = build_full_pipeline(best_est_fn(best_params), best_prep_kind)
    final_pipeline.fit(X_train_val, y_train_val)
    joblib.dump(final_pipeline, MODEL_PATH)
    print(f"\nSaved final production pipeline (fit on {len(X_train_val)} train+val rows) to {MODEL_PATH}")

    # Write metadata.json
    metadata_payload = {
        "training_date_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "library_versions": {
            "scikit-learn": sklearn.__version__,
            "lightgbm": lightgbm.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "joblib": joblib.__version__,
        },
        "model_name": best_model_name,
        "best_params": best_params,
        "final_fit_rows": int(len(X_train_val)),
        "data_summary": prep_summary,
        "required_input_columns": REQUIRED_INPUT_COLUMNS,
        "test_metrics": test_metrics,
        "test_baselines": test_baselines,
        "aging_bucket_rules": {
            "on_time_or_early": "delay_days <= 0",
            "1-15": "0 < delay_days <= 15",
            "16-30": "15 < delay_days <= 30",
            "31-45": "30 < delay_days <= 45",
            "46-60": "45 < delay_days <= 60",
            "60+": "delay_days > 60",
        },
    }
    with open(METADATA_PATH, "w", encoding="utf-8") as f:
        json.dump(metadata_payload, f, indent=2)

    # Score open invoices
    X_open = open_raw_all.drop(columns=drop_target_cols)
    open_pred_delay = final_pipeline.predict(X_open)
    open_due_dt = clean_dataframe(X_open, compute_target=False)["due_in_date"]
    pred_rounded_days = np.round(open_pred_delay).astype(int)
    pred_payment_dates = (
        open_due_dt + pd.to_timedelta(pred_rounded_days, unit="D")
    ).dt.strftime("%Y-%m-%d")

    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    open_out = pd.DataFrame(
        {
            "invoice_id": open_raw_all["invoice_id"],
            "doc_id": open_raw_all["doc_id"],
            "cust_number": open_raw_all["cust_number"],
            "due_in_date": open_due_dt.dt.strftime("%Y-%m-%d"),
            "predicted_delay_days": np.round(open_pred_delay, 2),
            "predicted_payment_date": pred_payment_dates,
            "aging_bucket": assign_aging_buckets(open_pred_delay),
        }
    )
    open_out.to_csv(OPEN_PREDICTIONS_PATH, index=False)
    print(f"Scored {len(open_out)} unique open invoices -> {OPEN_PREDICTIONS_PATH}")

    return metrics_payload


if __name__ == "__main__":
    run_training()
