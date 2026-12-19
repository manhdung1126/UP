# Báo cáo kiểm thử, bảo mật và hiệu năng Tuần 15

Đối chiếu [SOA-report-T15.pdf](requirements/SOA-report-T15.pdf) · Mốc chốt: 16/12/2026 (`hieu/integrate-camera-ai`, 80 API, migration `0007`).

## 1. Kiểm thử tự động và độ phủ mã nguồn

Môi trường chạy: Docker Linux (`python:3.13-slim`, `postgres:17.7-alpine`), DB kiểm thử riêng `up_week13_test`.

| Hạng mục | Kết quả | Thời gian | Bằng chứng |
| --- | --- | ---: | --- |
| Pytest (`backend/tests` + `backend/unit_tests`) | 263 passed, 0 failed, 1 warning | 89,95 s | [pytest-coverage.txt](evidence/week15-final/pytest-coverage.txt) |
| Branch coverage (`backend/app`, ngưỡng 80%) | **89%** (4.524 stmts, 1.190 branches) | cùng lượt | [pytest-coverage.txt](evidence/week15-final/pytest-coverage.txt) |
| Bộ test bảo mật + vòng đời | 18 passed, 0 failed | 3,21 s | [security-lifecycle.txt](evidence/week15-final/security-lifecycle.txt) |
| Contract (`check_contract.py`) | 80/80 khớp, 0 khác biệt | < 2 s | [contract.txt](evidence/week15-final/contract.txt) |
| Spectral OpenAPI Lint (6.17.1) | 0 lỗi, 0 cảnh báo | < 2 s | [spectral.txt](evidence/week15-final/spectral.txt) |
| Frontend (`node --test`) | 17 passed, 0 failed | 0,11 s | [frontend-tests.txt](evidence/week15-final/frontend-tests.txt) |
| Live Docker endpoints | `/healthz`, `/ready`, `/docs`, `/` = HTTP 200 | tức thì | `curl` trực tiếp |

- **Module phủ cao (>= 90%):** 7 file đạt 100%, `demo_membership` (99%), `reusable` (99%), `ai_fallback` (98%), `repair` (97%), `week_schedule` (96%), `identity` (95%), `ai_queue` và `plans` (94%), `common` và `nutrition` (93%), `planner` và `seed` (92%), `ai` (91%), `rescue` (90%).
- **Phần chưa kiểm thử / phủ thấp:** `asgi.py` (0%, 4 dòng khởi chạy Uvicorn), `request_schedule.py` (44%, câu tiếng Việt mở rộng), `main.py` (71%, nhánh env/static), `observability.py` (75%), `catalog.py` (77%); AI trong CI dùng `MockTransport`, chưa chạy pilot thực tế.

## 2. Đánh giá bảo mật (Security review)

| Hạng mục | Biện pháp và bằng chứng | Rủi ro / Khuyến nghị |
| --- | --- | --- |
| Authentication | JWT kiểm `iss`/`aud`/`exp`; refresh token hash + revoke theo family; cookie `HttpOnly` + `SameSite=strict`; MCP token scoped (`403` trên route quản trị) | Chưa xoay khóa JWT tự động |
| Authorization (BOLA) | Lọc theo `user_id` từ JWT; user B đọc tài nguyên hoặc Timeline của A trả `404` (`test_cross_user_private_resources`) | Giữ rule kiểm owner khi thêm endpoint |
| Input validation | Giới hạn body 256 KiB, chặn JSON lỗi/trường lạ/`NaN`, Timeline <= 7 ngày / 500 khối, fail-closed với dữ liệu dị ứng chưa kiểm chứng | Chưa pentest ngoài nhóm |
| Sensitive data & Log | JSON log ẩn token/mật khẩu/prompt; header `Cache-Control: private, no-store, no-transform`, `nosniff`; backup quyền `0600` | Mã hóa backup ở lớp lưu trữ khi deploy |
| Rate limit & CORS | 30 req/phút/IP/path (`429` + `Retry-After`); không CORS wildcard; chỉ tin proxy trong `UP_TRUSTED_PROXY_IPS` | Chuyển sang Redis trước khi chạy nhiều worker |
| Concurrency & Recovery | Khóa `PlanningContext`, ETag `If-Match`, `Idempotency-Key` replay; backup/rehearse đủ 23 bảng và thu hồi session khi restore | Đo lock contention khi tải cao hơn |
| Dependencies | Pin bản trong `requirements.lock`; `pip-audit` 19/12 (gồm `pycryptodomex==3.24.2`) đạt 0 lỗ hổng ([pip-audit.json](evidence/week15-final/pip-audit.json)) | Quét định kỳ trên CI trước mỗi release |

Lệnh demo bảo mật + vòng đời (~3s):
```sh
PYTHONPATH=backend pytest backend/tests/test_core.py::test_cross_user_private_resources \
  backend/tests/test_security.py backend/tests/test_lifecycle.py -v
```

## 3. Hiệu năng và tối ưu cụ thể

### Đo tải nhiều client (`load_check.py`)
Điều kiện: Docker Linux, Python 3.13, PostgreSQL 17.7, 1 worker, 5s/ca, pacing 0,2s, bỏ warmup, budget p95 <= 1.500 ms. Workload mỗi user (10 Task + 1 WeekPlan 3 domain): `GET /tasks`, `GET /timeline`, `GET /nutrition-summary`, `POST /tasks`. Bằng chứng: [load-check.json](evidence/week15-final/load-check.json).

| Concurrent clients | Samples | p50 (ms) | p95 (ms) | Throughput (req/s) | Error rate | Kết quả |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 client | 84 | 8,11 | 15,98 | 16,44 | 0,0% (0/84) | Đạt |
| 3 clients | 228 | 13,88 | 27,83 | 44,65 | 0,0% (0/228) | Đạt |

Chi tiết ở 3 clients (57 mẫu/API): `POST /tasks` p95 **14,96 ms**, `GET /nutrition-summary` **23,79 ms**, `GET /timeline` **28,10 ms**, `GET /tasks` **30,82 ms** (tất cả 200/201).

### Vấn đề hiệu năng đã xử lý
- **Vấn đề:** `GET /api/v1/timeline` ban đầu tải nguyên ORM entity chứa cột JSON lớn (`planned_content`, `snapshot`); danh sách bữa ăn có N+1; `seed()` chạy thêm 1 `SELECT` lẻ (5 câu).
- **Giải pháp:** Đổi Timeline sang SQL projection chỉ lấy metadata + `LIMIT 500` (cố định **7 SELECT** cho 0 và 30 Event), gom trùng giờ $O(n \log n)$; sửa N+1 meal list (`035431b`); gom batch `seed()` về **4 SELECT**.
- **Trước / sau trên Timeline (13/12, snapshot 128 KiB, 1 client, 10 mẫu):** p50 **30,70 -> 27,39 ms**, p95 **140,49 -> 34,90 ms**, 0/10 lỗi ([before](evidence/week15/timeline-before.json), [after](evidence/week15/timeline-after.json), [diff](evidence/week15/timeline-projection.diff)).

## 4. Mốc đối chiếu trước đó (13/12/2026 · 33 API · `origin/main`)
CI Linux đạt 96/96 pytest sau khi sửa thiếu `tzdata` cho `Asia/Saigon` ([CI](https://github.com/manhdung1126/UP/actions/runs/49094856308)); Playwright đạt 17 nhóm Core (+ 6 Connected, 10 Experience ở các nhánh sau); Newman 12 request / 22 assertion; restart DB+API giữ nguyên SHA-256 ([verification.json](evidence/week15/verification.json)).
