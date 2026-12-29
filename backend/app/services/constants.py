"""Shared business constants for HASAKI DSS V1.0."""

EX_01_DISCLAIMER = (
    "Số liệu dựa trên snapshot Hasaki.vn ngày 24–25/12/2026; mô hình hỗ trợ phân tích "
    "tương đồng & đồng xuất hiện thống kê, không phải dự báo doanh số hay kết luận nhân quả."
)

CATEGORY_NAMES: dict[str, str] = {
    "C4": "Chăm sóc da mặt",
    "C23": "Trang điểm",
    "C96": "Chăm sóc cơ thể",
    "C12": "Chăm sóc tóc & da đầu",
    "C103": "Nước hoa",
    "C2049": "Thực phẩm chức năng",
    "C156": "Phụ kiện làm đẹp",
    "ALL": "Toàn danh mục",
}

# Public v1 names above are kept for compatibility. Display labels below follow
# the supplied category_map.csv without recoding snapshots or trained features.
DISPLAY_NAMES: dict[str, str] = {
    "C4": "Chăm sóc da mặt",
    "C23": "Trang điểm",
    "C96": "Chăm sóc tóc và da đầu",
    "C12": "Chăm sóc cơ thể",
    "C103": "Nước hoa",
    "C2049": "Chăm sóc cá nhân",
    "C156": "Thực phẩm chức năng",
    "ALL": "Toàn danh mục",
}

VALID_CATEGORIES = ("C4", "C23", "C96", "C12", "C103", "C2049", "C156")
SMALL_SAMPLE_CATEGORIES = {"C156": 13, "C103": 29}

OPTION_GROUPS = ("BLOCKED", "REFERENCE_ONLY", "NEEDS_DATA", "PRIORITY")
OPTION_GROUP_ORDER = {"BLOCKED": 0, "REFERENCE_ONLY": 1, "NEEDS_DATA": 2, "PRIORITY": 3}

OPTION_GROUP_LABELS_VI = {
    "BLOCKED": "Bị chặn đẩy bán (OUT_OF_STOCK)",
    "REFERENCE_ONLY": "Tham khảo (mẫu nhỏ / đảo chiều TEST)",
    "NEEDS_DATA": "Có điều kiện / Thiếu dữ liệu",
    "PRIORITY": "Ưu tiên xem xét",
}

ALTERNATIVE_GROUP_BY_OPTION = {
    "PRIORITY": "PRIORITY",
    "NEEDS_DATA": "CONDITIONAL",
    "REFERENCE_ONLY": "REFERENCE_ONLY",
    "BLOCKED": "NOT_APPLICABLE",
}

DECISION_OBJECTIVES = (
    "PORTFOLIO_ANALYSIS",
    "POTENTIAL_SKU_DISCOVERY",
    "PROMOTION_SELECTION",
    "NEW_PRODUCT_EVALUATION",
    "WHAT_IF_ANALYSIS",
)
DECISION_STATUSES = ("SELECTED", "REJECTED", "ON_HOLD", "NEEDS_INFO")
SCORE_SOURCES = ("OOF_TRAIN", "TEST", "LIVE_INFERENCE", "SCENARIO")

SHORTLIST_STATUSES = ("DRAFT", "SHARED", "IN_REVIEW", "NEEDS_INFO", "COMPLETED", "ARCHIVED")
SHORTLIST_STATUS_VI = {
    "DRAFT": "Nháp",
    "SHARED": "Đã chia sẻ",
    "IN_REVIEW": "Đang rà soát",
    "NEEDS_INFO": "Cần bổ sung",
    "COMPLETED": "Hoàn tất",
    "ARCHIVED": "Lưu trữ",
}
SHORTLIST_ITEM_STATUSES = ("PENDING", "IN_REVIEW", "NEEDS_INFO", "DECIDED", "REJECTED", "ON_HOLD")
