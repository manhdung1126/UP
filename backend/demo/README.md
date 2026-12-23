# Demo native trên Mac Intel

Course Core hiện có 32 API và luồng WeekPlan đầy đủ. Xem [demo WeekPlan](../../reports/demo-core.txt), [collection Core](../../reports/UP-core.postman_collection.json) và [báo cáo nghiệm thu](../../reports/report-core.md). Walkthrough Fitness 15 bước bên dưới vẫn dùng được; các bằng chứng ngày 02/12 thuộc mốc Tuần 13.

Chạy FastAPI và PostgreSQL **17.7 thật** trực tiếp trên macOS Intel. Cần Python 3.13; bộ khởi động dùng một API worker và hạ ưu tiên tiến trình. Lần thiết lập đầu tải khoảng 51 MB PostgreSQL và các Python wheel. Các lần sau dùng lại thư viện, khóa và database đã lưu.

## 1. Khởi động

Trong Finder, mở thư mục `backend/demo`, nhấp đúp **01-start.command**. Đợi dòng `SẴN SÀNG`. Chrome mở hai tab:

- Giao diện: <http://127.0.0.1:8000/>.
- Swagger của backend thật: <http://127.0.0.1:8000/docs>.

Hoặc chạy từ thư mục gốc repository:

```sh
zsh backend/demo/01-start.command
```

Địa chỉ kiểm tra là <http://127.0.0.1:8000/ready>. Kết quả mong đợi là `{"status":"ready"}`. Trên máy khác, dùng [Docker Compose](../../README.md#chạy-course-core-với-docker-compose).

## Monitoring và logging: truy vết bất thường

Sau khi thiết lập môi trường ở bước 1, nhấp đúp [07-monitoring-logging.command](07-monitoring-logging.command). Nhấn Enter để chuyển bước. Demo dùng FastAPI TestClient trong tiến trình riêng, không gọi máy chủ đang chạy. PostgreSQL chỉ được dừng nếu demo tự khởi động nó.

1. **Bình thường:** `/healthz` và `/ready` cùng trả 200.
2. **Giả lập lỗi kết nối:** `/healthz` vẫn trả 200, `/ready` trả 503. Bỏ giả lập, `/ready` trả 200.
3. **Token không hợp lệ:** đối chiếu `X-Request-ID` của phản hồi 401 với `requestId` trong log. Route chỉ ghi mẫu `/api/v1/meal-logs/{id}`, không ghi UUID bữa ăn, token hay query.
4. **Gửi dồn:** cùng client gửi 31 POST không có token tới `/api/v1/week-plans` trong 60 giây. 30 lần đầu trả 401; lần thứ 31 trả 429 và header `Retry-After: 60`. Demo đối chiếu toàn bộ ID và mã HTTP với log. Không tạo kế hoạch.

**Tra lại:** lấy ID từ response header (Postman hoặc Network trong trình duyệt). Từ gốc repo, thay giá trị bên dưới bằng ID vừa nhận:

```sh
rid='X-Request-ID-vua-nhan'
grep -F -- "$rid" .local-demo/trace-*.jsonl  # demo 07
grep -F -- "$rid" .local-demo/api.log        # API chạy bằng 01-start
```

Mỗi lượt demo in đường dẫn log riêng, chỉ lưu trên máy. Xem `timestamp` (UTC), `method`, `route`, `status` và `durationMs`. Nhiều 401 sát nhau hoặc 429 là tín hiệu cần kiểm tra, không chứng minh có tấn công. ID chỉ nối một phản hồi với một request; log không ghi tài khoản hay IP.

## 2. Demo từng request

Nhấp đúp **02-demo.command**. Phóng to chữ Terminal bằng `⌘ +` để trình chiếu. Mỗi màn hình có tên bước, câu giải thích, request, mã HTTP kỳ vọng. Đọc câu `NÓI:`, nhấn **Enter**, chỉ kết quả cho thầy rồi chuyển bước.

| Enter lần | Thao tác thật | Kết quả cần giải thích |
| --- | --- | --- |
| 1 | Đăng ký A | 201; mật khẩu được xử lý và lưu hash ở backend |
| 2 | Đăng nhập A | 200; lấy token để xác thực các request sau |
| 3 | Đọc danh mục bài tập | 200; lấy UUID bài tập đã seed trong PostgreSQL |
| 4 | Tạo buổi tập | 201; `in_progress`, ID thật, ETag phiên bản đầu |
| 5 | Thử thêm hiệp với reps = 0 | 422; lỗi đầu vào, chưa tạo hiệp |
| 6 | Thêm hiệp 10 reps × 50 kg | 201; ghi một set, ETag của session tăng |
| 7 | Đọc lại cùng ID | 200; đúng 1 set, `totalVolumeKg=500` |
| 8 | Thêm hiệp bằng ETag cũ | 412; chống cập nhật trên phiên bản cũ |
| 9 | Đọc buổi tập khi không có token | 401; cần xác thực |
| 10 | Đăng ký B | 201; người dùng khác với A |
| 11 | Đăng nhập B | 200; B có token hợp lệ riêng |
| 12 | B đọc ID buổi tập của A | 404; chặn truy cập dữ liệu người khác |
| 13 | A kết thúc buổi tập bằng ETag mới | 200; chuyển sang `completed` |
| 14 | A thêm hiệp sau khi hoàn tất | 409; thao tác sai trạng thái dù ETag đúng |
| 15 | A đọc lại | 200; vẫn `completed`, 1 set, 500 kg |

Tool gửi HTTP tới backend thật theo method, URL, headers và body trong collection `reports/UP-week13.postman_collection.json`. Token/UUID/ETag được giữ tự động. Các câu kiểm tra của tool Python được viết riêng; để chạy nguyên các script Postman, dùng Newman như phần kiểm chứng bên dưới. Không có phản hồi dựng sẵn. JWT và mật khẩu được ẩn trong phần request/response trình chiếu.

Mỗi lần chạy tạo hai tài khoản demo và một buổi tập mới. Gõ `q` trước khi gửi để dừng. Dữ liệu đã ghi vẫn được giữ. Nên thực hiện trong khoảng 7–10 phút vì access token có thời hạn 15 phút.

## 3. Xem đúng dữ liệu đó trên giao diện

Sau bước 15, Terminal in **email A và mật khẩu demo**:

1. Mở <http://127.0.0.1:8000/>.
2. Điền email A và mật khẩu vừa in, bấm **Đăng nhập**.
3. Bấm **Tập luyện** ở thanh bên.
4. Trong **Buổi tập của bạn**, tìm `Demo tuần 13 - Fitness`, bấm **Xem buổi tập**.
5. Chỉ phần chi tiết: **Đã hoàn tất**, **1 hiệp**, **500 kg**, **10 reps × 50 kg**.
6. Nhấn `⌘ R`, đợi khôi phục phiên rồi mở lại buổi tập. Dữ liệu vẫn có trong PostgreSQL.

Thông tin đăng nhập của lần demo gần nhất nằm trong `.local-demo/last-demo.json`, chỉ ở máy local và không được đưa lên Git. Khóa database/JWT nằm riêng trong `.local-demo/config.json`.

## 4. Đọc trực tiếp database

Nhấp đúp **03-database.command** để mở **http://127.0.0.1:8081/**. Đây là Pgweb kết nối trực tiếp PostgreSQL, dùng kết nối chỉ đọc. Trong danh sách bên trái:

1. Bấm **workout_sessions**, tab **Rows**: tìm tên buổi tập vừa tạo trên Swagger; đối chiếu cột `id`, `title`, `user_id`, `status` và `version`.
2. Bấm **workout_sets**, tab **Rows**: đối chiếu `session_id` bằng ID của buổi tập; xem `reps=10`, `weight_kg=50`.
3. Bấm **Structure** để xem cột và kiểu dữ liệu; **Constraints** để xem khóa và liên kết.
4. Nhấn `⌘ R` rồi chọn lại bảng để tải dữ liệu mới nhất sau khi gọi API.

Để xem bản tóm tắt bằng SQL trên Terminal, chạy `.venv-up/bin/python backend/demo/local.py db`. Lệnh này đọc **cùng sessionId** của lần hoàn tất walkthrough gần nhất:

```text
status: completed / version: 3 / số set: 1 / volume: 500
```

Nói: “Đây là dữ liệu trực tiếp PostgreSQL. ID trùng với response API; `workout_sets.session_id` liên kết đến `workout_sessions.id`.”

Nếu thầy muốn xem sau khi khởi động lại cả API và PostgreSQL, chạy:

```sh
.venv-up/bin/python backend/demo/local.py restart
.venv-up/bin/python backend/demo/walkthrough.py --verify-saved
.venv-up/bin/python backend/demo/local.py db
```

Lệnh xác minh đăng nhập mới rồi GET lại ID đã lưu; không tạo session thay thế. Giữ thư mục `.local-demo` để giữ dữ liệu. Bộ local này dùng database riêng `up_week13_demo`, không sửa `.env` của Compose.

## 5. Kết thúc

Nói: “Tuần 12 nhóm hoàn thành thiết kế, contract và mock. Tuần 13 đã có backend và database thật, xác thực, kiểm tra owner, validation, ETag và trạng thái nghiệp vụ. Course Core đã có WeekPlan import/accept/reject; demo riêng theo reports/demo-core.txt.”

Nhấp đúp **04-stop.command** để dừng dịch vụ, giữ database. Đóng cửa sổ Terminal của walkthrough chỉ kết thúc walkthrough; API/database tiếp tục chạy đến khi dùng lệnh stop hoặc tắt máy.

Lệnh stop cũng dừng Pgweb. Muốn mở lại Pgweb, chạy lại `03-database.command`; khi API chưa chạy, nút này tự khởi động hệ thống local.

## Kiểm chứng trước buổi demo

```sh
# Kiểm tra cả 15 bước qua HTTP, không chờ Enter.
.venv-up/bin/python backend/demo/walkthrough.py --auto

# Chạy nguyên collection và JavaScript assertions của Postman (Node đã có).
npm exec --yes --package=newman@6.2.1 -- newman run reports/UP-week13.postman_collection.json
```

Kiểm giao diện tùy chọn dùng Chrome cài sẵn và Playwright trong thư mục local:

```sh
npm install --prefix .local-demo/tools --ignore-scripts --no-audit --no-fund playwright@1.58.2
node backend/demo/check-ui.cjs
```

Kiểm này chỉ mở một Chrome profile tạm: Swagger 62 operation, đăng nhập và đọc đúng buổi tập 500 kg, reload/khôi phục phiên, bố cục 390 px. Đóng Chrome kiểm tra sau khi chạy. Kết quả nằm ở `.local-demo/ui/`.

## Khi gặp lỗi

- Không kết nối: chạy lại **01-start.command**, kiểm tra `/ready`.
- Cổng 8000 hoặc 55432 đang được dùng: bộ khởi động sẽ báo và dừng, không tự tắt tiến trình khác.
- Token hết hạn vì dừng giải thích quá lâu: chạy lại **02-demo.command** để bắt đầu một lần demo mới.
- Chẩn đoán: xem `.local-demo/api.log` và `.local-demo/postgres.log`.

Nguồn binary PostgreSQL: [embedded-postgres](https://github.com/leinelissen/embedded-postgres), từ [Zonky binaries](https://github.com/zonkyio/embedded-postgres-binaries). Gói `@embedded-postgres/darwin-x64@17.7.0-beta.15` được kiểm SHA-512 trước khi giải nén; giấy phép đi kèm bản tải local. Ứng dụng vẫn dùng migration, seed và code backend đã có của dự án.

## Tuần 14–15

`05-tests.command` chạy ba ca xác nhận/replay, partial accept/reject và ownership trên `up_core_test`. Bản YAML của hai collection nằm trong `reports/UP Course Core WeekPlan/` và `reports/UP - Demo API thật Tuần 13/`; JSON vẫn được giữ để các lệnh Newman ở trên chạy được. Đừng điền token/mật khẩu thật vào các file sẽ commit.

Xem [quickstart và Timeline](../../api/quickstart.md), [kiểm chứng Quality](../../reports/quality-T15.md) và [lifecycle](../../reports/lifecycle-T15.md). UI Công việc & lịch có bộ chọn ngày cho lịch tổng hợp; lịch giữ nguyên dữ liệu khi chỉ xem.

## Routine, bữa mẫu và Rescue

Bản hiện tại có 62 API, migration head 0005. Tạo routine tại Tập luyện; khai báo bản ngắn, bài thiết yếu và số hiệp tối thiểu nếu muốn dùng rút ngắn. Tại Dinh dưỡng, tạo thực phẩm riêng/bữa mẫu, rồi lên lịch. Điền bữa từ mẫu chỉ tạo form; phải xác nhận khẩu phần thực tế rồi lưu nhật ký.

Ở Công việc & lịch, chọn tối đa ba hoạt động tương lai trong hôm nay/ngày mai, nhập giờ rảnh và tick từng thay đổi cho phép. Tìm phương án chỉ tạo preview. Kiểm giờ, số hiệp, khẩu phần, kcal và giá ước tính rồi mới áp dụng. Lỗi 409 do ngữ cảnh/hạn dùng cần tạo preview mới. Nếu không tìm thấy phương án, sửa lịch hoặc giới hạn của chính bạn; thuật toán không tự nới điều kiện.

Kiểm browser và persistence tuần tự, dùng Playwright ngoài checkout:

```sh
UP_PLAYWRIGHT_PATH="$PWD/.local-demo/tools/node_modules/playwright" node backend/browser-connected.cjs
.venv-up/bin/python backend/demo/local.py restart
.venv-up/bin/python backend/check_connected_restart.py
```

`.local-demo/connected-ui-saved.json` có thông tin tài khoản kiểm tra, mode 600; không đưa file này vào evidence/Git. Xem [báo cáo Connected/Rescue](../../reports/connected-rescue.md).
