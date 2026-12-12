"""Evaluation metrics, subgroup breakdowns, and diagnostic plots for pink_pong."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    mean_absolute_error,
    median_absolute_error,
    r2_score,
    root_mean_squared_error,
)

from src.config import AGING_BUCKETS, FIGURES_DIR, ROOT_DIR, assign_aging_buckets


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Compute core regression and operational SLA metrics."""
    y_t = np.asarray(y_true, dtype=float)
    y_p = np.asarray(y_pred, dtype=float)
    abs_err = np.abs(y_t - y_p)
    return {
        "mae": round(float(mean_absolute_error(y_t, y_p)), 4),
        "rmse": round(float(root_mean_squared_error(y_t, y_p)), 4),
        "r2": round(float(r2_score(y_t, y_p)), 4),
        "median_ae": round(float(median_absolute_error(y_t, y_p)), 4),
        "within_3_days_pct": round(float(np.mean(abs_err <= 3.0) * 100.0), 2),
        "within_7_days_pct": round(float(np.mean(abs_err <= 7.0) * 100.0), 2),
        "late_ontime_accuracy_pct": round(float(np.mean((y_p > 0.0) == (y_t > 0.0)) * 100.0), 2),
    }


def compute_subgroup_metrics(
    df_test: pd.DataFrame,
    y_true: np.ndarray,
    y_pred: np.ndarray,
) -> dict[str, dict[str, dict[str, float | int]]]:
    """Compute test-set error breakdowns by invoice_currency and actual aging_bucket."""
    eval_df = pd.DataFrame(
        {
            "invoice_currency": df_test["invoice_currency"].astype(str).values,
            "actual_bucket": assign_aging_buckets(y_true),
            "y_true": np.asarray(y_true, dtype=float),
            "y_pred": np.asarray(y_pred, dtype=float),
        }
    )

    by_currency: dict[str, dict[str, float | int]] = {}
    for curr, sub in eval_df.groupby("invoice_currency"):
        metrics = compute_regression_metrics(sub["y_true"].values, sub["y_pred"].values)
        metrics["count"] = int(len(sub))
        by_currency[str(curr)] = metrics

    by_bucket: dict[str, dict[str, float | int]] = {}
    for bucket in AGING_BUCKETS:
        sub = eval_df[eval_df["actual_bucket"] == bucket]
        if sub.empty:
            continue
        metrics = compute_regression_metrics(sub["y_true"].values, sub["y_pred"].values)
        metrics["count"] = int(len(sub))
        by_bucket[bucket] = metrics

    return {"by_currency": by_currency, "by_aging_bucket": by_bucket}


def _extract_feature_importances(pipeline: Any) -> pd.Series | None:
    """Extract feature importance or absolute coefficient magnitudes from a fitted Pipeline."""
    if not hasattr(pipeline, "named_steps"):
        return None
    pre = pipeline.named_steps.get("preprocessor")
    model = pipeline.named_steps.get("model")
    if pre is None or model is None:
        return None

    try:
        names = [n.split("__", 1)[-1] for n in pre.get_feature_names_out()]
    except Exception:
        return None

    if hasattr(model, "feature_importances_"):
        vals = np.asarray(model.feature_importances_, dtype=float)
    elif hasattr(model, "coef_"):
        vals = np.abs(np.asarray(model.coef_, dtype=float)).ravel()
    else:
        return None

    if len(vals) != len(names):
        return None
    return pd.Series(vals, index=names).sort_values(ascending=False)


def save_evaluation_plots(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    pipeline: Any,
    model_name: str,
    figures_dir: Path = FIGURES_DIR,
) -> list[str]:
    """Generate and save actual-vs-predicted, residual histogram, and feature importance plots."""
    figures_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []

    y_t = np.asarray(y_true, dtype=float)
    y_p = np.asarray(y_pred, dtype=float)
    residuals = y_t - y_p

    def _rel_str(path: Path) -> str:
        try:
            return path.resolve().relative_to(ROOT_DIR.resolve()).as_posix()
        except ValueError:
            return str(path)

    # 1. Actual vs Predicted
    fig, ax = plt.subplots(figsize=(6.5, 6))
    ax.scatter(y_t, y_p, alpha=0.25, s=12, color="#2563eb", edgecolors="none")
    lims = [min(y_t.min(), y_p.min(), -30), max(y_t.max(), y_p.max(), 60)]
    ax.plot(lims, lims, "r--", linewidth=1.5, label="Ideal (y = x)")
    ax.set_xlim(-40, 100)
    ax.set_ylim(-40, 100)
    ax.set_xlabel("Actual delay_days")
    ax.set_ylabel("Predicted delay_days")
    ax.set_title(f"Test Set: Actual vs Predicted ({model_name})")
    ax.legend()
    ax.grid(True, alpha=0.3)
    p1 = figures_dir / "actual_vs_predicted.png"
    fig.tight_layout()
    fig.savefig(p1, dpi=130)
    plt.close(fig)
    saved.append(_rel_str(p1))

    # 2. Residual Histogram
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    clipped_res = np.clip(residuals, -30, 30)
    ax.hist(clipped_res, bins=60, color="#4f46e5", edgecolor="white", alpha=0.85)
    ax.axvline(0.0, color="#dc2626", linestyle="--", linewidth=1.5, label="Zero error")
    ax.axvline(
        float(np.median(residuals)),
        color="#059669",
        linestyle="-.",
        linewidth=1.5,
        label=f"Median residual ({np.median(residuals):.2f}d)",
    )
    ax.set_title("Test Residuals Distribution (actual - predicted, clipped to [-30, 30])")
    ax.set_xlabel("Residual (days)")
    ax.set_ylabel("Invoice Count")
    ax.legend()
    ax.grid(True, alpha=0.3)
    p2 = figures_dir / "residual_histogram.png"
    fig.tight_layout()
    fig.savefig(p2, dpi=130)
    plt.close(fig)
    saved.append(_rel_str(p2))

    # 3. Feature Importance
    imp = _extract_feature_importances(pipeline)
    if imp is not None and not imp.empty:
        top_imp = imp.head(20).iloc[::-1]
        fig, ax = plt.subplots(figsize=(8.5, 6))
        top_imp.plot(kind="barh", ax=ax, color="#0ea5e9", edgecolor="white")
        ax.set_title(f"Top 20 Feature Importances ({model_name})")
        ax.set_xlabel("Importance")
        ax.grid(True, axis="x", alpha=0.3)
        p3 = figures_dir / "feature_importance.png"
        fig.tight_layout()
        fig.savefig(p3, dpi=130)
        plt.close(fig)
        saved.append(_rel_str(p3))

    return saved
