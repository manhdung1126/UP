# Kế hoạch vòng đời API, migration và vận hành (Tuần 15)

Hiện trạng: 80 REST endpoint dưới `/api/v1`, Alembic `0007` (22 bảng dữ liệu + `alembic_version` = 23 bảng), `/api/v2` chưa phát hành. Mã kiểm chứng: [compatibility.py](../backend/app/compatibility.py), [test_lifecycle.py](../backend/tests/test_lifecycle.py), [recovery.py](../backend/recovery.py), [OPERATIONS.md](../backend/OPERATIONS.md), log [security-lifecycle.txt](evidence/week15-final/security-lifecycle.txt).

## 1. Chiến lược versioning và tương thích ngược

- Dùng URI versioning (`/api/v1`); [api/openapi.yaml](../api/openapi.yaml) là hợp đồng chuẩn, kiểm tự động bằng Spectral (`0` lỗi) và `check_contract.py` (80/80 khớp).
- Thay đổi cộng thêm (thêm endpoint, field tùy chọn) giữ trong `/api/v1` để không ảnh hưởng consumer cũ.
- Thay đổi phá vỡ cấu trúc (đổi tên/kiểu field bắt buộc, thu hẹp `enum`, đổi ngữ nghĩa mã lỗi) phải chuyển sang `/api/v2`.

## 2. Kịch bản `v1 -> v2` (Event `startAt`/`endAt` -> `timeRange`)

| Tiêu chí | v1 hiện tại | v2 (thử nghiệm qua adapter) |
| --- | --- | --- |
| Cấu trúc thời gian | `startAt`, `endAt` ở root | `timeRange: { startAt, endAt }` |
| Lưu trữ DB | 2 cột timestamp trong `events` | Giữ nguyên DB, chuyển đổi ở adapter biên |
| Rollback | Client v1 không bị ảnh hưởng | Tắt adapter/route v2, không sửa DB |

`test_lifecycle.py` đã kiểm thử trên API thật: chuyển đổi hai chiều `v1 <-> v2`, gửi payload v2 qua adapter vào API v1, giữ nguyên ETag cũ, chặn payload lẫn trường và xác nhận `/api/v2/events` trả `404`.

Kế hoạch phát hành khi mở `/api/v2` thật:
1. Thông báo trước qua `README`/changelog/release notes kèm OpenAPI diff, ví dụ trước/sau và lịch hỗ trợ.
2. Chạy song song `v1` và `v2` tối thiểu 90 ngày; gắn header `Deprecation`, `Sunset` (RFC 8594) và `Link` tài liệu di trú.
3. Theo dõi lưu lượng `/api/v1` qua log JSON; hết hạn thông báo thì đóng `v1` và trả `410 Gone`.

## 3. Quy trình release, migration và rollback

- **Chuỗi migration:** `0001` nền tảng Core -> `0002` refs/idempotency -> `0003` soft-delete/history -> `0004` routine/template/user foods -> `0005` RescueProposal -> `0006` AIPlanRequest -> `0007` DemoMembership.
- **Cổng release:** PR có người review, CI xanh cả [backend.yml](../.github/workflows/backend.yml) và [lint-api.yml](../.github/workflows/lint-api.yml), chạy `recovery.py backup` (binary COPY 23 bảng dưới 1 snapshot, quyền `0600`) và `rehearse` khớp hash trên DB `_test`, rồi mới merge `main` và gắn tag (`v1.8.0-final`).
- **Rollback:** Lỗi code tương thích schema thì deploy lại bản trước. Không ép `alembic downgrade` khi đã có dữ liệu mới (đã có guard chặn mất dữ liệu); dùng `recovery.py restore` khôi phục vào DB mới `up_recovered_*` (tự thu hồi refresh session cũ) và trỏ `UP_DB_NAME` sang DB mới.

## 4. Vận hành, giám sát và xử lý sự cố

- **Health & Log:** `/healthz` kiểm tiến trình, `/ready` kiểm PostgreSQL và schema; log JSON ghi method, route template, status, duration và `X-Request-ID` (ẩn token/body/UUID). Theo dõi lỗi `/ready`, `5xx`, `429`, p95 theo route và dung lượng đĩa.
- **Reverse Proxy / HTTPS:** Đặt đúng `UP_TRUSTED_PROXY_IPS` (không dùng `*`) để xác thực `Origin` và bật cookie `Secure`; giữ `Cache-Control: private, no-store, no-transform` tránh proxy đổi strong ETag `"1"` thành `W/"1"` gây lỗi `412`.
- **Xử lý sự cố & bảo trì:** Tra `X-Request-ID` trong log, kiểm `/ready` và `alembic current`, rollback nếu vi phạm bảo mật/dữ liệu (không xóa volume), bổ sung regression test trước khi vá. Bảo trì định kỳ: chạy `pip-audit`, diễn tập `recovery.py rehearse`, và chuyển rate limit sang Redis trước khi tăng worker.
