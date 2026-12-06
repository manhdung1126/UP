# UP — Báo cáo triển khai Tuần 13

## Tiếp thu tuần 12 và tài liệu trình bày

Yêu cầu mốc: [SOA-report-T13.pdf](requirements/SOA-report-T13.pdf).

Góp ý của giảng viên theo nhóm cung cấp: nội dung tuần 12 ổn; cần đưa ERD/các biểu đồ vào slide. Bản trình bày có đúng 7 trang: kết quả thiết kế/mock tuần 12, chức năng backend đã có ở tuần 13, kiến trúc/xác thực, ERD 15 bảng và resource model, demo Fitness trực tiếp, lỗi/kiểm thử, tiến độ và trách nhiệm. Phần chính dành cho demo Swagger/Postman với database thật.

- [Slide PDF](slides/UP-slide-T13.pdf), [PowerPoint chỉnh sửa](slides/UP-slide-T13.pptx), [đối chiếu tuần 12–13](slides/UP-T12-T13-comparison.txt).
- [Bản giảng chi tiết đủ 15 slide tuần 12 và tuần 13](giai-thich-slide-T12-T13.md).
- [Lời thuyết trình theo 7 trang](thuyet-trinh-T13.txt), [kịch bản demo](demo-T13.txt), [Postman collection 15 request](UP-week13.postman_collection.json). Collection đã chạy live trên Mac Intel với PostgreSQL 17.7: 15 request/26 assertions đạt. [Bộ demo từng bước](../backend/demo/README.md) và [bằng chứng local](evidence/week13/mac-demo/summary.json) được bổ sung riêng; số liệu kiểm thử backend ban đầu phía dưới giữ theo evidence đã commit và CI.

## Technical decisions

- WeekPlan đồng bộ trả `201` sau khi lưu, GET chỉ đọc. Mock tạo lát cắt minh họa thứ Hai; BYOAI lưu `awaiting-input` cùng prompt. Tạo draft chưa tạo Task/Event/WorkoutSet/MealLog thực tế.
- WorkoutSession có planned/in_progress/completed/skipped. Add set chỉ in_progress; sai state trả 409, sai input trả 422, thiếu/cũ If-Match trả 428/412. Manual POST tiếp tục hỗ trợ startedAt/endedAt theo baseline.
- Mọi writer ảnh hưởng lịch khóa PlanningContext trước resource, ghi dữ liệu/version/revision cùng transaction. Dependency DB commit sau xử lý/serialization thành công và rollback khi có lỗi.
- Snapshot bảo vệ nội dung dự kiến và dinh dưỡng lịch sử. Kcal item hiển thị integer half-up; tổng bữa cộng raw Decimal rồi half-up một lần.
- User xác thực bằng JWT; kiểm owner ở parent resource. Token chỉ giữ trong memory của tab. Refresh token chỉ lưu hash trong DB.
- Hệ số hoạt động, goal ±300 kcal, macro và mức tối thiểu 1200 kcal là policy demo cần review. Food seed là hai fixture minh họa, có `allergenDataKnown=false`.

Chi tiết và phương án đánh đổi ở [ADR-001](../design/ADR-001-week13.md).

## Validation

| Kiểm tra | Kết quả ghi nhận |
| --- | --- |
| pytest với PostgreSQL 17 | 30 tests pass; có ownership, refresh replay, ETag, concurrent write, injected-fault rollback, persistence và migration |
| Response contract | Cả 29 operation triển khai có response thành công được validate theo bundle viết tay |
| Runtime contract checker | 0 differences trong các trường được kiểm; 32 contract/29 runtime/3 planned |
| Spectral 6.17.1 | 0 lỗi ở mức error |
| Redocly | Bundle thành công; lint có hai warning metadata license/localhost |
| Prism 5.16.0 | 21/21 ca hợp đồng pass; 404/412/428 là response mô phỏng bằng Prefer |
| Chrome | 8 nhóm E2E, 75 API request; desktop và 4 tab mobile 390px, persistence sau reload, refresh/logout |
| Compose restart | Khởi động lại cả PostgreSQL và API, đọc lại Task HTTP 200 với JSON giữ nguyên |
| Định dạng và cú pháp | Ruff Python, node --check JS, XML SVG hợp lệ |
| Demo local trên Mac Intel | PostgreSQL 17.7 + migration 0001 + seed; walkthrough 15/15; Newman 15 request/26 assertions; UI đọc cùng session 500 kg sau reload; login mới đọc cùng ID sau restart DB/API |

Kiểm local tập trung cho buổi demo, không phải benchmark tải và không chạy lại toàn bộ 30 pytest. [Request/response đã ẩn token/mật khẩu](evidence/week13/mac-demo/requests.json), [Newman](evidence/week13/mac-demo/newman.txt), [database](evidence/week13/mac-demo/database.txt), [persistence](evidence/week13/mac-demo/persistence.json), [UI](evidence/week13/mac-demo/ui.json). Lỗi tên biến top-level `data` trong script collection đã được đổi thành `sessionBody` sau khi thực thi bằng Newman.

Output được lưu tại [pytest](evidence/week13/pytest.txt), [Prism](evidence/week13/prism.txt), [contract](evidence/week13/contract.txt), [restart](evidence/week13/restart.txt) và [Chrome](evidence/week13/ui/report.json). Có cảnh báo tương thích TestClient Starlette/httpx. Cảnh báo 404 khi chưa có NutritionProfile là ca empty state được UI xử lý. Kiểm browser này dùng Chrome trên máy phát triển.

## Dependencies

Cảnh review transaction/auth/Planner, Dũng review Fitness/ERD/UI, Hiếu review Nutrition/WeekPlan. Các thành viên chạy lại quickstart và test trên máy của mình, đối chiếu ADR và giải thích input/output, lỗi, ownership và transaction trước bảo vệ. GitHub Actions backend PostgreSQL và Spectral trên `c590423` đều `success` khi kiểm ngày 02/12/2026: [backend](https://github.com/manhdung1126/UP/actions/runs/46703609177), [Spectral](https://github.com/manhdung1126/UP/actions/runs/46703608675), [snapshot](evidence/week13/github-status-20261202.json). Code T13 được ghi nhận qua PR #9/`83727c0` của Dũng; cần bổ sung bằng chứng review/commit T13 riêng của Cảnh và Hiếu. Phân công module không thay cho minh chứng đóng góp.

## Open issues

- Phê duyệt nhóm/giảng viên về scope, 201/202, 409 và schema typed vẫn cần xác nhận.
- WeekPlan Mock là fixture thứ Hai, chưa bảo đảm đáp ứng toàn bộ mục tiêu/lịch thực cả tuần. Import/accept/reject và transaction liên module thuộc Tuần 14.
- Timeline/Rescue/routine/template/MCP/provider thật chưa nằm trong runtime này.
- Rate limit dùng bộ nhớ một process, phù hợp cấu hình một worker hiện tại. Cần kho dùng chung khi tăng replica.
- Runtime checker chưa so toàn bộ min/max/pattern hoặc chứng minh mọi nghiệp vụ. Các kiểm tra request/response và PostgreSQL bổ sung bằng chứng cho các luồng đã chạy.
- Chưa có benchmark tải hoặc đánh giá người dùng thật. Dữ liệu seed và policy dinh dưỡng phục vụ kiểm chứng kỹ thuật.

## Review request

Review ADR và contract delta; rà state/timestamp matrix, owner predicates, refresh-family revocation, thứ tự khóa và rollback. Kiểm tra source/license seed, policy tính mục tiêu và phần planned được đánh dấu. Xác nhận phân công và capacity còn lại trước Tuần 14.

## Next step

Sau review, thống nhất commit/PR và triển khai WeekPlan import/accept/reject trên cùng Unit of Work, thêm idempotency và PostgreSQL integration tests. Golden Rescue chỉ mở khi Core và ngân sách Quality đáp ứng gate trong plan.
