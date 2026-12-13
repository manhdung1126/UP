# Lifecycle, migration và vận hành — Tuần 15

Candidate hiện tại: `1.3.0-timeline`, 33 operation REST dưới `/api/v1`. `/api/v2` chưa phát hành. [Adapter](../backend/app/compatibility.py) và [test consumer thật](../backend/tests/test_lifecycle.py) là kịch bản thực thi để giải thích breaking change, không phải v2 runtime.

## Kịch bản Event v1 → v2

| Hạng mục | v1 hiện tại | v2 đề xuất |
| --- | --- | --- |
| Mốc giờ | `startAt`, `endAt` ở root | `timeRange: {startAt,endAt}` |
| Consumer | Gửi JSON cũ | Dùng adapter boundary trước khi gọi API v1 |
| Storage | Hai cột timestamp hiện có | Giữ storage, đổi representation tại boundary |
| Rollback | Consumer cũ vẫn dùng được | Tắt adapter, không rollback data |

Đổi cấu trúc field là breaking change; không thay representation âm thầm trong v1. Test hiện tạo Event bằng v1, chuyển output sang v2 rồi round-trip, gửi request v2 qua adapter vào API v1 thật, kiểm resource/ETag cũ vẫn giữ nguyên và `/api/v2/events` vẫn 404. Payload mơ hồ, thiếu hoặc thừa key timeRange bị chặn. Đây là compatibility của adapter đã thử, chưa chứng minh migration của mọi consumer ngoài nhóm.

Khi thực sự phát hành v2, release owner và reviewer phải chốt scope, consumer bị ảnh hưởng, schema/request/error diff, compatibility test và thời hạn hỗ trợ. Thông báo consumer bằng README/changelog/release notes và kênh liên hệ đã được cho phép; chưa gửi thông báo cho ai. Notice cần có version, ngày bắt đầu, mốc deprecated/sunset được duyệt, ví dụ before/after, script chuyển đổi, cách liên hệ và rollback. Không gắn Sunset/deprecation header hoặc ngày ngừng hỗ trợ cho v1 khi chưa có lịch được duyệt.

## Release candidate và rollback

1. Review PR, kiểm status CI và ADR/scope. Ghi reviewer thật và minh chứng commit/PR từng người. [Báo cáo T14 DOCX](report-T14.docx) là bản 09/12 lịch sử; số liệu mới đọc ở [T15](report-T15.md).
2. Trên máy bàn giao: cấu hình secrets ngoài Git, migration/seed, `/ready`, login/UC5/Timeline và kiểm persistence. Mac native và Linux Docker CI là hai môi trường có evidence riêng; chưa nghiệm thu máy giảng viên/ARM64.
3. Trước nâng cấp thật, backup PostgreSQL và **thử restore trên database tách biệt**. Việc backup/restore tại deployment đích chưa được thực hiện trong lần này. Không chạy TRUNCATE fixture lên database demo/cá nhân.
4. Khi đủ duyệt và evidence, merge qua PR rồi tạo tag/release từ commit đã CI pass. Đề xuất tên `v1.3.0-timeline`; chưa tạo tag final, không gắn nhãn “Final release” cho candidate.
5. Rollback Timeline: deploy code Core trước đó, giữ migration 0002 và toàn bộ tài nguyên đã accept; Timeline không có migration mới. Không downgrade 0002 khi có refs/replay. Adapter v2 có thể tắt mà không đổi storage.

## Vận hành và sự cố

Một API worker; rate limiter trong RAM, 30 request/phút/IP/path cho login/register/generate. Chưa có scoped token cho MCP, shared limiter hay cam kết nhiều replica. Giữ Core cùng origin, không mở CORS wildcard. Nếu public cần đánh giá reverse proxy/TLS, trusted proxy, limiter dùng chung và secret rotation trước khi triển khai.

`/healthz` kiểm tiến trình, `/ready` kiểm DB/schema. Access log Uvicorn có method/path/status; logger `up.requests` có request ID/latency nhưng cần cấu hình mức INFO và handler nếu muốn lưu riêng. Không log body/token/password/prompt. Theo dõi 5xx, p95, lock wait, DB connections, 429 và lỗi expected 409/412 riêng. Chưa có dashboard/alert production hay SLO đã đo; người vận hành chốt ngưỡng sau workload đại diện.

Khi lỗi: lưu request ID và thời điểm, xem log đã redact, kiểm `/ready`/database/phiên bản migration; dừng phát hành nếu contract/owner/persistence sai; rollback code như trên. Giữ `.env`, `.local-demo`, volume/checkpoint; không xóa database để “sửa nhanh”. Ghi lỗi/reproduction/owner, bổ sung regression phù hợp và chạy CI trước bản vá. Sau phát hành, rà dependency và backup theo lịch được nhóm giao, không tự tạo lịch nền.
