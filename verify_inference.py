"""Kiểm định tính nhất quán của 4 artifact Luồng B (V3.1.0) — portable theo repo.

Script chỉ ĐỌC dữ liệu/artifact, không sửa file gốc, không refit model.
Cách chạy (từ thư mục gốc repo):
    .\\.venv\\Scripts\\python.exe .\\verify_inference.py
    .\\.venv\\Scripts\\python.exe .\\verify_inference.py --artifacts-dir D:\\path\\artifacts_v31
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

ALL_CATS = ["C103", "C12", "C156", "C2049", "C23", "C4", "C96"]
GOLDEN_SKUS = ["223600010", "422217969", "422447916"]
GOLDEN_PRODUCT_IDS = ["11472", "116985", "260116"]

ROOT = Path(__file__).resolve().parent


def resolve_dir(cli_value: str | None, env_name: str, default: Path) -> Path:
    raw = cli_value or os.environ.get(env_name)
    path = Path(raw).expanduser() if raw else default
    if not path.is_absolute():
        path = (ROOT / path).resolve()
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify frozen V3.1.0 inference parity against reference outputs.")
    parser.add_argument("--artifacts-dir", default=None, help="Thư mục artifacts_v31 (mặc định theo repo hoặc HASAKI_ARTIFACTS_DIR)")
    parser.add_argument("--tolerance", type=float, default=1e-4, help="Ngưỡng sai lệch tối đa cho điểm tương đồng")
    args = parser.parse_args()

    art_dir = resolve_dir(args.artifacts_dir, "HASAKI_ARTIFACTS_DIR", ROOT / "artifacts_v31")
    data_dir = art_dir / "data"
    model_dir = art_dir / "models"
    required = [
        data_dir / "2c_model_ready_features.csv",
        data_dir / "oof_predictions.csv",
        data_dir / "3a_kmeans_clusters.csv",
        model_dir / "model_metadata.json",
        model_dir / "dt_model.joblib",
        model_dir / "kmeans_t1.joblib",
        model_dir / "kmeans_t2.joblib",
        model_dir / "scaler_t1.joblib",
    ]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        print("FAIL: thiếu file bắt buộc:")
        for m in missing:
            print(f"  - {m}")
        return 2

    print(f"Artifacts dir : {art_dir}")
    with open(model_dir / "model_metadata.json", encoding="utf-8") as f:
        meta = json.load(f)

    scaler_t1 = joblib.load(model_dir / "scaler_t1.joblib")
    kmeans_t1 = joblib.load(model_dir / "kmeans_t1.joblib")
    kmeans_t2 = joblib.load(model_dir / "kmeans_t2.joblib")
    dt_model = joblib.load(model_dir / "dt_model.joblib")

    feat = pd.read_csv(data_dir / "2c_model_ready_features.csv")
    oof = pd.read_csv(data_dir / "oof_predictions.csv")
    clusters = pd.read_csv(data_dir / "3a_kmeans_clusters.csv")
    feat["Product_ID"] = feat["Product_ID"].astype(str)
    oof["Product_ID"] = oof["Product_ID"].astype(str)
    clusters["Product_ID"] = clusters["Product_ID"].astype(str)

    if len(feat) != len(oof) or len(feat) != len(clusters):
        print(f"FAIL: lệch số dòng feat={len(feat)} oof={len(oof)} clusters={len(clusters)}")
        return 1

    df = feat.merge(
        oof[["Product_ID", "Split_Set", "Similarity_Score_OOF"]].rename(columns={"Split_Set": "OOF_Split_Set"}),
        on="Product_ID",
        how="left",
        validate="one_to_one",
    ).merge(
        clusters[["Product_ID", "Cluster_Tier1", "Cluster_Tier2"]],
        on="Product_ID",
        how="left",
        validate="one_to_one",
    )

    # ── Feature engineering đúng theo backend/app/services/ml_inference.py ──
    if "Is_Combo_Pack" in df.columns:
        df["Is_Combo_Pack_Code"] = np.where(
            df["Is_Combo_Pack"].isna(), -1.0, df["Is_Combo_Pack"].astype(float)
        )
    else:
        df["Is_Combo_Pack_Code"] = -1.0

    if "Category_L1" in df.columns:
        cat_col = "Category_L1"
    else:
        cat_candidates = [c for c in df.columns if "cat" in c.lower()]
        if not cat_candidates:
            print("FAIL: không tìm thấy cột Category_L1 trong feature CSV")
            return 1
        cat_col = cat_candidates[0]
    for c in ALL_CATS:
        df[f"Cat_{c}"] = (df[cat_col].astype(str) == c).astype(float)

    X_dt = df[meta["dt_feature_cols"]].copy()
    for col in X_dt.columns:
        X_dt[col] = pd.to_numeric(X_dt[col], errors="coerce")
    X_dt["Log_Sale_Price"] = X_dt["Log_Sale_Price"].fillna(meta["log_price_median_train"])
    X_dt["Discount_Percent"] = X_dt["Discount_Percent"].fillna(meta["discount_median_train"])
    X_dt = X_dt.fillna(0).astype(float)
    df["pred_prob_live"] = dt_model.predict_proba(X_dt)[:, 1]

    X_km = df[meta["km_features"]].copy()
    for col in X_km.columns:
        X_km[col] = pd.to_numeric(X_km[col], errors="coerce")
    X_km["Log_Sale_Price"] = X_km["Log_Sale_Price"].fillna(meta["log_price_median_train"])
    X_km["Discount_Percent"] = X_km["Discount_Percent"].fillna(meta["discount_median_train"])
    X_km = X_km.fillna(0).astype(float)
    df["cluster_t1_live"] = kmeans_t1.predict(scaler_t1.transform(X_km)).astype(int)

    t2_pred: list[str] = []
    for c1, x_row in zip(df["cluster_t1_live"].tolist(), X_km.to_numpy()):
        entry = kmeans_t2.get(c1) or kmeans_t2.get(str(c1))
        if entry is None:
            print(f"FAIL: thiếu bộ phân cụm T2 cho Cluster_Tier1={c1}")
            return 1
        x_scaled = entry["scaler"].transform(x_row.reshape(1, -1))
        t2_pred.append(f"C{c1}_S{int(entry['model'].predict(x_scaled)[0])}")
    df["cluster_t2_live"] = t2_pred

    ok = True
    df["score_abs_diff"] = (df["pred_prob_live"] - df["Similarity_Score_OOF"]).abs()
    df["t1_match"] = df["cluster_t1_live"].astype(int) == df["Cluster_Tier1"].astype(int)
    df["t2_match"] = df["cluster_t2_live"].astype(str) == df["Cluster_Tier2"].astype(str)

    print("\n=== ĐỐI CHIẾU ĐIỂM TƯƠNG ĐỒNG THEO TẬP ===")
    for split in ["TRAIN", "TEST"]:
        part = df[df["Split_Set"] == split]
        if part.empty:
            continue
        max_diff = float(part["score_abs_diff"].max())
        mean_diff = float(part["score_abs_diff"].mean())
        bad = int((part["score_abs_diff"] > args.tolerance).sum())
        print(f"  {split}: n={len(part)} max_abs_diff={max_diff:.8f} mean_abs_diff={mean_diff:.8f} bad>{args.tolerance}={bad}")
        if split == "TEST" and bad > 0:
            ok = False

    print("\n=== ĐỐI CHIẾU PHÂN CỤM T1 / T2 (toàn bộ 6.953 SKU) ===")
    bad_t1 = int((~df["t1_match"]).sum())
    bad_t2 = int((~df["t2_match"]).sum())
    print(f"  Cluster_Tier1: bad={bad_t1}/{len(df)}")
    print(f"  Cluster_Tier2: bad={bad_t2}/{len(df)}")
    if bad_t1 > 0 or bad_t2 > 0:
        ok = False

    print("\n=== GOLDEN SKU CHECK ===")
    gold = df[df["Product_ID"].isin(GOLDEN_PRODUCT_IDS) | df["SKU"].astype(str).isin(GOLDEN_SKUS)]
    cols = [
        "Product_ID", "SKU", "Split_Set", "Cluster_Tier1", "cluster_t1_live",
        "Cluster_Tier2", "cluster_t2_live", "pred_prob_live", "Similarity_Score_OOF",
    ]
    print(gold[cols].to_string(index=False))

    print("\n=== KẾT LUẬN ===")
    print("PASS: artifact V3.1.0 tái lập đúng pipeline frozen (không refit)." if ok else "FAIL: có sai lệch so với reference.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
