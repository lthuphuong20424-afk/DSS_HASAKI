#!/usr/bin/env python3
"""
Bước 3 V3.1: Tạo dữ liệu chia tập & đặc trưng sẵn sàng cho mô hình từ 2_preprocessing_Hasaki_Cleaned.csv:
  1. 2b_split_manifest.csv             -> Group Split TRAIN/TEST (80/20) theo Family_ID
  2. 2c_model_ready_features.csv       -> Đặc trưng sạch + Q80 học CHỈ trên TRAIN (n >= 30, không fallback Global Q80)
  3. 2d_descriptive_derived_metrics.csv -> Bảng thống kê mô tả hậu kiểm theo từng (Category_L1, Sales_Metric_Mode)

Quy tắc V3.1 bắt buộc:
  - Group Split theo Family_ID (gom SKU cùng thương hiệu & tên gốc sau khi bỏ dung tích/màu/quy cách)
    để ngăn rò rỉ dữ liệu giữa biến thể của cùng một sản phẩm giữa TRAIN và TEST.
  - Family_Link_Status = UNRESOLVED được tách khỏi TRAIN/TEST chính (Split_Set = EXCLUDED_UNRESOLVED).
  - Q80 chỉ tính trên TRAIN theo từng (Category_L1, Sales_Metric_Mode), yêu cầu n >= 30.
    Nếu n < 30 -> Q80_Status = INSUFFICIENT_SAMPLE_NO_FALLBACK (không tự động fallback về Global Q80).
  - Tuyệt đối không ép NULL thành 0/false (giữ nguyên NULL cho Is_Combo_Pack, Discount_Percent, ...).
  - Loại khỏi danh sách đặc trưng khuyến nghị các cột nhiễu/đa cộng tuyến:
    Has_NowFree_2H (trùng Availability_Status), Branches_In_Stock (bị trần 30/353),
    Has_Promo_Text cũ (100% true do HASAKIAPP), Rating/Review (Review_Scope = PRODUCT_TOTAL).

Cách chạy trên Windows PowerShell:
  python prepare_features_v31.py --input "data\\runs\\RUN_20261224_233851_HN_SITE_DEFAULT\\2_preprocessing_Hasaki_Cleaned.csv" --out-dir "data\\runs\\RUN_20261224_233851_HN_SITE_DEFAULT"
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import math
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Optional

SIZE_UNIT_RE = re.compile(
    r"\b(\d+(?:[.,]\d+)?\s*(?:ml|g|kg|l|oz|viên|cây|miếng|tờ|hộp|gói|lọ|chai|tuýp|bộ|set|đôi|cái)|#\w+|màu\s+\S+)\b",
    re.IGNORECASE,
)
PUNCT_RE = re.compile(r"[\(\)\[\]\-\+\|/:]+")
SPACE_RE = re.compile(r"\s+")


def parse_float(val: Optional[str]) -> Optional[float]:
    s = (val or "").strip()
    if s == "":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def make_family_id(brand: str, product_name: str) -> tuple[str, str, str]:
    """
    Trả về: (Family_ID, Family_Link_Status, Family_Stem)
    """
    b = SPACE_RE.sub(" ", (brand or "").lower()).strip()
    n = SPACE_RE.sub(" ", (product_name or "").lower()).strip()
    if not n:
        return "UNRESOLVED", "UNRESOLVED", ""
    stem = SIZE_UNIT_RE.sub("", n)
    stem = PUNCT_RE.sub(" ", stem)
    stem = SPACE_RE.sub(" ", stem).strip()
    if not stem:
        stem = n
    key = f"{b}||{stem}"
    digest = hashlib.md5(key.encode("utf-8")).hexdigest()[:10].upper()
    return f"FAM_{digest}", "LINKED_BY_STEM", key


def percentile(sorted_vals: list[float], q: float) -> Optional[float]:
    """Tính percentile nội suy tuyến tính (tương thích numpy quantile method='linear')."""
    if not sorted_vals:
        return None
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = (n - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def fmt_num(val: Optional[float], decimals: int = 2) -> str:
    if val is None:
        return ""
    if decimals == 0:
        return str(int(round(val)))
    return f"{val:.{decimals}f}"


def bool_str(val: Optional[bool]) -> str:
    if val is None:
        return ""
    return "true" if val else "false"


def assign_group_split(
    rows: list[dict[str, str]],
    train_ratio: float = 0.80,
    seed: int = 42,
) -> dict[str, dict[str, str]]:
    """
    Group Split theo Family_ID, phân tầng theo nhóm chính (Category_L1, Sales_Metric_Mode)
    của Family để giữ cân bằng danh mục giữa TRAIN và TEST.
    """
    rng = random.Random(seed)
    fam_info: dict[str, dict] = {}

    for r in rows:
        fid = r["_Family_ID"]
        if r["_Family_Link_Status"] == "UNRESOLVED":
            continue
        if fid not in fam_info:
            fam_info[fid] = {
                "cats": Counter(),
                "modes": Counter(),
                "size": 0,
            }
        fam_info[fid]["cats"][r["Category_L1"]] += 1
        fam_info[fid]["modes"][r["_Sales_Metric_Mode"]] += 1
        fam_info[fid]["size"] += 1

    strata: dict[tuple[str, str], list[str]] = defaultdict(list)
    for fid, info in fam_info.items():
        primary_cat = info["cats"].most_common(1)[0][0]
        primary_mode = info["modes"].most_common(1)[0][0]
        strata[(primary_cat, primary_mode)].append(fid)

    fam_split: dict[str, str] = {}
    for stratum_key, fids in sorted(strata.items()):
        fids = sorted(fids)
        rng.shuffle(fids)
        target_train = int(round(len(fids) * train_ratio))
        if len(fids) > 1:
            target_train = max(1, min(len(fids) - 1, target_train))
        for i, fid in enumerate(fids):
            fam_split[fid] = "TRAIN" if i < target_train else "TEST"

    split_map: dict[str, dict[str, str]] = {}
    for r in rows:
        tid = r["Task_ID"]
        fid = r["_Family_ID"]
        f_status = r["_Family_Link_Status"]
        if f_status == "UNRESOLVED":
            s_set = "EXCLUDED_UNRESOLVED"
            reason = "UNRESOLVED_FAMILY_LINK"
        else:
            s_set = fam_split[fid]
            reason = f"GROUP_SPLIT_BY_FAMILY_ID_SEED_{seed}"
        split_map[tid] = {
            "Split_Set": s_set,
            "Split_Reason": reason,
            "Family_Size": str(fam_info[fid]["size"]) if fid in fam_info else "0",
        }
    return split_map


def run(input_path: Path, out_dir: Path, train_ratio: float, seed: int, min_n_q80: int) -> None:
    if not input_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file đầu vào: {input_path}")
    out_dir.mkdir(parents=True, exist_ok=True)

    with input_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    # 1. Gắn Family_ID & Sales_Metric_Mode
    for r in rows:
        fid, f_status, f_stem = make_family_id(r.get("Brand_Name", ""), r.get("Product_Name", ""))
        r["_Family_ID"] = fid
        r["_Family_Link_Status"] = f_status
        r["_Family_Stem"] = f_stem
        period_type = (r.get("Sales_Period_Type") or "UNVERIFIED").strip().upper()
        r["_Sales_Metric_Mode"] = f"MONTH_PROXY__{period_type}" if "MONTH" in period_type or "BOUGHT_COUNT" in period_type else period_type

    # 2. Group Split
    split_map = assign_group_split(rows, train_ratio=train_ratio, seed=seed)

    # Kiểm tra rò rỉ Family_ID giữa TRAIN và TEST
    fam_to_sets: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        s_set = split_map[r["Task_ID"]]["Split_Set"]
        if s_set in ("TRAIN", "TEST"):
            fam_to_sets[r["_Family_ID"]].add(s_set)
    leaked_fams = [fid for fid, s in fam_to_sets.items() if len(s) > 1]
    assert len(leaked_fams) == 0, f"PHÁT HIỆN RÒ RỈ FAMILY_ID: {len(leaked_fams)}"

    # 3. Tính Q80 CHỈ trên tập TRAIN theo (Category_L1, Sales_Metric_Mode)
    train_sales: dict[tuple[str, str], list[float]] = defaultdict(list)
    for r in rows:
        if split_map[r["Task_ID"]]["Split_Set"] == "TRAIN":
            sold = parse_float(r.get("Monthly_Sold_Num") or r.get("Monthly_Sold_Raw"))
            if sold is not None:
                key = (r["Category_L1"], r["_Sales_Metric_Mode"])
                train_sales[key].append(sold)

    q80_table: dict[tuple[str, str], dict] = {}
    all_keys = sorted({(r["Category_L1"], r["_Sales_Metric_Mode"]) for r in rows})
    for key in all_keys:
        vals = sorted(train_sales.get(key, []))
        n = len(vals)
        if n >= min_n_q80:
            q80_val = percentile(vals, 0.80)
            q80_table[key] = {
                "n_train": n,
                "q80": q80_val,
                "status": "OK_TRAIN_Q80",
            }
        else:
            q80_table[key] = {
                "n_train": n,
                "q80": None,
                "status": "INSUFFICIENT_SAMPLE_NO_FALLBACK",
            }

    # 4. Xuất 2b_split_manifest.csv
    manifest_fields = [
        "Run_ID",
        "Task_ID",
        "Product_ID",
        "SKU",
        "Category_L1",
        "Sales_Metric_Mode",
        "Family_ID",
        "Family_Link_Status",
        "Family_Size",
        "Split_Set",
        "Split_Reason",
        "Q80_Group_Key",
        "Q80_Threshold_TRAIN",
        "Q80_Status",
        "Collection_Status",
    ]
    path_2b = out_dir / "2b_split_manifest.csv"
    with path_2b.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=manifest_fields)
        w.writeheader()
        for r in rows:
            key = (r["Category_L1"], r["_Sales_Metric_Mode"])
            qinfo = q80_table[key]
            sm = split_map[r["Task_ID"]]
            w.writerow({
                "Run_ID": r["Run_ID"],
                "Task_ID": r["Task_ID"],
                "Product_ID": r["Product_ID"],
                "SKU": r["SKU"],
                "Category_L1": r["Category_L1"],
                "Sales_Metric_Mode": r["_Sales_Metric_Mode"],
                "Family_ID": r["_Family_ID"],
                "Family_Link_Status": r["_Family_Link_Status"],
                "Family_Size": sm["Family_Size"],
                "Split_Set": sm["Split_Set"],
                "Split_Reason": sm["Split_Reason"],
                "Q80_Group_Key": f"{key[0]}|{key[1]}",
                "Q80_Threshold_TRAIN": fmt_num(qinfo["q80"], 2),
                "Q80_Status": qinfo["status"],
                "Collection_Status": r["Collection_Status"],
            })

    # 5. Xuất 2c_model_ready_features.csv (không chứa biến rò rỉ nhãn / nhiễu)
    model_fields = [
        "Run_ID",
        "Task_ID",
        "Product_ID",
        "SKU",
        "Family_ID",
        "Family_Link_Status",
        "Split_Set",
        "Category_L1",
        "Category_L2",
        "Category_L3",
        "Brand_Name",
        "Sales_Metric_Mode",
        "Sales_Geo_Scope",
        "Sales_Measure_Unit",
        "Monthly_Sold_Num",
        "Q80_Threshold_TRAIN",
        "Q80_Status",
        "Is_Best_Seller_Q80",
        # Đặc trưng giá & quy mô
        "Sale_Price_Num",
        "Market_Price_Num",
        "Log_Sale_Price",
        "Discount_Percent",
        "Has_Market_Price",
        # 5 chiến lược khuyến mãi cốt lõi V3.1 (+ cờ bổ trợ sạch)
        "Has_Gift",
        "Has_Promo_Text_Clean",
        "Is_Combo_Pack",
        "Deep_Discount_30pct",
        "Is_Clearance_Sale",
        "Has_Deal",
        "Deal_Progress_Raw",
        # Trạng thái tồn kho (không dùng Branches_In_Stock trần 30 hay Has_NowFree_2H trùng IN_STOCK)
        "Availability_Status",
        "Is_In_Stock",
        "Branch_Stock_Is_Capped_30",
        "Collection_Status",
    ]
    path_2c = out_dir / "2c_model_ready_features.csv"
    split_counts: Counter[str] = Counter()
    bs_counts: Counter[tuple[str, str]] = Counter()

    with path_2c.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=model_fields)
        w.writeheader()
        for r in rows:
            key = (r["Category_L1"], r["_Sales_Metric_Mode"])
            qinfo = q80_table[key]
            sm = split_map[r["Task_ID"]]
            s_set = sm["Split_Set"]
            split_counts[s_set] += 1

            sold = parse_float(r.get("Monthly_Sold_Num") or r.get("Monthly_Sold_Raw"))
            sp = parse_float(r.get("Sale_Price_Num") or r.get("Sale_Price_Raw"))
            mp = parse_float(r.get("Market_Price_Num") or r.get("Market_Price_Raw"))
            log_sp = math.log1p(sp) if sp is not None and sp >= 0 else None

            is_bs: Optional[bool] = None
            if qinfo["q80"] is not None and sold is not None and s_set in ("TRAIN", "TEST"):
                is_bs = sold >= qinfo["q80"]
                bs_counts[(s_set, bool_str(is_bs))] += 1

            avail = (r.get("Availability_Status") or "").strip().upper()
            is_in_stock: Optional[bool] = None
            if avail == "IN_STOCK":
                is_in_stock = True
            elif avail == "OUT_OF_STOCK":
                is_in_stock = False

            w.writerow({
                "Run_ID": r["Run_ID"],
                "Task_ID": r["Task_ID"],
                "Product_ID": r["Product_ID"],
                "SKU": r["SKU"],
                "Family_ID": r["_Family_ID"],
                "Family_Link_Status": r["_Family_Link_Status"],
                "Split_Set": s_set,
                "Category_L1": r["Category_L1"],
                "Category_L2": r["Category_L2"],
                "Category_L3": r["Category_L3"],
                "Brand_Name": r["Brand_Name"],
                "Sales_Metric_Mode": r["_Sales_Metric_Mode"],
                "Sales_Geo_Scope": r["Sales_Geo_Scope"],
                "Sales_Measure_Unit": r["Sales_Measure_Unit"],
                "Monthly_Sold_Num": fmt_num(sold, 0),
                "Q80_Threshold_TRAIN": fmt_num(qinfo["q80"], 2),
                "Q80_Status": qinfo["status"],
                "Is_Best_Seller_Q80": bool_str(is_bs),
                "Sale_Price_Num": fmt_num(sp, 0),
                "Market_Price_Num": fmt_num(mp, 0),
                "Log_Sale_Price": fmt_num(log_sp, 4),
                "Discount_Percent": r.get("Discount_Percent", ""),
                "Has_Market_Price": bool_str(mp is not None and mp > 0),
                "Has_Gift": r.get("Has_Gift", ""),
                "Has_Promo_Text_Clean": r.get("Has_Promo_Text_Clean", ""),
                "Is_Combo_Pack": r.get("Is_Combo_Pack", ""),
                "Deep_Discount_30pct": r.get("Deep_Discount_30pct", ""),
                "Is_Clearance_Sale": r.get("Is_Clearance_Sale", ""),
                "Has_Deal": r.get("Has_Deal", ""),
                "Deal_Progress_Raw": r.get("Deal_Progress_Raw", ""),
                "Availability_Status": avail,
                "Is_In_Stock": bool_str(is_in_stock),
                "Branch_Stock_Is_Capped_30": r.get("Branch_Stock_Is_Capped_30", ""),
                "Collection_Status": r["Collection_Status"],
            })

    # 6. Xuất 2d_descriptive_derived_metrics.csv
    desc_fields = [
        "Category_L1",
        "Sales_Metric_Mode",
        "Total_SKUs",
        "Train_SKUs",
        "Test_SKUs",
        "Excluded_Unresolved_SKUs",
        "Unique_Families",
        "SKUs_Sold_Gt_0",
        "Q80_Threshold_TRAIN",
        "Q80_Status",
        "Train_Best_Seller_True",
        "Train_Best_Seller_Rate_Pct",
        "Test_Best_Seller_True",
        "Test_Best_Seller_Rate_Pct",
        "Median_Sale_Price",
        "Has_Gift_True",
        "Has_Promo_Text_Clean_True",
        "Is_Combo_Pack_True",
        "Is_Combo_Pack_Null",
        "Deep_Discount_30pct_True",
        "Is_Clearance_Sale_True",
        "In_Stock_True",
        "Sample_Warning_Flag",
    ]
    path_2d = out_dir / "2d_descriptive_derived_metrics.csv"

    grouped: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        grouped[(r["Category_L1"], r["_Sales_Metric_Mode"])].append(r)

    def summarize_group(cat_label: str, mode_label: str, grp: list[dict[str, str]], q_val: Optional[float], q_status: str) -> dict[str, str]:
        tr = [r for r in grp if split_map[r["Task_ID"]]["Split_Set"] == "TRAIN"]
        te = [r for r in grp if split_map[r["Task_ID"]]["Split_Set"] == "TEST"]
        ex = [r for r in grp if split_map[r["Task_ID"]]["Split_Set"] == "EXCLUDED_UNRESOLVED"]
        fams = {r["_Family_ID"] for r in grp if r["_Family_Link_Status"] != "UNRESOLVED"}
        sold_gt0 = sum(1 for r in grp if (parse_float(r.get("Monthly_Sold_Num")) or 0) > 0)

        def count_bs(subset: list[dict[str, str]]) -> int:
            if cat_label == "ALL":
                c = 0
                for rr in subset:
                    qi = q80_table[(rr["Category_L1"], rr["_Sales_Metric_Mode"])]
                    sd = parse_float(rr.get("Monthly_Sold_Num"))
                    if qi["q80"] is not None and sd is not None and sd >= qi["q80"]:
                        c += 1
                return c
            if q_val is None:
                return 0
            return sum(1 for rr in subset if (parse_float(rr.get("Monthly_Sold_Num")) or -1) >= q_val)

        tr_bs = count_bs(tr)
        te_bs = count_bs(te)
        prices = sorted(p for p in (parse_float(r.get("Sale_Price_Num")) for r in grp) if p is not None)
        med_price = percentile(prices, 0.50)

        warnings = []
        if len(tr) < min_n_q80:
            warnings.append("LOW_N_TRAIN_LT_30")
        if len(te) < 30:
            warnings.append("LOW_N_TEST_LT_30")
        combo_t = sum(1 for r in grp if r.get("Is_Combo_Pack") == "true")
        if combo_t < 30:
            warnings.append("SPARSE_COMBO_TRUE_LT_30")

        return {
            "Category_L1": cat_label,
            "Sales_Metric_Mode": mode_label,
            "Total_SKUs": str(len(grp)),
            "Train_SKUs": str(len(tr)),
            "Test_SKUs": str(len(te)),
            "Excluded_Unresolved_SKUs": str(len(ex)),
            "Unique_Families": str(len(fams)),
            "SKUs_Sold_Gt_0": str(sold_gt0),
            "Q80_Threshold_TRAIN": fmt_num(q_val, 2),
            "Q80_Status": q_status,
            "Train_Best_Seller_True": str(tr_bs),
            "Train_Best_Seller_Rate_Pct": fmt_num(tr_bs / len(tr) * 100, 2) if tr else "",
            "Test_Best_Seller_True": str(te_bs),
            "Test_Best_Seller_Rate_Pct": fmt_num(te_bs / len(te) * 100, 2) if te else "",
            "Median_Sale_Price": fmt_num(med_price, 0),
            "Has_Gift_True": str(sum(1 for r in grp if r.get("Has_Gift") == "true")),
            "Has_Promo_Text_Clean_True": str(sum(1 for r in grp if r.get("Has_Promo_Text_Clean") == "true")),
            "Is_Combo_Pack_True": str(combo_t),
            "Is_Combo_Pack_Null": str(sum(1 for r in grp if (r.get("Is_Combo_Pack") or "").strip() == "")),
            "Deep_Discount_30pct_True": str(sum(1 for r in grp if r.get("Deep_Discount_30pct") == "true")),
            "Is_Clearance_Sale_True": str(sum(1 for r in grp if r.get("Is_Clearance_Sale") == "true")),
            "In_Stock_True": str(sum(1 for r in grp if (r.get("Availability_Status") or "").upper() == "IN_STOCK")),
            "Sample_Warning_Flag": "; ".join(warnings) if warnings else "OK",
        }

    with path_2d.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=desc_fields)
        w.writeheader()
        for key in all_keys:
            qi = q80_table[key]
            w.writerow(summarize_group(key[0], key[1], grouped[key], qi["q80"], qi["status"]))
        w.writerow(summarize_group("ALL", "BY_CATEGORY_Q80", rows, None, "PER_CATEGORY_TRAIN_Q80"))

    # In báo cáo tổng hợp
    print("HOÀN TẤT BƯỚC 3 V3.1:")
    print(f"  -> {path_2b}")
    print(f"  -> {path_2c}")
    print(f"  -> {path_2d}")
    print(f"  Tổng SKU: {len(rows)} | Unique Family_ID: {len(fam_to_sets)} | Rò rỉ Family_ID giữa TRAIN/TEST: {len(leaked_fams)}")
    print(f"  Split: TRAIN={split_counts['TRAIN']} | TEST={split_counts['TEST']} | EXCLUDED_UNRESOLVED={split_counts['EXCLUDED_UNRESOLVED']}")
    print(f"  Best-Seller Q80: TRAIN_TRUE={bs_counts[('TRAIN', 'true')]}, TEST_TRUE={bs_counts[('TEST', 'true')]}")
    print("  Ngưỡng Q80 học trên TRAIN:")
    for key in all_keys:
        qi = q80_table[key]
        print(f"    {key[0]:5s} | n_train={qi['n_train']:4d} | Q80={fmt_num(qi['q80'], 2):>6s} | {qi['status']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Tạo 2b/2c/2d V3.1 từ 2_preprocessing_Hasaki_Cleaned.csv")
    parser.add_argument("--input", type=Path, default=Path("2_preprocessing_Hasaki_Cleaned.csv"))
    parser.add_argument("--out-dir", type=Path, default=Path("."))
    parser.add_argument("--train-ratio", type=float, default=0.80)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--min-n-q80", type=int, default=30)
    args = parser.parse_args()
    run(args.input, args.out_dir, args.train_ratio, args.seed, args.min_n_q80)
    return 0


if __name__ == "__main__":
    sys.exit(main())