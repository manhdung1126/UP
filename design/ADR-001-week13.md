# ADR-001: Hợp đồng và transaction cho foundation Tuần 13

## Trạng thái

**Proposed — chờ nhóm và giảng viên review trước release.** Bản triển khai được chuẩn bị để kiểm tra và review; không ghi nhận phê duyệt nhóm khi chưa có bằng chứng.

## Ngày

01/12/2026.

## Bối cảnh

Baseline Tuần 12 có 27 operation thiết kế/mock. plan.md v0.4 đề xuất Course Core 32 operation và phân chia việc Tuần 13–15. Tuần 13 cần backend foundation, actuals Fitness/Nutrition và draft WeekPlan bền vững. Không thể coi việc có đủ path trong Swagger là hoàn thành các action xác nhận liên domain.

## Quyết định đề xuất trong bản làm việc

1. **WeekPlan đồng bộ trả 201.** Mock lưu draft; BYOAI export lưu awaiting-input. GET chỉ đọc. Bỏ giả lập pending/202 khi không có job bất đồng bộ thật. Giữ Location, ETag và nhãn source rõ.
2. **Fitness có lifecycle rõ.** planned → in_progress → completed, planned → skipped. Manual POST vẫn bắt buộc startedAt; optional endedAt cho phép ghi buổi đã hoàn thành. Add set chỉ in_progress, trạng thái sai trả 409; lỗi timestamp/input trả 422. Giữ 401/404/412/422/428 và semantics version baseline; xóa mềm Task cũng dùng If-Match để bảo vệ phiên bản.
3. **Lịch do domain sở hữu.** Task/Event ở Planner; WorkoutSession giữ scheduledAt/duration/snapshot ở Fitness; PlannedMeal ở Nutrition. Không sao chép mọi buổi tập/bữa ăn thành Event. Timeline sau này tổng hợp từ các domain.
4. **Một Unit of Work, context lock trước.** Mọi writer ảnh hưởng lập lịch lấy khóa PlanningContext theo user trước khóa resource, tăng revision và commit cùng giao dịch. Service không commit giữa chừng. ETag chống ghi đè resource; revision chống draft stale. Kiểm chứng PostgreSQL là gate riêng.
5. **Giữ hợp đồng 32, giao runtime Tuần 13 là 29.** GET detail Event/MealLog/PlannedMeal là ba route bổ sung của Tuần 13. WeekPlan accept/import/reject mang x-implementation-status: planned, x-delivery-week: 14, chưa có route runtime Tuần 13.
6. **Tách dự kiến khỏi thực tế.** Accept sau này tạo Task/Event, planned WorkoutSession và PlannedMeal, không tạo WorkoutSet/MealLog giả. Planned content là snapshot typed; oneOf áp dụng cho toàn item theo kind. MealLog lưu snapshot, response kcal item giữ integer baseline; tổng kcal cộng raw snapshot rồi half-up một lần.

## Phương án đã cân nhắc

- Giữ 202: chỉ phù hợp nếu có job thực, trạng thái lỗi và vòng đời bất đồng bộ. Tuần 13 không cần hàng đợi chỉ để giữ mã response cũ.
- Dùng 422 cho mọi lỗi add set: ít mã lỗi hơn nhưng trộn input không hợp lệ với state resource. Đề xuất 409 cho planned/completed/skipped giúp client xử lý state rõ.
- Dùng Event làm bản sao cho mọi lịch domain: dễ có hai nơi sửa thời gian/snapshot và lệch dữ liệu. Read model hợp thành cho phép domain giữ invariant riêng.
- Hoàn tất accept ngay Tuần 13: tăng rủi ro trước khi đủ context lock, replay và rollback liên domain. Giữ semantics trong contract nhưng đợi Tuần 14 để kiểm chứng đầy đủ.

## Hệ quả và review còn mở

202→201, required headers, typed payload, timestamp item bắt buộc và 422→409 là thay đổi tương thích cần review consumer. Frontend và tài liệu phải bám mã response mới. Việc giảm runtime xuống 29 trong Tuần 13 không tự cắt cam kết Course Core 32/UC1–5 ở Tuần 14.

Cần review thứ tự khóa trên mọi writer, state/timestamp matrix, cách rollback, idempotency replay và thời hạn lưu key tối thiểu 24h đề xuất cho Tuần 14. Phải chạy integration/concurrency với PostgreSQL trước khi khẳng định protocol đúng. SQLite test, Prism và lint không thay bằng chứng này.

Công thức/mức mục tiêu Nutrition và chính sách làm tròn phải có case cụ thể; nhãn allergy unknown phải giữ khi seed/catalog thiếu dữ liệu. Chưa quyết định mở rộng routine/template, Timeline/Rescue hoặc provider thật trong ADR này.

## Liên kết

- [Kế hoạch Tuần 13–15](../plan.md)
- [Thiết kế Tuần 13](design.md)
- [Hợp đồng modular](../api/openapi.yaml)
