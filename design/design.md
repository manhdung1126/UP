# Thiết kế UP — phạm vi Tuần 13

**Mốc lịch sử:** bản hiện tại đã hoàn thiện Course Core 32 API, 16 bảng ở migration 0002. Xem [ADR-002](ADR-002-weekplan-confirmation.md), [sơ đồ Core](core-architecture.mmd) và [báo cáo Core](../reports/report-core.md). Nội dung và hình bên dưới giữ phạm vi Tuần 13 để đối chiếu báo cáo cũ.

Bản làm việc này mô tả foundation và các lát cắt Core của Tuần 13. Hợp đồng Course Core có **32 operation**; phạm vi backend Tuần 13 là **29 operation**, còn WeekPlan `:accept`, `:import`, `:reject` được đánh dấu `x-implementation-status: planned` cho Tuần 14. Số operation trong Swagger không phải bằng chứng backend đã chạy đúng.

Nguồn phạm vi là [plan.md](../plan.md), hợp đồng modular [api/openapi.yaml](../api/openapi.yaml) và model backend. Các lựa chọn thay đổi hợp đồng được ghi trong [ADR-001-week13.md](ADR-001-week13.md), trạng thái **Proposed — chờ review nhóm/giảng viên**. Việc chuẩn bị bản triển khai không đồng nghĩa đã có phê duyệt này.

## 1. Resource Model

![Resource Model Tuần 13](resource-model.png)

Nguồn sơ đồ: [resource-model.mmd](resource-model.mmd). Khi đổi nguồn phải render lại hình trước khi dùng trong báo cáo.

| Module | Resource Tuần 13 | Phạm vi |
| --- | --- | --- |
| Identity | User | Register/login/refresh, `/users/me`; RefreshToken là chi tiết nội bộ |
| Planner | Task, Event | Task CRUD mềm; Event list/create/detail; Event có taskId tùy chọn |
| Fitness | Exercise, WorkoutSession, WorkoutSet | Catalog chỉ đọc; manual actuals, volume; planned snapshot qua internal service |
| Nutrition | Food, NutritionProfile, NutritionTarget | Catalog có nguồn và allergen known/unknown; target do code tính |
| Nutrition | PlannedMeal, MealLog, MealLogItem | PlannedMeal internal create + GET detail; MealLog là bữa thực ăn có snapshot |
| Orchestration | WeekPlan, WeekPlanItem | Tạo/read draft mock hoặc prompt BYOAI được lưu thật; ba action còn lại Tuần 14 |

Exercise và Food là catalog dùng chung sau xác thực. Task, Event, session, log, profile và plan thuộc user hiện tại. WorkoutSet kế thừa owner từ session, MealLogItem từ log, WeekPlanItem từ plan; không lấy userId từ request body.

Planner sở hữu Task/Event. Fitness sở hữu lịch và nội dung WorkoutSession; Nutrition sở hữu lịch và nội dung PlannedMeal. Không tạo Event bản sao cho mọi buổi tập/bữa ăn vì dễ lệch dữ liệu. Timeline ở giai đoạn Golden sẽ hợp thành read model từ các domain; Tuần 13 chưa có Timeline, Rescue, routine/template hoặc API planned create công khai.

## 2. ERD triển khai Tuần 13 và mô hình đích

![ERD Tuần 13](erd.png)

Nguồn sơ đồ: [erd.mmd](erd.mmd). ERD Tuần 13 có **15 entity**: 12 entity baseline và RefreshToken, PlanningContext, PlannedMeal. Các cột dùng snake_case, JSON API dùng camelCase; UUID là định danh. Các entity kế thừa Record có created_at/updated_at; OwnedRecord còn có user_id/version.

| Quan hệ hoặc ràng buộc | Ý nghĩa |
| --- | --- |
| User → Task/Event/WorkoutSession/PlannedMeal/MealLog/WeekPlan | Owner không đổi qua API |
| Task → Event qua task_id tùy chọn | FK cùng user; xóa mềm Task thì detach Event và giữ lịch độc lập |
| WorkoutSession → WorkoutSet | Unique `(session_id, set_number)`; version buổi tăng khi thêm set |
| PlannedMeal → MealLog | Optional, cùng owner; unique planned_meal_id, một planned meal chỉ log một lần |
| MealLog → MealLogItem → Food | Item giữ snapshot lịch sử, không tính lại theo Food hiện tại |
| User → PlanningContext | Một row revision cho mỗi user, tạo cùng đăng ký |
| User → RefreshToken | Lưu hash token và family để rotation/reuse revocation; không trả hash qua API |
| WeekPlan → WeekPlanItem | Item có kind + payload typed, timestamp rõ ràng; accepted=false ở Tuần 13 |

**Mô hình đích trong plan.md có 22 entity**, bổ sung UserPreferences, WorkoutRoutine, RoutineExercise, MealTemplate, MealTemplateItem, RescueProposal và IdempotencyRecord. Đây là mục tiêu cho các giai đoạn sau, không phải danh sách bảng hay chức năng đã hoàn tất Tuần 13. RescueOption lưu typed JSON bất biến; Timeline và NutritionTarget không cần bảng riêng.

`totalVolumeKg`, tổng kcal/macro và NutritionTarget là giá trị do code tính. Không lưu thêm cột tổng để tránh hai nguồn sự thật. Snapshot dự kiến và thực tế có ý nghĩa khác nhau, không chuyển phần dự kiến thành actuals tự động.

## 3. Fitness: lịch dự kiến, trạng thái và actuals

Buổi manual tạo qua `POST /workout-sessions` vẫn bắt buộc `startedAt` theo baseline. Nếu `endedAt` null thì status là `in_progress`; nếu có `endedAt >= startedAt` thì status là `completed`. Endpoint này không nhận owner, sets, version, source hay snapshot từ client.

Internal service tạo buổi dự kiến với `source=week-plan`, `status=planned`, `scheduledAt`, `estimatedDurationMinutes` và `plannedContent` snapshot. `startedAt/endedAt` null, sets rỗng. Snapshot chứa exerciseId UUID, số sets/reps dự kiến và weightKg tùy chọn; sửa template/catalog về sau không âm thầm sửa snapshot. Việc nối WeekPlan accept vào service thuộc Tuần 14.

| Chuyển trạng thái | Điều kiện |
| --- | --- |
| planned → in_progress | Có startedAt thực tế, chưa có endedAt |
| in_progress → completed | Có endedAt >= startedAt |
| planned → skipped | Không có actual timestamp hoặc set |
| completed/skipped → trạng thái khác | Không hỗ trợ, trả 409 |

PATCH có thể gửi `status` đích hoặc dùng startedAt/endedAt theo baseline để server suy ra trạng thái tương ứng. Timestamp không nhất quán trả 422; chuyển trạng thái sai trả 409. Không thêm set vào planned/completed/skipped; chỉ `in_progress` có startedAt được thêm set. Đây là thay đổi từ lỗi 422 của thiết kế Week12 sang lỗi state 409, cần review tương thích.

`totalVolumeKg = Σ(reps × weightKg)` chỉ dùng WorkoutSet thật. weightKg >= 0 là tạ bên ngoài; bài bodyweight ghi 0. reps >= 1; rpe null hoặc 1–10. Không tạo WorkoutSet từ số sets/reps trong kế hoạch.

## 4. Nutrition: snapshot và làm tròn

MealLog nhận foodId/servings cho món người dùng xác nhận đã ăn. Server lưu food_name, serving_size/unit, kcal và macro của thời điểm ghi. Food cập nhật sau đó không đổi tổng lịch sử. Khẩu phần request giữ khoảng 0.1–50; không cho client tự truyền kcal/macro thay catalog.

DB giữ kcal snapshot chưa làm tròn. Response `MealLogItem.caloriesKcal` giữ **integer theo baseline**, half-up từng item để hiển thị; `totalCaloriesKcal` cộng các snapshot chưa làm tròn rồi half-up **một lần**. Vì vậy tổng các số item hiển thị có thể lệch tổng bữa. Ví dụ 16.5 + 19.5 kcal hiển thị item 17 và 20, nhưng tổng bữa là 36 kcal. Macro được tính bằng số thập phân từ snapshot.

PlannedMeal có scheduled_at, estimated_duration_minutes và snapshot nội dung dự kiến. Khi tạo MealLog có optional plannedMealId, server kiểm owner/state/unique; ghi log, items, chuyển planned → logged và tăng revision cùng transaction. Không tự ghi log từ kế hoạch khi người dùng chưa xác nhận thực ăn.

Food có `allergenDataKnown`: `allergens=[]` với `false` nghĩa là chưa biết. Khi cần tránh một allergen, không tự chọn Food chưa biết thông tin này. Danh mục nhỏ có nguồn phục vụ demo không đồng nghĩa đã có catalog dinh dưỡng/dị ứng đầy đủ.

## 5. WeekPlan và ranh giới Tuần 14

`POST /week-plans` xử lý đồng bộ, lưu rồi trả `201 Created`, Location và ETag. Mock tạo các item minh họa task/workout/meal bằng UUID seed hợp lệ, bỏ task/workout khi mục tiêu tương ứng bằng 0; BYOAI export lưu `awaiting-input` cùng prompt tối giản dữ liệu cá nhân. `GET /week-plans/{id}` chỉ đọc dữ liệu đã lưu, không sinh item hay âm thầm đổi status/timestamp/version.

`oneOf` áp dụng lên cả item để kind chọn đúng payload: task có priority/estimateMinutes và taskId tùy chọn; workout có estimatedDurationMinutes và exercises; meal có mealType và items foodId/servings. dayDate, startAt, endAt bắt buộc; endAt phải sau startAt. Dữ liệu từ AI vẫn phải được kiểm schema, tham chiếu và nghiệp vụ.

Ba action Course Core được giữ trong hợp đồng để review nhưng chưa có route runtime Tuần 13:

- `:import`: chỉ awaiting-input, If-Match; validate JSON/reference/context rồi lưu draft, không ghi cam kết domain.
- `:accept`: If-Match + Idempotency-Key; chọn tất cả hoặc unique itemIds. Task mới tạo Task + Event; Task cũ chỉ tạo Event liên kết; workout tạo planned session; meal tạo PlannedMeal. Không tạo WorkoutSet/MealLog giả. Partial accept nhận trọn tổ hợp request hợp lệ và cập nhật revision cho plan để nhận tiếp.
- `:reject`: If-Match; từ chối phần chưa nhận, không undo resource từ item đã nhận.

Phạm vi Tuần 13 chưa chứng minh UC5 end-to-end accept/import/reject hoàn tất. BYOAI mới có bước xuất prompt; nhập JSON được dành cho Tuần 14. Không có provider trả phí hoặc MCP trong lát cắt này.

## 6. Unit of Work, ownership và concurrency

Mỗi request dùng một DB session và Unit of Work. Domain service không tự commit ở giữa nghiệp vụ. Writer ảnh hưởng context khóa PlanningContext của user **trước** resource khác, ghi và tăng revision trong cùng giao dịch. Trên PostgreSQL dùng row lock; không xem kiểm thử SQLite là bằng chứng khóa hoặc concurrency PostgreSQL đã đúng.

ETag là version riêng của resource. WorkoutSession bắt đầu ở version=1, PATCH/thêm set tăng version và trả ETag mới. PATCH hoặc xóa mềm Task, PATCH session và thêm set đều bắt buộc If-Match: thiếu trả 428, cũ trả 412. So sánh version và ghi phải nguyên tử trong cùng transaction; unique set number bảo vệ ở DB. Tài nguyên không có/khác owner trả 404; token sai trả 401; input sai trả 422; state conflict trả 409.

PlanningContext.revision bảo vệ draft khỏi context thay đổi ngoài chính plan; không thay vai trò ETag. Writer Task/Event/session/set/meal log/profile phải cùng protocol. Việc tạo draft đọc snapshot nhất quán và lưu contextRevision; GET không tăng revision. Kiểm thử revision, cross-owner, rollback và PostgreSQL đồng thời là các bằng chứng riêng, không suy ra từ việc lint OpenAPI.

Tuần 14 bổ sung IdempotencyRecord cùng scope user+method/path/resource, fingerprint body và If-Match. Exact replay sau auth trả response cũ trước stale check; key khác fingerprint trả 422. Accept sẽ lock context trước plan, revalidate, ghi refs/version/revision/replay và commit một lần. Không gọi AI/network trong transaction giữ lock.

## 7. Bằng chứng và giới hạn

Hợp đồng viết tay modular là nguồn đối chiếu; bundle và Swagger là bản sinh. Spectral/Redocly kiểm cấu trúc, Prism kiểm fixture; các công cụ này không chứng minh JWT, ownership, persistence hoặc transaction runtime. Lệnh và cách phân biệt các lớp kiểm tra ở [api/README.md](../api/README.md).

Giữ nguyên các file báo cáo/bằng chứng Tuần 12 và script `api/verify-fitness.py`. Kết quả Tuần 13 phải được ghi từ lần chạy thực tế riêng, kèm môi trường DB. Chỉ tuyên bố PostgreSQL, persistence sau restart hoặc concurrency đã pass khi có log tương ứng. Các hình SVG cũ khác trong design/ vẫn là tài liệu lịch sử, không tự được coi là sơ đồ runtime Tuần 13.

## Thay đổi 01/12/2026

Cập nhật resource/ERD theo 15 entity Tuần 13; tách phạm vi runtime 29 khỏi hợp đồng Core 32; làm rõ state Fitness, snapshot Nutrition, WeekPlan đồng bộ và lock context trước resource. Ghi ADR Proposed để giữ các quyết định cần nhóm review, không thay thế bằng chứng lịch sử Tuần 12.
