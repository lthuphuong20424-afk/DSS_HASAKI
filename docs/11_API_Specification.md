# 11. API Specification (REST / OpenAPI `/api/v1`) — HASAKI DSS V1.0

| Thuộc tính | Giá trị |
| --- | --- |
| Base URL (Local Dev) | `http://localhost:8000` |
| OpenAPI / Swagger UI | `http://localhost:8000/docs` |
| Authentication | `Authorization: Bearer <JWT_TOKEN>` (trừ `/health` & `/api/v1/auth/login`) |
| Định dạng lỗi chuẩn | `{"detail": "Thông báo tiếng Việt rõ ngữ cảnh (vd. S10 / CP-26)"}` |

---

## 1. Bảng tổng hợp Endpoints chính

| Nhóm | Method & Path | Quyền RBAC | Màn hình | Mã trạng thái | Ghi chú & Ràng buộc |
| --- | --- | --- | --- | --- | --- |
| **System** | `GET /health` | Public | — | `200` | Healthcheck server |
| **Auth** | `POST /api/v1/auth/login` | Public | `S14` | `200`, `401` | Body `{username, password}` → `{access_token, token_type, user}` |
| **Dashboard** | `GET /api/v1/dashboard/summary` | Any auth | `S01` | `200`, `401` | Trả KPI thật **`CP-21`**: `6953/5494/1459/1372/1734/1076/55` |
| **Catalog** | `GET /api/v1/products` | Any auth | `S02`, `S05` | `200`, `401` | Filter: `q`, `category_code`, `stock_status`, `cluster_t1`, `similarity_level`, `is_best_seller`, `limit`, `offset` |
| **Catalog** | `GET /api/v1/products/{product_id}` | Any auth | `S03` | `200`, `404` | Hồ sơ đầy đủ SKU + snapshot + prediction + 4 nhóm phương án DSS Engine |
| **Segments** | `GET /api/v1/clusters/summary` | Any auth | `S04` | `200` | Thống kê 5 cụm T1 & 14 cụm con T2 (không chặn `C3`) |
| **Rules** | `GET /api/v1/rules` | Any auth | `S07`, `S08` | `200` | Filter `scope`/`category_code`, `rule_tier`, `test_validation_status` (`55` luật) |
| **Shortlist** | `GET /api/v1/shortlists` | `CAT`, `MKT` | `S06` | `200` | Danh sách Shortlist kèm `version` (`CP-35`) |
| **Shortlist** | `POST /api/v1/shortlists` | **`CAT` only** | `S06` | `201`, `400`, `403` | **`CP-34`**: `MKT` → `403`. **`CP-26`**: chặn SKU `OUT_OF_STOCK` → `400` |
| **Shortlist** | `PATCH /api/v1/shortlists/{id}/status` | `CAT` / `MKT` | `S06` | `200`, `400`, `403`, `409` | Chuyển 6 trạng thái theo State Machine; check `version` (**`CP-35`** → `409`) |
| **Shortlist** | `POST /api/v1/shortlists/{id}/comments` | `CAT`, `MKT` | `S06`, `S11` | `201`, `403` | Comment thread `NEEDS_INFO` |
| **Decisions** | `POST /api/v1/decisions` | `CAT`, `MKT` | `S11` | `201`, `400`, `403` | Lưu bất biến `Decision_Record` kèm `run_id`, `model_version`, `score_source` |
| **Decisions** | `GET /api/v1/decisions` | Any auth | `S12` | `200` | Lịch sử quyết định (immutable) |
| **Reports** | `GET /api/v1/reports/decisions/export` | `CAT`, `MKT` | `S12` | `200`, `403` | Streaming CSV (đính kèm cảnh báo `EX-01`) |
| **Flow B** | `POST /api/v1/inference/new-product` | `CAT` (hoặc auth) | `S09` | `200`, `400`, `503` | Yêu cầu Model `READY`; `Is_Best_Seller=NULL`, `score_source=LIVE_INFERENCE` |
| **Flow B** | `POST /api/v1/inference/what-if` | `MKT` (hoặc auth) | `S10` | `200`, `400`, `503` | **`CP-15`**: lỗi giá nêu rõ `S10` (HTTP `400`); cùng pipeline Baseline/Scenario |
| **Admin** | `GET /api/v1/admin/data-runs` | `ADM` only | `S13` | `200`, `403` | Liệt kê phiên bản dữ liệu & trạng thái model |
| **Admin** | `GET /api/v1/admin/users` | `ADM` only | `S13` | `200`, `403` | Quản lý tài khoản |
| **Admin** | `PATCH /api/v1/admin/users/{id}/toggle-active` | `ADM` only | `S13` | `200`, `403` | Khóa / mở khóa tài khoản |
| **Admin** | `GET /api/v1/admin/audit-logs` | `ADM` only | `S13` | `200`, `403` | Nhật ký hệ thống bất biến |
| **Admin** | `POST /api/v1/admin/data-versions/import` | `ADM` only | `S13` | `200`, `400`, `403` | **`PENDING (Phase 3 hardening)`**: upload/staging/validate/atomic activate |

---

## 2. Hợp đồng Payload mẫu (JSON)

### `POST /api/v1/inference/new-product` (`S09`)
```json
{
  "product_name": "Test Sunscreen",
  "category_code": "C4",
  "sale_price_num": 165000,
  "market_price_num": 240000,
  "is_in_stock": true,
  "has_gift": true,
  "has_promo_text_clean": false,
  "is_combo_pack": false,
  "is_clearance_sale": false
}
```
Response (`200 OK`): trả `score_source: "LIVE_INFERENCE"`, `is_best_seller_q80: null`, `similarity_score` (`0–1`), `similarity_level` (`LOW`/`MEDIUM`/`HIGH`), `cluster_t1`, `cluster_t2`, `options` (4 nhóm `CP-20`).

### `POST /api/v1/inference/what-if` (`S10` — kiểm tra `CP-15`)
```json
{
  "product_id": "102959",
  "sale_price_num": 300000,
  "market_price_num": 200000
}
```
Response (`400 Bad Request`): `{"detail": "... [S10] Giá bán không được lớn hơn giá thị trường ..."}`.
