# UP API — Course Core, Connected, Rescue và AI local

Hợp đồng OpenAPI 3.0.3 modular và runtime có **32 operation Course Core** dưới `/api/v1`, gồm WeekPlan `:import`, `:accept`, `:reject`. Bản Tuần 13 trước đây có 29 operation; bằng chứng lịch sử không bị ghi lại thành kết quả mới. Quyết định xác nhận và giới hạn đầu vào ở [ADR-002](../design/ADR-002-weekplan-confirmation.md); kết quả kiểm thử ở [report-core.md](../reports/report-core.md).

[Thiết kế Tuần 13](../design/design.md) giải thích resource ownership, snapshot và transaction; [ADR-001](../design/ADR-001-week13.md) ghi các quyết định Proposed đang chờ review nhóm/giảng viên. Hướng dẫn khởi động backend và DB nằm trong [README gốc](../README.md).

## 1. Cấu trúc

- `openapi.yaml`: root refs, server và security.
- `components.yaml`: Problem Details, pagination, ETag/If-Match và lỗi dùng chung.
- `paths/`: identity/planner, fitness, nutrition/plans; giữ operationId baseline.
- `schemas/`: schema theo domain; WeekPlan dùng oneOf trên toàn item theo kind.
- `examples/`: fixture Fitness; ví dụ Nutrition/WeekPlan đặt cạnh operation.
- `openapi.bundle.json`: bản sinh cho Swagger; tạo lại khi sửa hợp đồng.
- `vendor/swagger-ui/`: Swagger UI 5.32.0, Apache-2.0.
- `verify-fitness.py`: 21 case Prism của bằng chứng Week12, không phải test backend stateful.

## 2. Những thay đổi so với Week12

| Nội dung | Hợp đồng Tuần 13 |
| --- | --- |
| 27 operation baseline | Giữ method/path và operationId, cập nhật schema/semantics cần thiết |
| 5 operation Core bổ sung | GET Event detail, GET MealLog detail, GET PlannedMeal detail, POST WeekPlan import/reject |
| POST WeekPlan | 201 đồng bộ sau khi lưu; mock=draft, BYOAI export=awaiting-input; GET chỉ đọc |
| WorkoutSession | Thêm status, estimatedDurationMinutes, plannedContent; manual POST vẫn cần startedAt, có thể có endedAt |
| Add WorkoutSet | Chỉ in_progress; planned/completed/skipped trả 409; giữ 401/404/412/422/428 |
| MealLog | Optional plannedMealId; snapshot tên/khẩu phần/kcal/macro, không sửa lịch sử theo Food mới |
| Kcal | Item integer half-up; tổng bữa cộng raw snapshot rồi half-up một lần, có thể lệch tổng item hiển thị |
| Food | allergenDataKnown phân biệt không có allergen với chưa biết |
| WeekPlan accept (Tuần14) | Required If-Match + Idempotency-Key; task tạo Task/Event, workout planned session, meal PlannedMeal; không tạo actuals |

32 operation là toàn Course Core. Import lưu typed draft, accept tạo tài nguyên dự kiến và replay trong một transaction, reject giữ phần đã nhận. G01 thêm GET `/timeline`, nâng lên 33 operation ở mốc Timeline. Candidate UX 1.4.0 bổ sung sửa/xóa Event, Set, MealLog, list WeekPlan và browser session/logout, nâng contract/runtime lên **42 operation**; xem [quickstart](quickstart.md). Mốc `1.6.0-rescue` có **62 operation**: thêm 16 API tái sử dụng/sửa bản nháp và 4 API Rescue. Lên lịch qua `/workout-routines/{id}:schedule` hoặc `/meal-templates/{id}:schedule`; xem [hướng dẫn mới](../reports/connected-rescue.md). Bản tiếp nối `1.7.0-ai` có **70 operation**, bổ sung kết nối ChatGPT local, bản nháp AI và token MCP giới hạn quyền; xem [hướng dẫn AI/MCP](../backend/AI.md). Nghiệm thu tài khoản ChatGPT thật được theo dõi riêng. Endpoint planned-create tổng quát chưa triển khai.

## 3. Kiểm cấu trúc hợp đồng

Chạy từ thư mục gốc repository:

```sh
npx --yes @stoplight/spectral-cli@6.17.1 lint api/openapi.yaml --fail-severity=error
npx --yes @redocly/cli@1.34.5 lint api/openapi.yaml
```

Lint chỉ kiểm cấu trúc/schema/examples trong phạm vi rule được bật. Kết quả lint không chứng minh auth, owner, lưu DB, revision, transaction hoặc concurrency đã đúng.

## 4. Tạo bundle

```sh
npx --yes @redocly/cli@1.34.5 bundle api/openapi.yaml --output api/openapi.bundle.json --ext json
```

Giữ file modular là nguồn chỉnh sửa. Không chỉnh trực tiếp bundle hoặc ghi đè root bằng một delta riêng.

## 5. Mở Swagger UI

Sau khi chạy Compose, mở [Swagger API thật](http://127.0.0.1:8000/docs). Trang này dùng tài nguyên Swagger đã lưu trong repo, hiển thị 32 operation runtime và gọi API cùng origin. Đăng nhập rồi nhập access token vào Authorize.

Bản `api/index.html` dùng bundle đầy đủ 32 operation để review hợp đồng và demo Prism. Chạy HTTP server cục bộ từ gốc repo để xem tại `/api/`. Ba action WeekPlan có nhãn implemented.

## 6. Prism và bằng chứng lịch sử Week12

```sh
npx --yes @stoplight/prism-cli@5.16.0 mock api/openapi.yaml --host 127.0.0.1 --port 4010
```

Chọn server `http://127.0.0.1:4010` trong Swagger, Authorize bằng `mock-token`. Prism không có tiền tố `/api/v1` và chỉ trả fixture theo spec, không ghi DB hay thực thi lifecycle. Vì thế Prism vẫn có thể mô phỏng action planned trong khi backend chưa có route.

Khi Prism đang chạy:

```sh
python3 api/verify-fitness.py
```

Script được giữ để tái hiện 21 case thiết kế/mock Week12: 7 operation thành công, 11 case validation/auth mô phỏng, 3 lỗi 404/412/428 ép bằng Prefer. Kết quả phải ghi từ lần chạy thực tế; không chuyển kết quả cũ thành bằng chứng Tuần 13 hoặc PostgreSQL.

## 7. Kiểm backend Tuần 13

Sau khi tạo môi trường Python và DB theo README gốc, dùng môi trường `.venv-up` của dự án để chạy test backend; không cài thư viện bằng Python hệ thống. Bộ test runtime cần tách khỏi script Prism và đối chiếu response với hợp đồng viết tay, gồm camelCase, Problem Details, mã HTTP, ETag/Location và security.

Kiểm cấu trúc runtime so với bundle, không cần kết nối DB:

```sh
.venv-up/bin/python backend/check_contract.py
```

Lệnh kiểm 32 route runtime/32 operation hợp đồng, không còn action planned, operationId, tên trường/required/type/nullable của JSON, parameter đã khai báo và Problem handler. If-Match được mô tả trong schema và thực thi bằng helper, các ca 428/412 được kiểm trên PostgreSQL. Đây không phải schema equivalence đầy đủ: chưa so min/max/maxLength/pattern, email/password format annotation hoặc chứng minh validator nghiệp vụ; các điều kiện đó cần test request/response với DB thật.

Luồng Fitness nhỏ để demo: login → POST session → POST set với If-Match → GET detail kiểm volume → thử ETag cũ nhận 412. Mọi ID lấy từ API/seed thực, không giả định UUID fixture đang tồn tại. Chỉ in_progress được thêm set; PATCH endedAt kết thúc buổi rồi thử thêm set phải nhận 409.

Dữ liệu phải còn sau khi khởi động lại app; A không đọc/ghi dữ liệu B; context revision tăng cùng transaction. Kiểm đồng thời và rollback với PostgreSQL là bằng chứng riêng. Chỉ ghi đã pass khi có output/môi trường thực tế tương ứng.
