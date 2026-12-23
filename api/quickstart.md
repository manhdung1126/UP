# Consumer quickstart: UP API v1 (80 operations)

Chạy API native hoặc Docker Compose theo [README](../README.md) và kiểm tra `/ready` trả 200 trước khi thử gọi endpoint. Bản `v1.8.0-final` có 80 thao tác REST dưới `/api/v1` (migration `0007`), tài liệu tổng kết ở [report-T15.md](../reports/report-T15.md). Phần kết nối AI, hàng chờ và MCP 3 tool được hướng dẫn riêng tại [backend/AI.md](../backend/AI.md). Trang Swagger `/docs` dùng asset cục bộ nên vẫn mở được khi không có Internet.

## Workflow có thể chạy ngay

Từ gốc repo, sau khi đã cài dependency và khởi động API:

```sh
mkdir -p .local-demo
chmod 700 .local-demo
.venv-up/bin/python backend/check_deployment.py \
  --base-url http://127.0.0.1:8000 \
  --write-state .local-demo/week15-state.json
```

Consumer độc lập này gọi HTTP thật: register → login → tạo Mock draft → accept → retry cùng key → đọc resource → Timeline. Mỗi lần tạo user thử mới, không dùng tài khoản cá nhân. Kết quả chỉ in pass/fail và số URI đã kiểm; file state giữ thông tin đăng nhập, mode 0600, bị Git bỏ qua. Không đưa file state vào bài nộp. Xem [hướng dẫn vận hành](../backend/OPERATIONS.md).

## Thử thủ công trên Swagger hoặc curl

1. `POST /api/v1/auth/register` với `email`, `password` dài 12–72 ký tự và `displayName`. Chỉ dùng tài khoản thử nghiệm.
2. `POST /api/v1/auth/login` với email/password. Dùng accessToken trong `Authorization: Bearer …`. Access token hiện có thời hạn 15 phút; refresh token dùng một lần qua `/auth/refresh`. Không commit token vào collection.
3. `POST /api/v1/week-plans`: chọn một thứ Hai, ví dụ `{"weekStart":"2026-12-14","mode":"mock","goals":{"focus":"SOA demo","workoutDaysPerWeek":3}}`. Trả 201, `Location`, `ETag`; đây mới là draft.
4. Xem draft; `POST {Location}:accept`, body `{"acceptAll":true}`, header `If-Match` bằng ETag và `Idempotency-Key` riêng cho thao tác. Cùng key/body/If-Match để retry khi mất response. Không tái dùng key cho lựa chọn khác.
5. GET `createdResources[].resourceUri` và Timeline. Chưa có set hoặc meal log thực tế cho các đề xuất vừa nhận.

Với biến `UP_ACCESS_TOKEN` chứa token vừa đăng nhập, lệnh đọc lịch:

```sh
curl --fail-with-body --get http://127.0.0.1:8000/api/v1/timeline \
  -H "Authorization: Bearer $UP_ACCESS_TOKEN" \
  --data-urlencode fromDate=2026-12-14 \
  --data-urlencode toDate=2026-12-15 \
  --data-urlencode timezone=Asia/Ho_Chi_Minh
```

`toDate` không bao gồm; khoảng từ 1 đến 7 ngày địa phương. Bỏ timezone để dùng timezone hồ sơ user. Mốc giờ trả về là UTC, kể cả khi ngày địa phương có 23/25 giờ vì DST. Khối giao với khoảng giữ nguyên giờ gốc; không cắt ở nửa đêm.

Response gồm `blocks`, `conflicts`, `contextRevision`, `coverage`. `conflicts` là nhóm liên thông: A trùng B, B trùng C có thể cùng nhóm dù A không trùng C. Nhóm không phải khung giờ mà tất cả thành viên cùng diễn ra. Các khối kề nhau hợp lệ. `endEstimated` là giờ kết thúc tạm tính của buổi tập đang diễn ra; conflict chứa khối này mang nhãn `potential`.

`requires-confirmation` chỉ mô tả cam kết dự kiến, không cho phép consumer tự di chuyển. Timeline không suy ra giờ rảnh từ khoảng trống. Thiếu profile dinh dưỡng và giờ kết thúc thật được trả rõ trong `missingContext`.

### Điều chỉnh lịch với Rescue

Để xem [các phương án Rescue](../reports/connected-rescue.md), gọi `POST /api/v1/rescue-proposals` với các khoảng giờ rảnh (`availability`) và 1–3 mã hoạt động (`activityIds`). Nếu có phương án, người dùng chọn trước khi gọi `POST /api/v1/rescue-proposals/{id}:apply` với body `{"optionId":"<UUID>"}`, header `If-Match` lấy từ ETag của đề xuất và `Idempotency-Key` riêng cho lần áp dụng. Nếu nhận `no_solution`, điều chỉnh ràng buộc thay vì tự dời lịch.

## Lỗi và cách xử lý

| HTTP | Tình huống | Consumer cần làm |
| --- | --- | --- |
| 401 | Thiếu/hết hạn token, token đã bị thu hồi | Đăng nhập hoặc refresh hợp lệ |
| 404 | Resource không thuộc user, không tồn tại | Kiểm ID; không dò tài nguyên user khác |
| 409 | Context/state của draft đã đổi | Đọc lại dữ liệu và tạo draft mới khi cần |
| 412 / 428 | ETag cũ / thiếu If-Match | GET lại resource trước thao tác mới |
| 422 | Input sai, khoảng >7 ngày, >500 khối | Sửa input hoặc thu hẹp ngày; Timeline không cắt ngầm |
| 429 | Login/register/generate vượt 30 request/phút/IP/path | Tôn trọng Retry-After; demo một worker |

Lỗi có media type `application/problem+json`, `type/title/status/detail/instance`; input có thể kèm `errors`. Với GET Timeline không token, ví dụ: `{"type":"https://up.example/problems/401","title":"Chưa xác thực","status":401,"detail":"Cần đăng nhập để sử dụng API.","instance":"/api/v1/timeline"}`. `X-Request-ID` dùng để đối chiếu lỗi, response riêng tư có `Cache-Control: private, no-store`.

## API dưới góc nhìn sản phẩm (giá trị, tình huống dùng và chỉ số theo dõi)

API cung cấp một đầu mối chung cho ba mảng công việc, tập luyện và dinh dưỡng trên cùng chuẩn lỗi RFC 7807, ETag `If-Match` và `Idempotency-Key`. Các đề xuất từ AI luôn dừng ở trạng thái bản nháp để người dùng duyệt trước khi ghi vào lịch thật. Ba tình huống tích hợp chính gồm: ứng dụng web/mobile quản lý lịch và buổi tập hằng ngày, trợ lý AI dùng BYOAI hoặc 3 tool MCP chỉ đọc/tạo đề xuất, và luồng kiểm tra trùng giờ (`GET /api/v1/timeline`) kèm điều chỉnh lịch (`POST /api/v1/rescue-proposals`).

Nhóm theo dõi chất lượng tích hợp qua các chỉ số: thời gian từ lúc đăng ký đến khi xác nhận được kế hoạch đầu tiên, tỷ lệ retry cùng `Idempotency-Key` không tạo dữ liệu trùng (100%), mã lỗi `application/problem+json` rõ ràng dễ xử lý, số câu query cố định và độ trễ p95 trên workload xác định (`load_check.py` hiện đạt p95 27,83 ms với 3 client). Hiện nhóm chưa chạy pilot với người dùng thật hay đo SLO production nên không suy diễn tỷ lệ chấp nhận sản phẩm từ số lượng endpoint.

## Sửa dữ liệu đã ghi và mở kế hoạch cũ

`GET /week-plans?page=1&size=20&status=draft` trả tóm tắt có id để gọi detail. PATCH/DELETE Event, PATCH/DELETE Set và PUT/DELETE MealLog đều yêu cầu If-Match; Set dùng ETag của **buổi tập**. GET lại tài nguyên để xem kết quả và ETag mới. Không tự retry lỗi 412 với phiên bản mới vì có thể ghi đè người khác. MealLog PUT giữ snapshot cho món có itemId, món mới bỏ itemId; gửi đầy đủ mealType/loggedAt/items. Xóa nhật ký liên kết làm bữa dự kiến trở về planned.

Trình duyệt UP dùng POST `/auth/session` và `/auth/logout` với cookie HttpOnly và Origin cùng nguồn. REST trong các ví dụ phía trên tiếp tục dùng JSON `/auth/refresh`; tránh trộn hai cách rotation trên cùng refresh token. [Chi tiết tương thích, migration và luồng UI](../reports/ux-foundation.md).
