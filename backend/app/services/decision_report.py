"""Vietnamese CSV for the decision history. The original API format remains available."""
import re
from datetime import datetime, timedelta, timezone

from app.services.constants import DISPLAY_NAMES, SMALL_SAMPLE_CATEGORIES

PROMOTIONS = {
    "Has_Gift": "tặng quà",
    "Has_Promo_Text_Clean": "thông báo ưu đãi",
    "Deep_Discount_30pct": "giảm giá từ 30%",
    "Is_Combo_Pack": "bán theo bộ",
    "Is_Clearance_Sale": "xả hàng",
}
GROUPS = {"BLOCKED": "Bị chặn", "NEEDS_DATA": "Thiếu dữ liệu",
          "PRIORITY": "Ưu tiên xem xét", "REFERENCE_ONLY": "Tham khảo"}
DECISIONS = {"SELECTED": "Đã chọn", "ON_HOLD": "Tạm giữ", "NEEDS_INFO": "Cần bổ sung", "REJECTED": "Từ chối"}
OBJECTIVES = {"PROMOTION_SELECTION": "Lựa chọn khuyến mãi", "PORTFOLIO_ANALYSIS": "Phân tích danh mục",
              "POTENTIAL_SKU_DISCOVERY": "Khám phá SKU tiềm năng", "NEW_PRODUCT_EVALUATION": "Đánh giá sản phẩm mới",
              "WHAT_IF_ANALYSIS": "So sánh kịch bản"}
SOURCES = {"OOF_TRAIN": "Đánh giá chéo", "TEST": "Mẫu kiểm tra",
           "LIVE_INFERENCE": "Đánh giá trực tiếp", "SCENARIO": "Theo kịch bản"}


def _title(raw):
    names = [PROMOTIONS[k] for k in re.findall("|".join(PROMOTIONS), str(raw))]
    if not names:
        return ""
    if names[0] == "thông báo ưu đãi":
        names[0] = "hiển thị thông báo ưu đãi"
    return " và ".join(filter(None, [", ".join(names[:-1]), names[-1]])).capitalize()


def _local_date(raw):
    if not raw:
        return ""
    stamp = datetime.fromisoformat(raw)
    if not stamp.tzinfo:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone(timedelta(hours=7))).strftime("%d/%m/%Y %H:%M:%S")


def _cell(value):
    if isinstance(value, (list, dict)):
        return ""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_business_rows(writer, rows):
    writer.writerow(["Mã quyết định", "Thời điểm (giờ Việt Nam)", "SKU", "Sản phẩm", "Ngành hàng",
                     "Giá bán (đ)", "Giá gốc (đ)", "Tương đồng (điểm trên 100)", "Nguồn điểm", "Mục tiêu",
                     "Hình thức khuyến mãi", "Phạm vi", "Số sản phẩm bán chạy", "Cỡ mẫu", "Tỷ lệ bán chạy",
                     "Nhóm phương án", "Quyết định", "Lý do", "Ghi chú", "Người quyết định", "Mã danh sách",
                     "Đợt dữ liệu", "Phiên bản mô hình", "Mã đánh giá", "Mã kịch bản", "Mã luật", "Lưu ý mẫu TEST"])
    for row in rows:
        evidence = row.get("evidence_json") or {}
        rule = evidence.get("rule")
        rule = rule if isinstance(rule, dict) else {}
        score = evidence.get("similarity_score_oof")
        rate = rule.get("confidence")
        scope = rule.get("scope")
        actor = re.sub(r"(?i)\s*\(demo\)", "", row.get("decided_by") or "")
        actor = {"Marketing Manager": "Quản lý Marketing", "Category Manager": "Quản lý Danh mục"}.get(actor, actor)
        sample = evidence.get("test_sample", SMALL_SAMPLE_CATEGORIES.get(row["category_code"]))
        values = [
            row["id"], _local_date(row.get("decided_at")), row.get("sku"), row.get("product_name"),
            DISPLAY_NAMES.get(row.get("category_code")), evidence.get("sale_price"), evidence.get("market_price"),
            f"{100*score:.1f}".replace(".", ",") if isinstance(score, (float, int)) else "",
            SOURCES.get(row["score_source"]), OBJECTIVES.get(row["objective"]),
            _title(rule.get("antecedents") or evidence.get("antecedents")),
            "Toàn danh mục" if scope == "ALL_TRAIN" else DISPLAY_NAMES.get(rule.get("category_code")),
            evidence.get("seller_count"), evidence.get("sample_count"),
            f"{rate:.2%}".replace(".", ",") if isinstance(rate, (float, int)) else "",
            GROUPS.get(row["option_group"]), DECISIONS.get(row["decision_status"]), row.get("rationale"),
            row.get("note"), actor, row.get("shortlist_id"), row["run_id"], row["model_version"],
            row.get("evaluation_id"), row.get("scenario_id"), row.get("selected_rule_id"),
            f"Mẫu TEST nhỏ ({sample} SKU)" if sample is not None and sample < 30 else "",
        ]
        writer.writerow([_cell(value) for value in values])
