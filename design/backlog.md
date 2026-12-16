# Backlog và hiện trạng UP

**Tiếp nối UX 13/12/2026:** sửa/xóa dữ liệu, danh sách WeekPlan, phiên trình duyệt và điều hướng Today được triển khai trên `dung/ux-foundation`; 42 operation candidate. [Phạm vi và kiểm chứng](../reports/ux-foundation.md). Đây là bước nền tảng, không đánh dấu G02–G05/Rescue hoàn tất; số operation trong bảng scope v0.4 bên dưới là baseline thiết kế lịch sử.

**Cập nhật tiếp nối 13/12/2026:** phát triển từ `origin/main` `532103b` (đã có PR #13 monochrome), giữ nhánh UI trước đó. G01 được triển khai và kiểm API/UI; tổng 33 operation, 95 pytest local ban đầu; sau fix timezone có 96 ca được collect (77 baseline + 19 Timeline), 19/19 Timeline chọn lọc đạt và CI Linux bản fix đạt 96/96, contract 0 difference. [Báo cáo T15](../reports/report-T15.md) và [Quality](../reports/quality-T15.md) phân biệt kết quả mới với evidence 06/12 bên dưới. Handoff local 09/12 được commit nguyên bản; JSON Postman giữ tương thích cùng YAML. Chưa có Golden Rescue runtime hoặc final release.

Nguồn: mục 8, 10 và 11 của [plan.md](../plan.md). Cập nhật ngày **06/12/2026**, đối chiếu code trên nhánh `codex/week13-slides`, HEAD `bab7b26` và thay đổi local. Trạng thái triển khai không thay cho phê duyệt ADR hoặc minh chứng đóng góp của từng thành viên.

[Báo cáo hiện trạng, kiến trúc và checklist chọn việc](https://chatgpt.com/space/page_135aae01c0c0819190c04c008a7f05a4). Ô tick trên Page dùng để chọn phạm vi; ô tick trong file này dùng để theo dõi hoàn thành sau kiểm thử.

Runtime hiện có **32 operation** trên hợp đồng Core **32 operation**; WeekPlan import/accept/reject đã triển khai. [Báo cáo nghiệm thu](../reports/report-core.md) và [bản bàn giao](../reports/release-core.md) ghi kết quả ngày 06/12. Đoạn đối chiếu ngày 04/12 bên dưới được giữ làm baseline: Contract checker chạy lại ngày 04/12 có 0 difference trong phạm vi được kiểm; cú pháp 13 file Python app/demo và JSON collection 15 request hợp lệ. Evidence cũ ghi 30 pytest PostgreSQL pass; demo Mac ngày 02/12 có walkthrough 15/15 và Newman 26 assertion pass. Không gộp các lần chạy này thành một lần kiểm thử mới.

Working tree trước lần rà soát ngày 04/12 có bốn file đã sửa: README, collection Postman, demo-T13 và report-T13; tám file mới trong `backend/demo/`, bảy file evidence Mac và `backend/.DS_Store`. Bộ demo dùng một worker và giữ database sau khi dừng. Chưa commit các thay đổi này.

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

## Foundation và kết quả Core hiện có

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

## Checklist bắt buộc — kết quả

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

Gate phát hành cần xác nhận thực tế:

- [ ] Nhóm/giảng viên duyệt ADR, scope, báo cáo và nội dung slide; ghi reviewer thật.
- [ ] Ghi minh chứng đóng góp từng người bằng commit/PR thực tế.
- [ ] Nếu có máy triển khai được chỉ định: nghiệm thu tại máy đó, backup/restore và kiểm ARM64 nếu dùng.
- [ ] Merge theo quy định repository rồi phát hành tag sau các phê duyệt cần thiết.

Thứ tự đề xuất: **C00 → C01 → C02 → C03 → C04 → C05 → chốt Q01/Q02 → Q03 → Q04**. Test và rà security đi cùng từng thay đổi. Không dùng số lượng endpoint để suy ra phần trăm hoàn thành sản phẩm.

## Golden Rescue có điều kiện

Chỉ mở khi Core và ngân sách Quality đáp ứng gate trong plan. G01 đã có phần đọc; G02–G05 chưa có runtime. Không suy hoàn thành G3 từ việc có Timeline.

- [x] **G01 — Timeline.** Module owner theo plan: Cảnh + Dũng; không thay cho minh chứng đóng góp. Aggregate Event/WorkoutSession/PlannedMeal qua interface; timezone, range ≤7 ngày, ≤500 block; fixed/requires-confirmation, không cấp phép tự di chuyển; kề nhau hợp lệ, thiếu availability/profile/end thể hiện rõ. 19 ca mới, SQL projection/query count, PG writer/read consistency, UI desktop/mobile và persistence; xem ADR-003 và Quality T15.
- [ ] **G02 — Routine và meal template seed cùng domain variants.** Dũng + Hiếu. Short/Move/Skip và thay bữa chỉ khi opt-in; unknown allergy/cost không tự suy diễn; snapshot không tạo actual.
- [ ] **G03 — Hybrid Repair.** Dũng + Cảnh; sau G01/G02. Port thuật toán thuần có giới hạn, hard constraints, ranking, no_solution; mang fixture/reference vào repo, kiểm riêng với domain và PostgreSQL thật. Số liệu reference trong plan không phải kết quả Core.
- [ ] **G04 — RescueProposal.** Hiếu + Cảnh; sau C04/G03. Create/get/apply/reject, immutable options, expiry/context/version, scoped replay, atomic apply nhiều domain và PG concurrency/rollback.
- [ ] **G05 — Today và Decision Preview.** Dũng; sau G01/G04. Xem conflict → xem trade-offs → xác nhận option → reload; test stale/no_solution/mobile.

## Extension và tích hợp có điều kiện

- [ ] **E01 — Routine/template và planned workout API/UI.** Theo Gate E; nguồn E01 trong plan.
- [ ] **E02 — Preferences, Event edit/delete, PlannedMeal quản lý.** Theo Gate E; owner/ETag/context protocol.
- [ ] **E03 — Recurrence.** Sau E02; tối đa 12 occurrence, timezone/DST, retry nguyên tử.
- [ ] **I01 — MCP local ba tool.** Sau G04 và scope gate; process riêng chỉ gọi REST, token giới hạn, timeout/offline/403 tests; không có apply tool.
- [ ] **I02 — Một provider chính thức.** Sau Core và khi có quyền API/ngân sách; structured output, timeout, fallback và không gọi network khi giữ DB lock.

Virtual Trainer, Study/Finance riêng, CP-SAT, RAG, calendar sync và native mobile thuộc roadmap sau đồ án. Mục PoC Virtual Trainer trong backlog cũ được chuyển ra ngoài deadline theo plan v0.4.

## Quy tắc nghiệm thu

Mỗi việc chỉ chuyển sang hoàn thành sau khi có code, test dương/âm phù hợp, evidence từ lần chạy thật và tài liệu khớp. Dùng database riêng kết thúc `_test`; fixture TRUNCATE nên không dùng demo DB. Chạy việc nặng tuần tự, giữ dữ liệu/checkpoint và không tự khởi động benchmark dài. Nếu cần race test, giới hạn hai request để chứng minh invariant, không chạy nhiều worker tải nền.

Việc nhóm/giảng viên review ADR và minh chứng đóng góp là hạng mục con người xác nhận; không đánh dấu xong thay họ. GitHub Issues/PR/release được chuẩn bị theo các gói trên khi được yêu cầu, với owner/reviewer/dependency/test/evidence rõ ràng.
