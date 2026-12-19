# Báo cáo cuối kỳ và tiến độ Tuần 15: Dự án UP

- Nhóm: Bùi Đình Cảnh, Dũng, Hiếu | Ngày: 19/12/2026
- Repo: <https://github.com/manhdung1126/UP> (nhánh `main`, tag `v1.8.0-final`, 80 REST API, migration `0007`)
- Tài liệu kèm theo: [quality-T15.md](quality-T15.md), [lifecycle-T15.md](lifecycle-T15.md), [api/quickstart.md](../api/quickstart.md), [UP-slide-T15.pdf](slides/UP-slide-T15.pdf), [evidence/week15-final/](evidence/week15-final/)

## 1. So sánh MVP (Tuần 12) và kết quả cuối (Tuần 15)

| Hạng mục | Mục tiêu MVP (Tuần 12) | Kết quả hiện tại (16/12/2026) |
| --- | --- | --- |
| Hợp đồng OpenAPI | 27-32 API, RFC 7807, JWT, ETag, Spectral | 80 API (`/api/v1`), khớp 100% runtime (`0` khác biệt), Spectral `0` lỗi |
| 5 use case chính | Auth, Planner, Fitness, Nutrition, WeekPlan (mock, BYOAI) | Đủ 5 luồng trên PostgreSQL 17.7, ACID Unit of Work, `If-Match`, `Idempotency-Key` |
| Lịch và tối ưu | Ngoài MVP | `GET /api/v1/timeline` gộp 3 domain, nhóm trùng giờ $O(n \log n)$, DST, giới hạn 7 ngày / 500 khối |
| Tái sử dụng và AI | Dự kiến mở rộng sau | Routine, MealTemplate, 24 món CoFID, `RescueProposal`, hàng chờ AI (`0006`), MCP 3 tool |
| Giao diện | Web cơ bản gọi API thật | Web desktop/mobile (390 px), lịch Today, Camera AI (MediaPipe 24 bài tập) |
| Chất lượng và ops | Test, bảo mật, đo tải, vòng đời | 263 pytest (89% coverage), 17 test FE, `load_check.py` + `locustfile.py`, `pip-audit` 0 CVE, `v1 -> v2`, log JSON, VPS Compose + `recovery.py` |

## 2. Kiểm thử, bảo mật và hiệu năng

- **Kiểm thử tự động ([pytest-coverage.txt](evidence/week15-final/pytest-coverage.txt)):** 263/263 pytest đạt (89,95s, DB `_test` riêng); branch coverage trên `backend/app` đạt **89%** (ngưỡng 80%). Ngoài ra: `check_contract.py` 80/80 ([contract.txt](evidence/week15-final/contract.txt)), Spectral 0 lỗi ([spectral.txt](evidence/week15-final/spectral.txt)), frontend `node --test` 17/17 ([frontend-tests.txt](evidence/week15-final/frontend-tests.txt)). Phần phủ thấp: `asgi.py` (0%, entrypoint 4 dòng), `request_schedule.py` (44%), `main.py` (71%) và luồng gọi AI trả phí thật (CI dùng mock).
- **Bảo mật ([security-lifecycle.txt](evidence/week15-final/security-lifecycle.txt)):** Kiểm tra JWT (`iss`/`aud`/`exp`), refresh hash và thu hồi theo family, phân quyền BOLA (user B truy cập dữ liệu/Timeline của A trả `404`), giới hạn body 256 KiB, fail-closed với dữ liệu dị ứng chưa kiểm chứng, log JSON ẩn token/mật khẩu/prompt, rate limit 30 req/phút (`429`), không CORS wildcard. Bộ test bảo mật + vòng đời đạt 18/18 trong 3,21s.
- **Hiệu năng ([load-check.json](evidence/week15-final/load-check.json)):** Đã tối ưu `GET /api/v1/timeline` từ tải nguyên ORM (chứa cột JSON lớn) sang SQL projection metadata + `LIMIT`, giữ cố định 7 `SELECT` (không N+1), p95 thử nghiệm giảm từ 140,49 ms xuống 34,90 ms ([diff](evidence/week15/timeline-projection.diff)); đồng thời sửa N+1 meal list và gom batch `seed()` còn 4 `SELECT`. Kết quả `load_check.py` (Docker Linux, 1 worker, 5s/ca, 4 API hỗn hợp):
  - 1 client (84 mẫu): p50 **8,11 ms**, p95 **15,98 ms**, **16,44 req/s**, lỗi **0%**.
  - 3 client đồng thời (228 mẫu): p50 **13,88 ms**, p95 **27,83 ms**, **44,65 req/s**, lỗi **0%**.

## 3. Vòng đời API và góc nhìn sản phẩm

- **Versioning và `v1 -> v2` ([lifecycle-T15.md](lifecycle-T15.md)):** Định phiên bản trên URI (`/api/v1`), chỉ mở rộng cộng thêm trong v1. Kịch bản breaking change đổi Event `startAt`/`endAt` sang `timeRange` đã có adapter ([compatibility.py](../backend/app/compatibility.py)) và test trên API thật: không đổi bảng DB, giữ nguyên ETag v1, tắt adapter để rollback. Đi kèm kế hoạch thông báo, chạy song song (header `Deprecation`/`Sunset`), giám sát `/healthz`, `/ready`, log JSON và sao lưu/diễn tập đủ 23 bảng bằng `recovery.py`.
- **API as a Product ([api/quickstart.md](../api/quickstart.md)):** Cung cấp hợp đồng chung cho 3 mảng công việc, tập luyện, dinh dưỡng với bước duyệt bản nháp AI trước khi ghi lịch. Có Swagger `/docs` offline, hướng dẫn auth/curl/mã lỗi RFC 7807 và script `check_deployment.py` chạy thử trọn luồng. Chỉ số theo dõi: thời gian tích hợp đầu tiên, 100% retry không tạo trùng, 5xx < 0,1%, p95 đọc lịch < 200 ms. Hướng mở rộng: Redis rate limit, OAuth2/scoped key, đồng bộ ICS/Google Calendar và mô hình freemium (`demo_membership`).

## 4. Hạn chế còn lại và bài học

- **Hạn chế:** Rate limit còn nằm trong RAM 1 worker (cần Redis trước khi chạy nhiều instance); `load_check.py` trong CI mới đo mức phát triển 1 và 3 client (đã chuẩn bị thêm [backend/locustfile.py](../backend/locustfile.py) để chạy đo tải `p99` trên staging/VPS); chưa pilot người dùng thật và CI dùng mock AI; dữ liệu dinh dưỡng seed/CoFID là dữ liệu tham khảo.
- **Bài học:** Gắn Spectral và `check_contract.py` vào CI bắt lỗi schema ngay trước khi merge; cần test sớm trên Docker Linux (tránh lỗi thiếu `tzdata` như `Asia/Saigon`); khóa `PlanningContext`, nhả lock khi gọi AI và tách lịch dự kiến khỏi nhật ký thực tế giúp tránh lỗi đồng thời khi retry.

## 5. Đóng góp cá nhân và việc chốt cuối

| Thành viên | Tài khoản Git | Commits | Phần việc phụ trách |
| --- | --- | ---: | --- |
| Bùi Đình Cảnh | `fernandes`, `Bùi Đình Cảnh` | 37 | Auth/JWT, Planner, OpenAPI/Spectral CI, bảo mật, `v1 -> v2`, `recovery.py`, `load_check.py`, sửa Playwright CI |
| Dũng | `manhdung1126`, `Gnudxxx` | 36 | Fitness API, ERD, tối ưu SQL Timeline, frontend/Swagger, Rescue, Camera AI, E2E, hardening VPS/Locust và demo |
| Hiếu | `Benn326` | 9 | Nutrition, WeekPlans/BYOAI, AI provider/MCP, hàng chờ AI (`0006`), nhập lịch bận, `demo_membership` (`0007`) |

Trạng thái chốt nộp: đã hợp nhất đầy đủ lên nhánh `main` và gắn tag release `v1.8.0-final` (kèm hướng dẫn VPS trong [backend/OPERATIONS.md](../backend/OPERATIONS.md) và kiểm chứng `pip-audit` 0 lỗ hổng ngày 19/12/2026).
