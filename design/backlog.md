# Backlog và hiện trạng UP

**Mốc kiểm tra:** [v1.8.0-final](https://github.com/manhdung1126/UP/tree/v1.8.0-final) · `main` · `69cc1fc` · 19/12/2026. Đã triển khai UC1–5, 80 thao tác REST, migration `0007`. Xem [kế hoạch môn học](../plan.md), [kiểm thử](../reports/quality-T15.md) và [báo cáo cuối kỳ](../reports/report-T15.md).

**Việc còn mở:** nhóm xác nhận ADR, đóng góp và môi trường bàn giao. E02 còn một phần, E03 chưa triển khai, I02 chưa có bằng chứng nghiệm thu tài khoản thật. Các mục mở rộng không phải điều kiện để chạy Core.

Các bảng tuần 12 và Core bên dưới ghi mốc lịch sử. [Bản bàn giao Core](../reports/release-core.md) ghi kết quả ngày 06/12. Mốc Timeline ngày 13/12 có 33 thao tác, [UX](../reports/ux-foundation.md) có 42. Không cộng số test giữa các mốc. [Trang chọn phạm vi](https://chatgpt.com/space/page_135aae01c0c0819190c04c008a7f05a4) không thay thế kết quả kiểm thử.

## Tuần 12 (thiết kế)

| # | Việc | Người | Trạng thái | Bằng chứng |
| --- | --- | --- | --- | --- |
| 1 | `design/brief.md` | Cảnh | Xong | PR #1 |
| 2 | Resource model, ERD, đoạn khác biệt resource/DB | Dũng | Xong | PR #5 |
| 3 | Sơ đồ kiến trúc, sơ đồ luồng UC5 | Hiếu | Xong | PR #3 |
| 4 | `api/components.yaml` (Problem, Pagination, Auth) | Cảnh | Xong | PR #1 |
| 5 | OpenAPI auth, tasks, events | Cảnh | Xong | PR #1 |
| 6 | OpenAPI exercises, workout-sessions | Dũng | Xong | PR #5 |
| 7 | OpenAPI nutrition, meal-logs, week-plans | Hiếu | Xong | PR #3 |
| 8 | Spectral lint trong CI | Cảnh | Xong | `.github/workflows/lint-api.yml` |
| 9 | Prism mock và Swagger UI | Cảnh, Dũng | Xong | `reports/evidence/`, `api/index.html` |
| 10 | README: mục tiêu, cách chạy, cấu trúc repo, phân công | Cảnh | Xong | `README.md` |
| 11 | Slide 6–8 và báo cáo tiến độ | Cả nhóm | Đã soạn, chờ nhóm duyệt | `reports/slides/UP-slide-T12.pdf`, `reports/report-T12.md` |

## Foundation và kết quả Core ngày 06/12/2026

| Epic gốc | Trạng thái | Bằng chứng và phần còn lại |
| --- | --- | --- |
| B01 scope và contract | Bản làm việc có; review còn mở | ADR-001 Proposed; không tự ghi nhận duyệt nhóm/giảng viên |
| B02 backend và database | Đã triển khai và kiểm Docker CI | FastAPI, Compose, Alembic 0001/0002, 16 bảng, health/readiness, context lock, Unit of Work |
| B03 Identity | Đã có luồng Core | Register/login/refresh/me, hash, rotation/revocation; scoped token dành cho MCP chưa có |
| B04 Planner | Đã có luồng Core | Task CRUD mềm, Event list/create/detail, owner/ETag; Event edit/delete và Timeline thuộc phần sau |
| B05 Fitness | Đã nối xác nhận Core | 24 Exercise seed, session/set/volume; accept tạo planned snapshot, UI start/complete rõ ràng |
| B06 Nutrition | Đã có actuals và service planned | Hai Food seed minh họa, MealLog snapshot, profile/target; accept gọi service tạo PlannedMeal |
| B07 WeekPlan | Hoàn tất Core local | Mock/export/import, accept full/partial, reject, replay và resource refs; PG concurrency/rollback đã kiểm |
| B08 Frontend | Hoàn tất Core local | Bốn tab, import/preview/confirm/reject; kiểm retry mất phản hồi, stale và desktop/mobile |
| Q01 kiểm thử | Đạt bộ Core local | 67 pytest PostgreSQL pass; response validation đủ 32 API, UI và Newman mới; không thay số liệu lịch sử Tuần 13 |

## Checklist kỹ thuật tại mốc Core

Các gói bắt buộc đã được Khach chọn. **C00–C05, Q01–Q04 đã hoàn tất phần kỹ thuật ngày 06/12**: triển khai, kiểm local, Docker từ fresh checkout trên GitHub Actions Linux và bộ bàn giao tám slide PPTX/PDF. Checkbox này thể hiện triển khai/kiểm thử và tài liệu kỹ thuật; phê duyệt nhóm/giảng viên và phát hành tag được theo dõi bằng gate riêng, không tự đánh dấu đã duyệt. Xem [báo cáo](../reports/report-core.md) và [release candidate](../reports/release-core.md). Các mã C dưới đây ánh xạ về epic gốc.

- [x] **C00 — Rà và chuẩn bị thay đổi demo local.** Nguồn B01/B02/B08, Cảnh và Dũng review. Kiểm diff, launcher/collection/evidence; loại `.DS_Store` khỏi tập file giao; chuẩn bị danh sách file rõ ràng cho commit/PR theo yêu cầu.
- [x] **C01 — Service interface giữa các module.** Nguồn C14-1/D14-1/H14-1, Cảnh + Dũng + Hiếu. Đã bọc đọc context và tạo Task/Event, planned workout/meal bằng service của domain; cùng DB session, caller giữ context lock, không commit nội bộ. `plans.py` chỉ sở hữu model orchestration; Nutrition và Fitness có service planned tương ứng. Ownership, snapshot và không tạo actual giả đã được kiểm.
- [x] **C02 — Migration và idempotency.** Nguồn C14-2/B07, Cảnh + Hiếu; phụ thuộc C01. Thêm IdempotencyRecord, lưu refs resource từ item đã nhận, scope/unique/fingerprint/response replay và retention policy. Kiểm migration up/down/up trên DB test, exact replay trước stale check, key mismatch 422 và rollback.
- [x] **C03 — WeekPlan import.** Nguồn H14-3/B07, Hiếu; phụ thuộc C01. Chỉ awaiting-input; If-Match, typed JSON, giới hạn input, UUID/owner, tuần/timezone, context revision và ràng buộc. Lỗi không ghi draft dở hoặc domain resources.
- [x] **C04 — WeekPlan accept và reject.** Nguồn H14-3/B07, cả nhóm; phụ thuộc C01/C02/C03. Full/partial accept, revalidate tổ hợp, Task mới + Event hoặc Event cho Task cũ, planned workout/meal, refs/version/revision cùng transaction. Reject giữ phần đã nhận. Test retry, stale, concurrent confirm, injected failure; không tạo WorkoutSet/MealLog.
- [x] **C05 — UI và demo UC5 đầy đủ.** Nguồn B08/G14-1/G14-2, Dũng + Hiếu; phụ thuộc C03/C04. Nhập JSON, preview, chọn item, accept/reject, hiển thị lỗi/stale/loading, reload đọc lại cùng resource ID. Swagger, Postman và frontend theo contract mới.
- [x] **Q01 — Regression và contract Course Core.** Cả nhóm; phát triển test cùng C01–C05, chốt sau C05. 32 runtime khớp 32 contract khi ba action thực sự hoàn tất; đã cập nhật checker từ 29/3 planned sang 32/0 và test response đủ 32 operation. Lint/bundle/mock, response validation, PostgreSQL rollback/retry/concurrency và UI desktop/mobile đều có kết quả riêng.
- [x] **Q02 — Security và failure tests.** Nguồn Q03/C15-2/H15-1, Cảnh + Hiếu; phụ thuộc C04. Owner A/B, token/replay, input giới hạn, redaction, rate limit và các writer tăng revision. Scoped auth là điều kiện bổ sung trước MCP; shared rate limit chỉ cần trước nhiều replica.
- [x] **Q03 — Đo hiệu năng ngắn.** Nguồn Q02/C15-1/D15-3, Cảnh + Dũng; sau khi Core ổn định. Trên Mac này chạy tuần tự, ưu tiên thấp, một API worker, dataset nhỏ, khoảng 5–30 giây/case, một lần; ghi p50/p95, throughput/error, cấu hình và expected 409/412. Ước lượng thời gian trước khi mở rộng; benchmark dài chuyển máy phù hợp.
- [x] **Q04 — Lifecycle và bàn giao kỹ thuật.** Nguồn Q04/Q05/C15-3/G15-2, cả nhóm; phụ thuộc Q01–Q03. Có compatibility/rollback test v1→v2, quickstart/migration/seed/persistence, báo cáo/release candidate và tám slide PPTX/PDF đã render/kiểm layout. GitHub Actions Linux kiểm lock, 67 PostgreSQL test, Docker build/confirm/replay/restart và năm tài nguyên cùng hash. Runtime được commit tại `c3744d5`, nhánh `codex/core-delivery`; không ghi nhận đóng góp thay người khác.

## Bàn giao tuần 15

- [x] **Q05 — Bản phát hành.** Đã tích hợp vào `main` và gắn tag `v1.8.0-final`. [CI backend](https://github.com/manhdung1126/UP/actions/runs/50481639768), [CI OpenAPI](https://github.com/manhdung1126/UP/actions/runs/50481639808), [kết quả 80/80](../reports/evidence/week15-final/contract.txt), [slide 11 trang](../reports/slides/UP-slide-T15.pdf) và [quy trình vận hành](../backend/OPERATIONS.md).

- [ ] Nhóm/giảng viên duyệt ADR, scope, báo cáo và nội dung slide; ghi reviewer thật.
- [ ] Ghi minh chứng đóng góp từng người bằng commit/PR thực tế.
- [ ] Nếu có máy triển khai được chỉ định: nghiệm thu tại máy đó, backup/restore và kiểm ARM64 nếu dùng.

## Golden Rescue

[Phạm vi đã kiểm chứng](../reports/connected-rescue.md): chỉ điều chỉnh buổi tập và bữa dự kiến. Task và Event giữ nguyên. [Kiểm thử nghiệp vụ](../backend/tests/test_rescue.py) và [kiểm thử giao diện](../backend/browser-connected.cjs) bao gồm cả trường hợp lỗi.

- [x] **G01 — Timeline.** Module owner theo plan: Cảnh + Dũng; không thay cho minh chứng đóng góp. Aggregate Event/WorkoutSession/PlannedMeal qua interface; timezone, range ≤7 ngày, ≤500 block; fixed/requires-confirmation, không cấp phép tự di chuyển; kề nhau hợp lệ, thiếu availability/profile/end thể hiện rõ. 19 ca mới, SQL projection/query count, PG writer/read consistency, UI desktop/mobile và persistence; xem ADR-003 và Quality T15.
- [x] **G02 — Biến thể buổi tập và bữa ăn.** Chỉ rút ngắn, dời, bỏ buổi hoặc thay bữa khi được phép. Không tự suy ra giá hay độ an toàn với dị ứng, không tạo nhật ký giả.
- [x] **G03 — Hybrid Repair giới hạn.** Tối đa ba hoạt động, 54 lượt xếp. Có [benchmark trên bộ mẫu của repo](../reports/evidence/connected-rescue/benchmark.json). Không coi `no_solution` là chứng minh vô nghiệm, không tuyên bố tái lập bộ 61/240 ca v0.4.
- [x] **G04 — RescueProposal.** Tạo, đọc, áp dụng, từ chối. Kiểm tra phiên bản, hạn dùng, rollback và retry đồng thời trên PostgreSQL.
- [x] **G05 — Xem trước và xác nhận.** Đã kiểm tra trên trình duyệt cả khi thiếu ngữ cảnh, không có phương án, dữ liệu cũ và sau khi tải lại.

## Extension và tích hợp có điều kiện

- [x] **E01 — Mẫu và lên lịch.** Tạo, sửa, xóa và lên lịch buổi tập, bữa ăn từ mẫu riêng. [Kiểm thử](../backend/tests/test_reusable.py).
- [ ] **E02 — Đã có một phần.** Đã sửa/xóa Event và lên lịch bữa từ mẫu. Còn lưu giờ rảnh, giờ nghỉ lâu dài và quản lý trực tiếp PlannedMeal ngoài luồng mẫu.
- [ ] **E03 — Lịch lặp.** Chưa triển khai chuỗi lặp theo tuần, giới hạn 12 lần, kiểm tra múi giờ, DST và retry nguyên tử.
- [x] **I01 — MCP cục bộ.** [Ba công cụ](../backend/mcp-tools.json) gọi REST bằng token giới hạn quyền. [Kiểm thử](../backend/tests/test_mcp.py) bao gồm client riêng, lỗi kết nối và từ chối thao tác ghi.
- [ ] **I02 — Nghiệm thu AI thật.** Đã có [kết nối, hàng chờ và phương án dự phòng](../backend/AI.md). CI dùng dữ liệu giả lập. Cần kiểm tra đăng nhập, tạo bản nháp với tài khoản thật và ghi nhận chi phí, độ trễ khi được phép.

Camera AI đã có trên web. Đánh giá độ chính xác, Study, Finance, CP-SAT, đồng bộ lịch và thử nghiệm người dùng thuộc [lộ trình sau môn học](../plan-roadmap.md).

## Quy tắc nghiệm thu

Mỗi việc chỉ chuyển sang hoàn thành sau khi có code, test dương/âm phù hợp, evidence từ lần chạy thật và tài liệu khớp. Dùng database riêng kết thúc `_test`; fixture TRUNCATE nên không dùng demo DB. Chạy việc nặng tuần tự, giữ dữ liệu/checkpoint và không tự khởi động benchmark dài. Nếu cần race test, giới hạn hai request để chứng minh invariant, không chạy nhiều worker tải nền.

Việc nhóm/giảng viên review ADR và minh chứng đóng góp là hạng mục con người xác nhận; không đánh dấu xong thay họ.
