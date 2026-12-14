# Hoàn thiện giao diện sử dụng hằng ngày

Bản tiếp nối Connected + Rescue, nhánh `dung/everyday-experience`, dựa trên `dung/ux-foundation` sau khi PR #16 được merge vào nhánh này. Gói này hoàn thiện phần giao diện của Khách; tài liệu T14/T15 và bằng chứng trước đó giữ nguyên theo từng mốc. API domain vẫn **62 operation**, migration vẫn **0005**.

## Trải nghiệm đã hoàn thiện

- **Mở app lần đầu:** popup gồm 5 bước giới thiệu Hôm nay, tập luyện, dinh dưỡng và kế hoạch/điều chỉnh lịch. Có minh họa chuyển động, tiến độ, quay lại, chọn bước, bỏ qua, đóng bằng Escape và mở lại ở nút **Hướng dẫn**. Nội dung minh họa không tạo công việc, lịch hay nhật ký. Hiệu ứng ngắn chỉ chạy khi mở/chuyển bước; chế độ giảm chuyển động của thiết bị được tôn trọng.
- **Hôm nay:** ba lối tắt đến thêm việc, ghi buổi tập và ghi bữa ăn. Công việc mới chỉ cần tên. Các trường ưu tiên, thời hạn, liên kết và chi tiết nằm trong phần mở rộng. Trạng thái trống có nút dẫn tới đúng form.
- **Tập luyện:** có tên buổi mặc định, tìm bài ngay tại nơi ghi hiệp, tìm trong form buổi tập mẫu. Thời gian, ghi chú và mức gắng sức được thu gọn. Thông số hiệp cũ chỉ điền form; lưu hiệp và hoàn tất buổi vẫn là thao tác riêng. Thiết lập bản ngắn và bài thiết yếu có phần mở rộng riêng.
- **Dinh dưỡng:** ghi bữa ăn ở trước hồ sơ tùy chọn; tìm món tại chỗ, xem lượng một phần và nhập số phần thực tế. Thêm thực phẩm riêng có form thu gọn và ghi chú tùy chọn; không yêu cầu người dùng nhập nguồn kỹ thuật. Tạo/sửa bữa mẫu tự mở đúng phần cần dùng; lên lịch từ mẫu là lựa chọn riêng.
- **Kế hoạch tuần:** nội dung đề xuất hiển thị tên bài, hiệp/lần/tạ, món và khẩu phần; tài nguyên đã lưu hiển thị thông tin để đọc và thao tác. UUID, nguồn kỹ thuật và JSON payload được bỏ khỏi luồng thông thường. BYOAI export/import vẫn có trong lựa chọn nâng cao. Thêm vào lịch và điều chỉnh lịch đều giữ bước xác nhận.
- **Thông báo và điện thoại:** phản hồi thành công/lỗi dễ hiểu, giữ nội dung khi gặp dữ liệu cũ. Toast không che thanh điều hướng điện thoại và được dọn khi chuyển khu vực. Header xuống hàng trên màn hình nhỏ; cả bốn khu vực vừa màn hình 320/390 px.
- **Thông tin ứng dụng:** nguồn dữ liệu và liên kết API chuyển vào mục chủ động mở. Thực phẩm seed minh họa vẫn mang nhãn **Dữ liệu mẫu / mẫu tham khảo**; bỏ nguồn khỏi card không biến dữ liệu mẫu thành dữ liệu dinh dưỡng đã kiểm chứng.

Popup dùng native dialog để chặn tương tác nền, hỗ trợ bàn phím và trả lại focus. Trình duyệt chỉ lưu cờ `up.guide.v1.seen=1` trong localStorage; không lưu tài khoản, token hay nhật ký ở đây. Storage bị chặn vẫn dùng được hướng dẫn. Đăng xuất dọn dữ liệu riêng, nội dung thông tin ứng dụng và thông báo cũ. Access token vẫn trong memory, refresh cookie HttpOnly như nền tảng trước.

## Kiểm chứng

Các lượt local chạy tuần tự, ưu tiên thấp trên Mac Intel; một API worker và PostgreSQL thật. Không chạy lại benchmark tải vì gói này thay đổi giao diện.

| Kiểm tra | Kết quả local |
| --- | --- |
| Browser Core | 23 nhóm đạt; 382 response API quan sát; lỗi console thuộc các tình huống cố ý 401/404/412/mất response |
| Browser Connected | 6 nhóm đạt; không có page error; thư viện → tuần → chỉnh mục → xác nhận → Rescue cancel/stale/apply |
| Browser Experience mới | 10 nhóm đạt; không có page error; first entry, keyboard, storage bị chặn, giảm chuyển động, form tối giản, search trả về sai thứ tự, thông tin nguồn, mobile, logout |
| Phiên đăng nhập PostgreSQL | 3 passed, 1 warning Starlette/httpx đã có, 2,22 giây; database `_test` riêng |
| Contract/runtime | 62/62 operation, 0 khác biệt; `/experience.js` là static asset, không vào OpenAPI |
| Kiểm tra mã | Cú pháp JavaScript, Ruff file backend thay đổi, Prettier frontend và `git diff --check` đạt |

Core/Connected local chạy trước tinh chỉnh cuối về vị trí/dọn toast; CI chạy lại cả ba bộ browser trên nguồn của PR, cùng toàn bộ pytest, Docker deployment và hai lượt kiểm persistence sau restart. Không cộng các lần chạy lại hoặc test chọn lọc vào số test độc lập của bộ pytest đầy đủ. Các lần test thất bại trong lúc phát triển không được ghi là đạt.

Bằng chứng và fingerprint: [evidence/everyday-experience](evidence/everyday-experience/verification.json). Ảnh [desktop](evidence/everyday-experience/ui/01-welcome-desktop.png), [điện thoại](evidence/everyday-experience/ui/02-welcome-mobile.png), [Hôm nay](evidence/everyday-experience/ui/03-today.png), [kế hoạch dễ đọc](evidence/everyday-experience/ui/04-readable-week.png), [ghi bữa trên điện thoại](evidence/everyday-experience/ui/05-meal-mobile.png). Chỉ dùng tài khoản kiểm thử; bằng chứng không chứa thông tin đăng nhập/cookie/token.

Sau khi khởi động demo, chạy từng lệnh browser riêng với Playwright đã cài ở vị trí bạn chọn:

```sh
export UP_PLAYWRIGHT_PATH="$PWD/.local-demo/tools/node_modules/playwright"
export UP_DEMO_URL=http://127.0.0.1:8000
node backend/browser-check.cjs
node backend/browser-connected.cjs
node backend/browser-experience.cjs
.venv-up/bin/python backend/run_tests.py --local-demo backend/tests/test_browser_sessions.py -q
PYTHONPATH=backend .venv-up/bin/python backend/check_contract.py
```

Browser Experience dùng Chrome profile tạm, tự đăng ký tài khoản kiểm thử và ghi dữ liệu thật vào database demo được chỉ định. Không chạy các lệnh này với tài khoản/dữ liệu production. CI cài runner ngoài checkout và chỉ upload thư mục evidence đã chọn; state chứa credentials trong `.local-demo/` không được upload.

## Bàn giao theo phân công

**Phần Khách đã triển khai trong gói này:** popup hướng dẫn có animation, nội dung hướng người dùng, thu gọn form, thao tác nhanh, tìm kiếm tại nơi nhập, kế hoạch dễ đọc, thông báo và bố cục điện thoại. Có kiểm tra tự động và ảnh để review.

**Phần Dũng tiếp tục phụ trách:** thay/kiểm chứng dữ liệu dinh dưỡng mẫu, backend và vận hành khi đưa lên máy đích, backup/restore, tải/SLO phù hợp, tổng hợp báo cáo/slide/bằng chứng T15 và chuẩn bị bản release để nhóm duyệt. Các gate duyệt kiến trúc/scope, MCP/provider nếu nằm trong scope cuối và đánh giá với người dùng thật vẫn theo plan.

Kiểm tra tự động chứng minh các luồng trên chạy được; chưa thay thế quan sát người dùng thật tự hoàn thành tuần đầu. PR cần reviewer theo quy trình nhóm; gói giao diện này không tự đánh dấu toàn bộ tuần 15 hay nghiệm thu production là hoàn thành.
