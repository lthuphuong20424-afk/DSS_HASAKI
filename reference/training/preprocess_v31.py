#!/usr/bin/env python3
"""
Tiền xử lý dữ liệu thô Hasaki Schema V3.1:
  1_raw_hasaki_products.csv -> 2_preprocessing_Hasaki_Cleaned.csv

Các bước xử lý chính:
  1. Chuẩn hóa khoảng trắng / tab / newline cho Product_Name và các cột text.
  2. Tách banner chung toàn sàn "Nhập HASAKIAPP..." khỏi Bill_Promo_Text,
     tạo Bill_Promo_Text_Clean và tính lại Has_Promo_Text_Clean.
  3. Tính lại Discount_Percent từ (Market_Price_Raw - Sale_Price_Raw) / Market_Price_Raw * 100
     (giữ NULL/rỗng nếu thiếu Market_Price_Raw; tuyệt đối không ép NULL thành 0).
     Gắn cờ Discount_Mismatch_Flag (lệch > 2% so với Discount_Raw) và Deep_Discount_30pct (>= 30%).
  4. Khôi phục Is_Clearance_Sale = true cho các dòng có Category_L3 == 'Clearance Sale'.
  5. Gắn cờ cảnh báo mô hình theo audit V3.1:
     - Branch_Availability_Rate_Raw & Branch_Stock_Is_Capped_30 (API chặn trần ở 30/353)
     - NowFree_Equals_InStock_Flag (đa cộng tuyến 100% giữa Has_NowFree_2H và Availability_Status)
     - Review_Exclude_SKU_Model (Review_Scope == 'PRODUCT_TOTAL')
     - Giữ nguyên NULL cho Is_Combo_Pack, Variant_Label, Has_NowFree_2H, Branches_*.

Cách chạy trên Windows PowerShell:
  python preprocess_v31.py
  # hoặc chỉ định đường dẫn cụ thể:
  python preprocess_v31.py --input data\\runs\\<RUN_ID>\\1_raw_hasaki_products.csv --output data\\runs\\<RUN_ID>\\2_preprocessing_Hasaki_Cleaned.csv
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

HASAKIAPP_RE = re.compile(r"nhập\s+hasakiapp\b[^|]*", re.IGNORECASE)
MULTISPACE_RE = re.compile(r"\s+")


def clean_text(value: Optional[str]) -> str:
    """Xóa tab/newline thừa, gộp nhiều khoảng trắng liên tiếp và strip 2 đầu."""
    if value is None:
        return ""
    return MULTISPACE_RE.sub(" ", value).strip()


def parse_float(value: Optional[str]) -> Optional[float]:
    """Chuyển chuỗi sang float; trả về None nếu rỗng hoặc không hợp lệ (giữ NULL)."""
    s = (value or "").strip()
    if s == "":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def bool_str(val: Optional[bool]) -> str:
    if val is None:
        return ""
    return "true" if val else "false"


def strip_hasakiapp_banner(raw_text: str) -> tuple[str, bool]:
    """
    Tách các phân đoạn chứa 'Nhập HASAKIAPP...' phân cách bởi dấu '|'.
    Trả về: (bill_promo_clean, had_hasakiapp_banner).
    """
    if not raw_text:
        return "", False
    parts = [clean_text(p) for p in raw_text.split("|") if clean_text(p)]
    kept: list[str] = []
    had_banner = False
    for p in parts:
        if HASAKIAPP_RE.search(p):
            had_banner = True
        else:
            kept.append(p)
    return " | ".join(kept), had_banner


def fmt_num(val: Optional[float], decimals: int = 2) -> str:
    if val is None:
        return ""
    if decimals == 0:
        return str(int(round(val)))
    return f"{val:.{decimals}f}"


def preprocess(input_path: Path, output_path: Path) -> dict[str, int]:
    if not input_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file đầu vào: {input_path}")

    stats: Counter[str] = Counter()

    with input_path.open("r", encoding="utf-8-sig", newline="") as fin:
        reader = csv.DictReader(fin)
        if not reader.fieldnames:
            raise ValueError("File CSV đầu vào không có dòng header.")
        raw_fields = list(reader.fieldnames)

        extra_fields = [
            "Product_Name_Was_Trimmed",
            "Has_HASAKIAPP_Banner",
            "Bill_Promo_Text_Clean",
            "Has_Promo_Text_Clean",
            "Sale_Price_Num",
            "Market_Price_Num",
            "Monthly_Sold_Num",
            "Discount_Percent",
            "Discount_Source",
            "Discount_Mismatch_Flag",
            "Deep_Discount_30pct",
            "Is_Clearance_Sale_Source",
            "Branch_Availability_Rate_Raw",
            "Branch_Stock_Is_Capped_30",
            "NowFree_Equals_InStock_Flag",
            "Review_Exclude_SKU_Model",
        ]
        out_fields = raw_fields + [c for c in extra_fields if c not in raw_fields]

        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8-sig", newline="") as fout:
            writer = csv.DictWriter(fout, fieldnames=out_fields)
            writer.writeheader()

            for row in reader:
                stats["total_rows"] += 1

                # 1. Strip & normalize text columns
                orig_name = row.get("Product_Name") or ""
                cleaned_name = clean_text(orig_name)
                name_trimmed = orig_name != cleaned_name
                if name_trimmed:
                    stats["product_name_trimmed"] += 1
                row["Product_Name"] = cleaned_name

                for text_col in ("Brand_Name", "Category_L2", "Category_L3", "Gift_Text", "Variant_Label"):
                    if text_col in row:
                        row[text_col] = clean_text(row.get(text_col))

                # 2. Tách banner chung HASAKIAPP & tính lại Has_Promo_Text_Clean
                raw_bill_promo = row.get("Bill_Promo_Text") or ""
                promo_clean, had_app = strip_hasakiapp_banner(raw_bill_promo)
                has_promo_clean = promo_clean != ""
                if had_app:
                    stats["had_hasakiapp"] += 1
                if has_promo_clean:
                    stats["has_promo_clean_true"] += 1
                else:
                    stats["has_promo_clean_false"] += 1

                # 3. Tính lại Discount_Percent (giữ NULL nếu thiếu Market_Price_Raw)
                sale_price = parse_float(row.get("Sale_Price_Raw"))
                market_price = parse_float(row.get("Market_Price_Raw"))
                discount_raw = parse_float(row.get("Discount_Raw"))
                monthly_sold = parse_float(row.get("Monthly_Sold_Raw"))

                discount_pct: Optional[float] = None
                discount_source = "MISSING_MARKET_PRICE"
                discount_mismatch: Optional[bool] = None
                deep_discount: Optional[bool] = None

                if sale_price is not None and market_price is not None and market_price > 0:
                    discount_pct = (market_price - sale_price) / market_price * 100.0
                    # Không để giá trị âm do sai số làm tròn nếu market_price == sale_price
                    if abs(discount_pct) < 1e-9:
                        discount_pct = 0.0
                    discount_source = "RECOMPUTED_FROM_PRICES"
                    deep_discount = discount_pct >= 30.0
                    if discount_raw is not None:
                        discount_mismatch = abs(discount_pct - discount_raw) > 2.0
                        if discount_mismatch:
                            stats["discount_mismatch_gt_2pct"] += 1
                    if deep_discount:
                        stats["deep_discount_30pct"] += 1
                else:
                    stats["discount_null_no_market_price"] += 1

                # 4. Khôi phục Is_Clearance_Sale từ Category_L3
                cat_l3 = (row.get("Category_L3") or "").strip().lower()
                raw_clearance = (row.get("Is_Clearance_Sale") or "").strip().lower()
                if raw_clearance in ("true", "1", "yes"):
                    row["Is_Clearance_Sale"] = "true"
                    clearance_source = "RAW_FLAG"
                    stats["clearance_true"] += 1
                elif cat_l3 == "clearance sale":
                    row["Is_Clearance_Sale"] = "true"
                    clearance_source = "CATEGORY_L3_CLEARANCE_SALE"
                    stats["clearance_restored_from_l3"] += 1
                    stats["clearance_true"] += 1
                else:
                    row["Is_Clearance_Sale"] = "false"
                    clearance_source = "DEFAULT_FALSE"
                    stats["clearance_false"] += 1

                # 5. Các cờ kiểm soát chất lượng cho bước mô hình hóa V3.1
                br_in = parse_float(row.get("Branches_In_Stock"))
                br_tot = parse_float(row.get("Branches_Total"))
                br_rate: Optional[float] = None
                br_capped: Optional[bool] = None
                if br_in is not None and br_tot is not None and br_tot > 0:
                    br_rate = br_in / br_tot
                    br_capped = br_in >= 30
                    if br_capped:
                        stats["branch_capped_30"] += 1

                nowfree = (row.get("Has_NowFree_2H") or "").strip().lower()
                avail = (row.get("Availability_Status") or "").strip().upper()
                if nowfree == "" or avail == "":
                    nowfree_eq_instock: Optional[bool] = None
                else:
                    nowfree_eq_instock = (nowfree == "true" and avail == "IN_STOCK") or (
                        nowfree == "false" and avail == "OUT_OF_STOCK"
                    )

                review_scope = (row.get("Review_Scope") or "").strip().upper()
                review_exclude = review_scope == "PRODUCT_TOTAL"

                # Đếm NULL giữ nguyên ở các cột nhạy cảm
                if (row.get("Is_Combo_Pack") or "").strip() == "":
                    stats["combo_null_preserved"] += 1
                if (row.get("Collection_Status") or "").strip() == "PARTIAL":
                    stats["partial_rows"] += 1

                row["Product_Name_Was_Trimmed"] = bool_str(name_trimmed)
                row["Has_HASAKIAPP_Banner"] = bool_str(had_app)
                row["Bill_Promo_Text_Clean"] = promo_clean
                row["Has_Promo_Text_Clean"] = bool_str(has_promo_clean)
                row["Sale_Price_Num"] = fmt_num(sale_price, 0)
                row["Market_Price_Num"] = fmt_num(market_price, 0)
                row["Monthly_Sold_Num"] = fmt_num(monthly_sold, 0)
                row["Discount_Percent"] = fmt_num(discount_pct, 2)
                row["Discount_Source"] = discount_source
                row["Discount_Mismatch_Flag"] = bool_str(discount_mismatch)
                row["Deep_Discount_30pct"] = bool_str(deep_discount)
                row["Is_Clearance_Sale_Source"] = clearance_source
                row["Branch_Availability_Rate_Raw"] = fmt_num(br_rate, 4)
                row["Branch_Stock_Is_Capped_30"] = bool_str(br_capped)
                row["NowFree_Equals_InStock_Flag"] = bool_str(nowfree_eq_instock)
                row["Review_Exclude_SKU_Model"] = bool_str(review_exclude)

                writer.writerow(row)

    return dict(stats)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Tiền xử lý 1_raw_hasaki_products.csv -> 2_preprocessing_Hasaki_Cleaned.csv (V3.1)"
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("1_raw_hasaki_products.csv"),
        help="Đường dẫn tới 1_raw_hasaki_products.csv",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("2_preprocessing_Hasaki_Cleaned.csv"),
        help="Đường dẫn xuất 2_preprocessing_Hasaki_Cleaned.csv",
    )
    args = parser.parse_args()

    stats = preprocess(args.input, args.output)
    print(f"HOÀN TẤT TIỀN XỬ LÝ: {args.output}")
    print(f"  Tổng số dòng xử lý                : {stats.get('total_rows', 0)}")
    print(f"  Product_Name đã strip/chuẩn hóa   : {stats.get('product_name_trimmed', 0)}")
    print(f"  Dòng chứa banner HASAKIAPP        : {stats.get('had_hasakiapp', 0)}")
    print(f"  Has_Promo_Text_Clean = true       : {stats.get('has_promo_clean_true', 0)}")
    print(f"  Has_Promo_Text_Clean = false      : {stats.get('has_promo_clean_false', 0)}")
    print(f"  Discount lệch > 2% so với Raw     : {stats.get('discount_mismatch_gt_2pct', 0)}")
    print(f"  Deep_Discount_30pct = true        : {stats.get('deep_discount_30pct', 0)}")
    print(f"  Discount_Percent giữ NULL         : {stats.get('discount_null_no_market_price', 0)}")
    print(f"  Is_Clearance_Sale khôi phục từ L3 : {stats.get('clearance_restored_from_l3', 0)}")
    print(f"  Branches_In_Stock bị trần 30      : {stats.get('branch_capped_30', 0)}")
    print(f"  Is_Combo_Pack giữ nguyên NULL     : {stats.get('combo_null_preserved', 0)}")
    print(f"  Dòng PARTIAL (giữ nguyên cờ)      : {stats.get('partial_rows', 0)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
