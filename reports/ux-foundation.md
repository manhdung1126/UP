# Connected UP — sửa dữ liệu và thao tác hằng ngày

Ngày 13/12/2026. Nhánh `dung/ux-foundation`, tiếp nối PR #14 (`b70473c`). Đây là bước 1 và phần điều hướng Today của bước 2 trong thứ tự cải thiện trải nghiệm đã thống nhất. API candidate `1.4.0-ux`: **42 operation** = 32 Core + Timeline + 9 bổ sung. Báo cáo/evidence T15 trước đó là snapshot lịch sử của 33 operation, không dùng kết quả cũ để nghiệm thu thay đổi mới.

## Hành vi người dùng

- Sửa/xóa sự kiện từ danh sách hoặc mở form sửa từ Timeline. Giữ Task khi xóa Event; sửa giờ phải có kết thúc sau bắt đầu. Lỗi 412 giữ nội dung đang nhập; Hủy sửa rồi mở lại để lấy phiên bản mới.
- Sửa/xóa từng hiệp của buổi đang tập hoặc đã hoàn tất. Volume tính lại trên các hiệp còn hiệu lực; không đổi buổi hoàn tất thành đang tập, không dùng lại số hiệp đã xóa. Có thể hủy form sửa.
- Sửa giờ, loại bữa, ghi chú và số phần; thêm/bỏ món trong nhật ký. Món giữ `itemId` dùng snapshot dinh dưỡng cũ, món thêm mới dùng catalog hiện tại. Đổi số phần tính từ giá trị một phần trước khi nhân, tránh sai số lặp tại mốc làm tròn 0,5 kcal. Xóa nhật ký liên kết đưa bữa dự kiến về `planned` để ghi lại; giữ liên kết ban đầu trong lịch sử.
- Kế hoạch đã lưu có danh sách, phân trang, lọc trạng thái và nút mở. ID còn ở mục nâng cao. Danh sách chỉ trả tóm tắt của chủ tài khoản; GET không sinh kế hoạch hay đổi trạng thái.
- Lịch ngày nằm trên các form; có nút mở buổi tập, ghi bữa đã ăn hoặc sửa Event. Task có Hoàn thành và Xếp vào lịch, điền tiêu đề, liên kết và thời lượng để người dùng kiểm tra trước khi lưu.
- Reload khôi phục phiên bằng cookie; access token vẫn chỉ ở memory, không lưu token vào localStorage/sessionStorage. Access hết hạn được gia hạn và retry đúng một lần, giữ body/ETag/idempotency key. Refresh dùng một promise trong tab và Web Locks giữa các tab khi trình duyệt hỗ trợ.
- Phiên hết hạn hoàn toàn yêu cầu đăng nhập lại, giữ form trong memory của tab cho cùng tài khoản. Đăng nhập tài khoản khác hoặc đăng xuất xóa dữ liệu cũ khỏi DOM. Sau refresh phải kiểm lại owner bằng `/users/me`; cookie đổi chủ ở tab khác sẽ hủy pending write trước khi retry và xóa draft cũ, tránh gửi nội dung sang tài khoản mới. Form chưa lưu có cảnh báo trước khi rời/reload trang, và xác nhận trước khi thay form. Không hứa khôi phục bản nháp sau khi đóng tab hay mất trình duyệt.

## Hợp đồng và tính nhất quán

| Operation mới | Phiên bản cần gửi |
| --- | --- |
| PATCH/DELETE `/events/{id}` | ETag của Event |
| PATCH/DELETE `/workout-sessions/{id}/sets/{setId}` | ETag của **WorkoutSession**, trả lại ETag mới của buổi |
| PUT/DELETE `/meal-logs/{id}` | ETag của MealLog |
| GET `/week-plans` | Không có tác dụng ghi |
| POST `/auth/session`, POST `/auth/logout` | Cookie HttpOnly + header Origin cùng nguồn |

Mọi sửa/xóa domain khóa PlanningContext trước tài nguyên, kiểm owner/version, tăng revision và ghi `ResourceChange` trong cùng transaction. Thiếu If-Match: 428; cũ: 412; khác chủ hoặc đã xóa: 404. 204 không có JSON body. ResourceChange là lịch sử riêng trong DB, không có API công khai hay chức năng undo trong gói này. Không log body/cookie/token.

Migration **0003** thêm ba cột `deleted_at` và bảng lịch sử, tổng 17 bảng. Chạy Alembic head trước API; `/ready` kiểm cả schema mới. Downgrade từ chối nếu có lịch sử hoặc dữ liệu đã xóa, tránh mất history/khôi phục dữ liệu vô tình. Khi đã có correction data, giữ schema và code hiểu xóa mềm, hoặc dùng backup đã kiểm chứng; không triển khai lại code cũ bỏ qua `deleted_at`.

Cookie `up_refresh`: HttpOnly, SameSite Strict, path `/api/v1/auth`, 7 ngày; Secure trên HTTPS. Endpoint cookie yêu cầu Origin đúng (403 nếu thiếu/sai). Login và JSON `/auth/refresh` giữ tương thích REST cũ; consumer REST tiếp tục tự quản lý token, không trộn rotation JSON với cookie cũ trong cùng phiên. Logout thu hồi family của cookie; replay refresh thu hồi family. Sau reverse proxy cần cấu hình scheme/host tin cậy để Origin và Secure đúng; local native dùng HTTP loopback.

## Kiểm chứng

Local regression: **106 passed, 0 failed, 1 warning trong 55,97 giây**; warning Starlette/httpx đã có từ baseline. Browser cuối: **23 nhóm, 265 response API quan sát**, desktop 1440/mobile 390; 9 console error có chủ ý (401/404/412/abort), không có lỗi ngoài allowlist. Contract 42/42, 0 khác biệt; Spectral 0 error; Ruff/syntax/diff check đạt. Không cộng các lượt chọn lọc hoặc chạy lại vào số test độc lập.

Kết quả cuối và fingerprint nguồn được ghi trong `evidence/ux-foundation/verification.json`; browser report và ảnh desktop/mobile cùng thư mục. Các lần thất bại trong lúc phát triển đã phát hiện race chờ form của test và sai số chia khẩu phần; không được tính là lượt nghiệm thu đạt.

Chạy trên Mac Intel, tuần tự, nice 10, một API worker, DB test riêng kết thúc `_test`. Không chạy benchmark mới vì thay đổi này tập trung vào tính đúng và khả năng thao tác. Bộ Quality T15 trước đó giữ nguyên số liệu và giới hạn của nó.

## Thứ tự tiếp theo

1. Routine, copy kết quả gần nhất, thực phẩm/bữa mẫu và tổng ăn trong ngày.
2. Kế hoạch đủ bảy ngày và form sửa đề xuất; JSON là lựa chọn nâng cao.
3. G02 domain variants → G03 Hybrid Repair giới hạn → G04 proposal/apply → G05 decision preview. Today ở gói này là điều hướng; chưa hoàn thành G05 hoặc Rescue.

Chưa merge/release thay reviewer; các duyệt nhóm/giảng viên và nghiệm thu backup/restore của T15 vẫn mở.
