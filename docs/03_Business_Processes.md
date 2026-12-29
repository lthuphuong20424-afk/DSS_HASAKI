# 03. Business Processes — HASAKI DSS V1.0

| Thuộc tính | Giá trị |
| --- | --- |
| Phiên bản | `V1.0 — Official Source of Truth` |
| Số nghiệp vụ cốt lõi | **`8` nghiệp vụ (`BP-01` → `BP-08`)** — đã tách `NV6` thành `NV6/NV7/NV8` theo **`CP-05`** |
| Quy tắc luồng ngoại lệ | Đáp ứng đầy đủ **`CP-14`**, **`CP-15`** và **`CP-24`** |

---

## 1. Danh mục 8 Nghiệp vụ cốt lõi (`BP-01` → `BP-08`)

| BP ID | Tên nghiệp vụ | Mục đích | Actor | Trigger | Input chính | Output chính | Approval Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `BP-01` | Phân tích danh mục & phân khúc | Hiểu cơ cấu 7 ngành theo 5 cụm T1 & 14 cụm T2 | CAT (phối hợp MKT) | Định kỳ / đầu kỳ | `2_preprocessing`, `3_final_data_1` | Báo cáo phân khúc & nhóm ưu tiên | `APPROVED` |
| `BP-02` | Khám phá SKU tiềm năng | Tìm mã chưa bán chạy nhưng tương đồng cao & còn hàng | CAT | Cần đẩy bán | `oof_predictions`, `3_final_data_1` | Danh sách SKU tiềm năng (`1.076` SKU V3.1) | `APPROVED` |
| `BP-03` | Phối hợp Shortlist & Khuyến mãi | Bàn giao danh sách SKU và đối chiếu luật Apriori động | CAT ↔ MKT | Shortlist `SHARED` | Shortlist, `3c_apriori_rules` | `Shortlist_Item` kèm 4 nhóm phương án | `APPROVED` |
| `BP-04` | Đánh giá sản phẩm mới (Luồng B) | Ước lượng cụm & độ tương đồng khi chưa có nhãn bán chạy | CAT | Trước mở bán mã mới | `models/*.joblib`, `metadata`, `3c` | `Decision_Result` (`Is_Best_Seller=NULL`) | `CONDITIONAL` (Phase 0 PASS) |
| `BP-05` | Mô phỏng kịch bản What-if (Luồng B) | So sánh Baseline vs Scenario trên cùng pipeline | MKT | Cân nhắc đổi giá/KM | SKU gốc + thuộc tính đổi + models | Delta Score, Cluster & Rule Change | `CONDITIONAL` (Phase 0 PASS) |
| `BP-06` | Lưu & Quản lý lịch sử quyết định | Lưu bất biến lựa chọn/từ chối/tạm giữ kèm căn cứ | CAT, MKT | Chốt phương án | `Decision_Result` + Note | `Decision_Record` (`Run_ID`, `Model_Ver`) | `APPROVED` |
| `BP-07` | Báo cáo & Xuất kết quả phân tích | Xuất hồ sơ phục vụ họp/quản lý | CAT, MKT | Yêu cầu xuất | `Decision_Record` / Shortlist | CSV/Excel/PDF kèm cảnh báo khoa học `EX-01` | `APPROVED` |
| `BP-08` | Quản trị dữ liệu & phiên bản model | Kiểm định, kích hoạt an toàn & theo dõi model | ADM | Có đợt dữ liệu mới | `manifest`, CSV/XLSX, `metadata` | Active Version mới / Rollback nếu lỗi | `APPROVED` |

---

## 2. Sơ đồ End-to-End Hybrid DSS (Luồng A & Luồng B)

```mermaid
flowchart TD
    ADM["Administrator (ADM)"] --> BP08["BP-08: Nạp, Validate & Kích hoạt Data_Run V3.1.0"]
    BP08 -->|"ACTIVE"| DB["PostgreSQL Operational DB"]
    BP08 -->|"READY / UNAVAILABLE"| REG["Model Artifact Registry (.joblib)"]

    subgraph FLOW_A["Luồng A — Precomputed (6.953 SKU)"]
        DB --> BP01["BP-01: Phân tích danh mục & Phân khúc (S01-S04)"]
        BP01 --> BP02["BP-02: Khám phá SKU tiềm năng (S05: 1.076 SKU)"]
        BP02 --> BP03A["BP-03: CAT tạo Shortlist DRAFT -> SHARED (S06)"]
        BP03A --> BP03B["BP-03: MKT tiếp nhận IN_REVIEW & đối chiếu Apriori (S07-S08)"]
    end

    subgraph FLOW_B["Luồng B — Live Inference (Yêu cầu Model READY)"]
        REG --> BP04["BP-04: Đánh giá SP mới (S09, Is_Best_Seller=NULL)"]
        REG --> BP05["BP-05: Mô phỏng What-if (S10, Baseline vs Scenario)"]
    end

    BP03B --> ENGINE["DSS Engine dùng chung (11 thành phần, COLLECT + CP-20)"]
    BP04 --> ENGINE
    BP05 --> ENGINE

    ENGINE --> WS["S11: Decision Workspace (4 nhóm phương án + EX-01)"]
    WS --> BP06["BP-06: Lưu bất biến Decision_Record"]
    BP06 --> BP07["BP-07: Lịch sử & Xuất báo cáo (S12)"]
```

---

## 3. Swimlane phối hợp & Luồng ngoại lệ (`CP-14`, `CP-15`, `CP-24`)

### 3.1. Nguyên tắc trả kết quả đúng Workspace (`CP-24`)
- `CATEGORY_MANAGER` sau khi chạy `BP-02` hoặc `BP-04` luôn nhận kết quả tại Workspace của Category (`S05`/`S06`/`S09`/`S11`).
- `MARKETING_MANAGER` sau khi tiếp nhận Shortlist hoặc chạy `BP-05` luôn nhận kết quả tại Workspace của Marketing (`S06`/`S07`/`S10`/`S11`).
- `ADMINISTRATOR` thao tác kỹ thuật tại `S13`, không đi vào luồng sửa/chốt quyết định nghiệp vụ.

### 3.2. Phân tách luồng ngoại lệ độc lập (`CP-14` & `CP-15`)
1. **Ngoại lệ Model `UNAVAILABLE`:** Khóa riêng `S09` và `S10` với HTTP `503` + thông báo rõ ràng; **không** ảnh hưởng `S01–S08`, `S11–S13`.
2. **Ngoại lệ SP mới (`S09`):** Ngành ngoài 7 ngành hợp lệ hoặc giá bán sai → giữ người dùng tại `S09`, hiển thị lỗi validate (`DV-01` / `ME-01`).
3. **Ngoại lệ What-if (`S10` — `CP-15`):** Nếu `sale_price_num > market_price_num` hoặc SKU không tồn tại → trả HTTP `400` nêu rõ **`S10`**, giữ người dùng tại `S10` (**tuyệt đối không chuyển hướng về `S09`**).
4. **Ngoại lệ Shortlist `CP-26`:** Nếu `CAT` chọn SKU `OUT_OF_STOCK` vào Shortlist → chặn ngay khi tạo (`HTTP 400`), hiển thị mã SKU vi phạm.
5. **Ngoại lệ xung đột cập nhật `CP-35`:** Nếu `version` của Shortlist đã thay đổi bởi người dùng khác → trả `HTTP 409 Conflict`, yêu cầu tải lại trước khi lưu.

---

## 4. Vòng đời `Shortlist` (6 trạng thái — `CP-16`, `CP-27`)

```mermaid
stateDiagram-v2
    [*] --> DRAFT: CAT tạo Shortlist (IN_STOCK only, CP-26)
    DRAFT --> SHARED: CAT bấm Chia sẻ (>=1 SKU, khóa sửa SKU gốc SH-01)
    SHARED --> IN_REVIEW: MKT tiếp nhận
    IN_REVIEW --> NEEDS_INFO: MKT gửi câu hỏi/yêu cầu bổ sung
    NEEDS_INFO --> IN_REVIEW: CAT phản hồi comment
    IN_REVIEW --> COMPLETED: 100% item đạt DECIDED / REJECTED / ON_HOLD
    COMPLETED --> ARCHIVED: Đóng lưu trữ / chuyển đợt dữ liệu mới
    ARCHIVED --> [*]
```

| Entity | From State | To State | Điều kiện chuyển | Actor được phép |
| --- | --- | --- | --- | --- |
| `Shortlist` | `DRAFT` | `SHARED` | Có `>= 1` SKU `IN_STOCK` | `CATEGORY_MANAGER` (Owner) |
| `Shortlist` | `SHARED` | `IN_REVIEW` | Tiếp nhận danh sách | `MARKETING_MANAGER` (Assignee) |
| `Shortlist` | `IN_REVIEW` | `NEEDS_INFO` | Gửi yêu cầu bổ sung cho `>= 1` item | `MARKETING_MANAGER` |
| `Shortlist` | `NEEDS_INFO` | `IN_REVIEW` | Phản hồi hoàn tất | `CATEGORY_MANAGER` |
| `Shortlist` | `IN_REVIEW` | `COMPLETED` | 100% item ở `DECIDED`/`REJECTED`/`ON_HOLD` | `CATEGORY_MANAGER` hoặc `MARKETING_MANAGER` |
| `Shortlist` | `COMPLETED` | `ARCHIVED` | Đóng lưu trữ / chuyển đợt mới | Owner / Assignee |

---

## 5. Vòng đời `Data_Run` & `Model_Artifact`

| Entity | From State | To State | Điều kiện chuyển |
| --- | --- | --- | --- |
| `Data_Version` | `STAGING` | `VALIDATED` | Pass schema, PK, FK, uniqueness, khớp `Run_ID` & `Model_Version` (`VC-01`) |
| `Data_Version` | `VALIDATED` | `ACTIVE` | Admin kích hoạt trong **1 atomic transaction** |
| `Data_Version` | `ACTIVE` | `ARCHIVED` | Khi version mới được kích hoạt thay thế (giữ nguyên dữ liệu cho Shortlist/Decision cũ — `CP-34`) |
| `Data_Version` | `STAGING` | `FAILED` | Sai schema / lệch `Run_ID` / trùng khóa → rollback, giữ nguyên `ACTIVE` cũ |
| `Model_Artifact` | `UNAVAILABLE` | `READY` | Pass kiểm thử Live Inference (`Phase 0` — **đã PASS với `sklearn==1.6.1`**) |
| `Model_Artifact` | `READY` | `UNAVAILABLE` | Lỗi load `.joblib` hoặc mismatch checksum → khóa Luồng B (`CP-02`) |
