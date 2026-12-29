# 13. Acceptance Criteria & Test Cases — HASAKI DSS V1.0

| Thuộc tính | Giá trị |
| --- | --- |
| Phiên bản | `V1.0 — Official Source of Truth` |
| Tiêu chí nghiệm thu | **`AC-01` → `AC-14`** |
| Kịch bản UAT nghiệp vụ | **`UAT-01` → `UAT-10`** |
| Kiểm thử tự động hiện có | `backend/tests/test_dss_v1.py` — **`5 passed, 1 warning in 21.03s`** (`pytest 8.3.4`, Python `3.11.7`) |

---

## 1. Tiêu chí nghiệm thu (`AC-01` → `AC-14`)

| AC ID | Nội dung tiêu chí nghiệm thu | Func ID | Approval Status | Verification Status |
| --- | --- | --- | --- | --- |
| `AC-01` | SKU `223600010` (Senka) được xếp Nhóm 1 **"Ưu tiên xem xét"** với `R_044` (`CANDIDATE`, `FEASIBLE`) | `F08`, `F12` | `APPROVED` | Needs dedicated pytest |
| `AC-02` | SKU `422217969` (Torriden) trả đồng thời `R_043` (Nhóm 1, cần xác nhận ngân sách) và `R_044` (Nhóm 2 `CONDITIONAL` do thiếu giá gốc) | `F08`, `F12` | `APPROVED` | Needs dedicated pytest |
| `AC-03` | SKU đủ 100% Antecedent hiện tại được gắn đúng `MATCHED` | `F08` | `APPROVED` | Needs dedicated pytest |
| `AC-04` | Luật `EXPLORATORY` / `DIRECTION_FLIP_ON_TEST` luôn vào Nhóm 3 (`REFERENCE_ONLY`) | `F07`, `F12` | `APPROVED` | Needs dedicated pytest |
| `AC-05` | KPI Dashboard tách rõ Tổng High (`1.734`) và Tiềm năng ưu tiên (`1.076`) | `F01a`, `F05` | `APPROVED` | **`PASS`** (`test_cp21_dashboard_real_kpis`) |
| `AC-06` | Shortlist `IN_STOCK` chỉ chứa SKU còn hàng; sau `SHARED` khóa sửa danh sách SKU gốc | `F06a/b` | `APPROVED` | **`PASS`** (`test_cp26_blocks_out_of_stock_in_shortlist`) |
| `AC-07` | `20` SKU `C3` đang `IN_STOCK` không bị chặn cứng chỉ vì `Cluster_Tier1 = 3` | `F04a`, `F08` | `APPROVED` | Needs dedicated pytest |
| `AC-08` | What-if chạy Baseline (`LIVE_INFERENCE`) và Scenario (`SCENARIO`) cùng `Model_Version` | `F11a/b` | `CONDITIONAL` | **`PASS (CP-15 validation)`**; add Delta test |
| `AC-09` | Lỗi load `.joblib` khóa Luồng B (`503`), không tự refit, Luồng A vẫn chạy bình thường | `F18a` | `APPROVED` | Needs mock-failure pytest |
| `AC-10` | `Decision_Record` lưu bất biến kèm `Run_ID`, `Model_Version`, `Score_Source`, `Evidence` | `F13`, `F14a` | `APPROVED` | Needs dedicated pytest |
| `AC-11` | SP mới có `Is_Best_Seller = NULL` vẫn đi trọn luồng đánh giá | `F09`, `F10` | `CONDITIONAL` | **`PASS`** (`test_flow_b_new_product_and_cp15_what_if`) |
| `AC-12` | Không có SKU/luật phù hợp trả thông báo rỗng lịch sự, không ép đề xuất khuyến mãi | `F12` | `APPROVED` | Needs UI check |
| `AC-13` | JOIN `2_preprocessing` ↔ `3_final_data_2` giữ đúng `34.765` dòng strategy grain | `F07` | `APPROVED` | Verified in data audit |
| `AC-14` | Backend trả `401/403` khi gọi sai quyền RBAC hoặc Object-level | `F00b` | `APPROVED` | **`PASS`** (`test_health_and_auth_required`, `test_cp34`) |

---

## 2. Bộ Test Case UAT nghiệp vụ (`UAT-01` → `UAT-10`)

> **Trung thực trạng thái:** Các UAT chưa được User ký nghiệm thu trên giao diện cuối vẫn ghi **`NOT TESTED`**; cột Automated note chỉ rõ phần API nào đã `PASS` bằng `pytest`.

| UAT ID | BR ID | Func ID | Kịch bản | Test Data | Expected Result | Priority | UAT Status | Automated API Note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `UAT-01` | `BR-02` | `F01a` | Kiểm tra KPI Dashboard khớp số liệu thật | `6.953` SKU | Hiện `6.953 / 5.494 / 1.459 / 1.372 / 1.076 / 55` | `P0` | `NOT TESTED` | API `PASS` (`test_cp21`) |
| `UAT-02` | `BR-07` | `F08`, `F12` | Kiểm tra `COLLECT` trên SKU `422217969` | SKU `422217969` | Hiện đồng thời `R_043` (Nhóm 1) và `R_044` (Nhóm 2) | `P0` | `NOT TESTED` | Pending pytest |
| `UAT-03` | `BR-07` | `F08`, `F12` | Kiểm tra SKU khả thi `223600010` | SKU `223600010` | `R_044` nằm Nhóm 1, gợi ý bật `Has_Gift` | `P0` | `NOT TESTED` | Pending pytest |
| `UAT-04` | `BR-04` | `F08` | Kiểm tra SKU hết hàng `422447916` | SKU `422447916` | Vẫn xem được cụm & điểm; đề xuất đẩy bán `BLOCKED` | `P0` | `NOT TESTED` | Pending pytest |
| `UAT-05` | `BR-06` | `F06a/b/c` | Phối hợp Shortlist `CAT → MKT` | `223600010`, `422217969` | Đúng 6 trạng thái, khóa sửa SKU sau `SHARED` | `P0` | `NOT TESTED` | `CP-26` API `PASS` |
| `UAT-06` | `BR-09` | `F13`, `F14a` | Lưu quyết định `ON_HOLD / REJECTED` | SKU bất kỳ | Lưu đầy đủ `Decision_Record` + `Run_ID`/`Model_Ver` | `P0` | `NOT TESTED` | Pending pytest |
| `UAT-07` | `BR-12` | `F16` | Import bộ file lệch `Run_ID` | Bộ file lỗi | Chặn kích hoạt, bản `ACTIVE` cũ giữ nguyên | `P0` | `NOT TESTED` | Pending staging API |
| `UAT-08` | `BR-01` | `F00b` | Kiểm tra RBAC API backend | MKT token | `POST /shortlists` hoặc `/admin/*` trả `403 Forbidden` | `P0` | `NOT TESTED` | API `PASS` (`test_cp34`) |
| `UAT-09` | `BR-10` | `F09`, `F10` | Đánh giá SP mới (Luồng B) | Input `C4` hợp lệ | Trả cụm + `LIVE_INFERENCE`, `BS=NULL` | `P1` | `NOT TESTED` | API `PASS` |
| `UAT-10` | `BR-11` | `F11a/b` | What-if trên SKU `223600010` | Bật `Has_Gift=True` | Cùng pipeline Baseline/Scenario, hiện Delta | `P1` | `NOT TESTED` | `CP-15` API `PASS` |

---

## 3. Bộ test tự động hiện có (`backend/tests/test_dss_v1.py`)

5 test đã chạy và **`PASSED`** trên Windows `.venv` Python `3.11.7` / `pytest 8.3.4`:
1. `test_health_and_auth_required`
2. `test_cp21_dashboard_real_kpis`
3. `test_cp34_rbac_blocks_mkt_creating_shortlist`
4. `test_cp26_blocks_out_of_stock_in_shortlist`
5. `test_flow_b_new_product_and_cp15_what_if`

### Backlog test đề xuất cho OpenCode + DeepSeek
- Bổ sung pytest cho **3 Golden SKUs** (`223600010`, `422217969`, `422447916`) kiểm tra chính xác `R_043`, `R_044`, `COLLECT`, và `BLOCKED`.
- Bổ sung pytest cho **optimistic lock `409`** (`CP-35`) trên `PATCH /api/v1/shortlists/{id}/status`.
- Bổ sung pytest mock lỗi load `.joblib` xác nhận trả `503` mà Luồng A vẫn trả `200` (`AC-09` / `CP-02`).
- Bổ sung Playwright E2E cho luồng đăng nhập `S14` → `S01` → `S02/S03` → `S06` → `S09/S10` → `S12/S13`.
