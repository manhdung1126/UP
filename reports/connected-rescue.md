# Connected UP và Rescue có xác nhận

[PR #16](https://github.com/manhdung1126/UP/pull/16) · [CI hiện tại](https://github.com/manhdung1126/UP/pull/16/checks). Candidate `1.6.0-rescue` trên nhánh `dung/connected-planning`, tiếp nối `dung/ux-foundation` (PR #15). Contract/runtime **62 operation**: 32 Core + Timeline + 9 UX + 16 tái sử dụng/chỉnh kế hoạch + 4 Rescue. Báo cáo T14/T15 và UX trước đó giữ nguyên như snapshot lịch sử. Đây là bản triển khai để review, chưa phải release được nhóm/giảng viên nghiệm thu.

## Những thao tác đã tiện hơn

1. **Tập luyện:** tạo, sửa, xóa routine; chọn bài, số hiệp/reps/tạ, thời lượng và bản ngắn tùy chọn. Khai báo bài thiết yếu và số hiệp tối thiểu. Lên lịch chỉ tạo buổi dự kiến. Có thể điền routine từ buổi tập hoặc điền thông số hiệp đã ghi gần nhất; người dùng vẫn phải lưu mẫu/kết quả thực tế riêng.
2. **Dinh dưỡng:** thêm thực phẩm riêng theo nguồn đã chọn; tạo/sửa/xóa bữa mẫu với số phần, thời lượng và giá ước tính tùy chọn. Điền từ mẫu chỉ mở bản nháp bữa đã ăn. Tổng kcal/macro trong ngày chỉ cộng nhật ký còn hiệu lực theo múi giờ tài khoản; không coi chưa ghi là bỏ ăn.
3. **Kế hoạch tuần:** chế độ mặc định tạo đủ bảy ngày, dùng routine và bữa mẫu đã chọn. Chọn ba ngày tập tạo đúng ba buổi trải đều. Các mục được nhóm theo ngày; form chỉnh tiêu đề, giờ và nội dung từng mục, giữ ID. Muốn thay nội dung khác mẫu phải bỏ liên kết mẫu. Nhận toàn bộ hoặc từng phần vẫn dùng ETag/idempotency như Core. Mock một ngày và BYOAI JSON nâng cao vẫn dùng được.
4. **Khi lịch đổi:** mở phần điều chỉnh (mặc định thu gọn để thao tác Task/Event vẫn ở gần lịch ngày), chọn tối đa ba buổi/bữa dự kiến của hôm nay/ngày mai, nhập khoảng giờ có thể sử dụng và chọn từng thay đổi cho phép. Xem trước giờ, số hiệp, khẩu phần, kcal/macro và giá trước/sau. Tạo preview chưa ghi thay đổi vào lịch. Hủy/từ chối giữ dữ liệu; chỉ nút áp dụng sau xác nhận mới cập nhật các hoạt động dự kiến.

Form giữ nội dung khi gặp lỗi phiên bản. Chỉnh mục có cảnh báo khi bỏ bản nháp. Các mẫu và preview riêng được xóa khỏi DOM khi đăng xuất/đổi tài khoản. Desktop 1440 và mobile 390 px được kiểm tra bằng browser tự động.

## Cách thử tình huống liên module

1. Khởi động bằng launcher native hoặc Compose; `/ready` phải thành công sau migration head **0005**. Đăng ký, đăng nhập và tạo hồ sơ dinh dưỡng.
2. Tạo thực phẩm theo nhãn và hai bữa trưa: bữa thường 30 phút/50.000 VND, bữa nhanh 10 phút/20.000 VND. Khai báo số phần thực tế của từng mẫu. Nếu có dị ứng, chỉ dùng nguồn đủ dữ liệu; seed mặc định chưa được coi là an toàn cho dị ứng.
3. Tạo routine 75 phút, bản ngắn 35 phút, bài thiết yếu ba hiệp/tối thiểu hai. Lên lịch ngày mai lúc 17:00; lên lịch bữa thường lúc 18:00.
4. Thêm Event cố định 17:00–18:30 ngày mai. Trong Rescue chọn buổi tập/bữa ăn và nhập giờ rảnh 16:45–19:15. Cho phép dời buổi, dời bữa, dùng bản ngắn và thay bằng bữa nhanh đã chọn. Chưa tick cho phép thì không tự nới điều kiện.
5. Xem phương án 35 phút + bữa 10 phút. Đối chiếu khẩu phần/kcal/giá, rồi xác nhận. Event giữ nguyên, hai tài nguyên dự kiến tăng version; không tạo WorkoutSet hoặc MealLog.
6. Tạo preview khác rồi sửa Task/Event: apply preview cũ phải báo 409, giữ nguyên lịch và yêu cầu tạo lại. Thiếu If-Match trả 428; ETag cũ 412. Khi gửi lại đúng request apply với cùng key, kết quả được replay, không ghi thêm lần nữa.

Kịch bản browser dùng thực phẩm riêng 250 kcal/phần: mẫu thường 1,5 phần = 375 kcal; mẫu nhanh 0,5 phần = 125 kcal. Đây là số liệu minh họa của nhãn kiểm thử. Không mặc định giảm năng lượng là tốt hơn hoặc đáp ứng mục tiêu dinh dưỡng của ngày.

## Hợp đồng bổ sung

| Resource | Operation |
| --- | --- |
| `/workout-routines`, `/meal-templates` | GET list, POST create, GET detail, PUT, DELETE, POST `{id}:schedule` — 12 tổng |
| `/foods` | POST thực phẩm riêng |
| `/nutrition-summary?date=YYYY-MM-DD` | GET tổng các snapshot nhật ký trong ngày địa phương |
| `/exercises/{id}/last-set` | GET hiệp đã ghi gần nhất của chính tài khoản, bỏ hiệp đã xóa |
| `/week-plans/{id}/items/{item_id}` | PATCH typed item chưa nhận, dùng ETag của WeekPlan |
| `/rescue-proposals` | POST kết quả ready/needs_context/no_solution/no_changes |
| `/rescue-proposals/{id}` | GET proposal đã lưu, không chạy lại thuật toán |
| `/rescue-proposals/{id}:apply` | POST optionId, If-Match và Idempotency-Key |
| `/rescue-proposals/{id}:reject` | POST từ chối draft với If-Match |

List có phân trang và owner predicate. Thực phẩm riêng không lọt vào catalog/export/log/template tài khoản khác. Tên allergen được chuẩn hóa để bộ lọc không bị vượt qua bằng chữ hoa/khoảng trắng. Giá chưa biết là `null`, không phải 0. Không có hồ sơ dinh dưỡng thì không tự chọn bữa thay thế; dị ứng hoặc chế độ ăn không kiểm chứng được sẽ loại biến thể.

## Thiết kế và giới hạn tìm kiếm

`reusable.py` quản lý thư viện; các module Fitness/Nutrition cung cấp snapshot, biến thể và thao tác apply. `rescue.py` điều phối, `repair.py` là thuật toán thuần không truy cập DB. Không thêm dependency hay solver daemon.

Snapshot lấy dưới PlanningContext lock, rồi transaction được đóng trước tìm kiếm. Sau tìm kiếm, lấy lock lại và kiểm revision trước khi lưu proposal. Tối đa ba hoạt động, ba biến thể mỗi hoạt động và hai cách xếp (Selective Repair/Full Greedy): **54 lượt xếp**, tối đa ba option. Khoảng thời gian được xử lý liên tục theo biên thật, không ép lưới 5 phút. Candidate được loại trùng, so sánh mức thay đổi nội dung, số mục đổi và độ dịch giờ.

Proposal giữ option bất biến, hết hạn sau tối đa 15 phút hoặc lúc hoạt động cũ bắt đầu. Apply kiểm owner, version, context revision, hạn dùng, giờ hiện tại, availability và xung đột. Nhiều domain, lịch sử ResourceChange, revision, kết quả và replay cùng một transaction. Hỏng bước sau phải rollback bước trước. Task/Event được giữ cố định; công việc có hạn chót còn mở phải có ước lượng và đủ tổng thời gian Event tương lai trước hạn. Thiếu dữ liệu hoặc mới dành một khoảng ngắn thì yêu cầu bổ sung ngữ cảnh. Không di chuyển Task trong phiên bản này.

`no_solution` chỉ nói chưa tìm thấy trong tập biến thể/cách xếp giới hạn; không chứng minh vô nghiệm hoặc tối ưu. Xung đột giữa các mục cố định yêu cầu sửa thủ công. Giờ rảnh phải được nhập; không suy khoảng trống của Timeline thành availability. Bản nháp tuần sử dụng cửa sổ gợi ý 06:00–22:30 để tránh cam kết đã có, không coi đó là giờ rảnh đã khai báo. Ngày kín được giữ trong bản nháp kèm yêu cầu chỉnh; accept vẫn kiểm tra đầy đủ. Thực đơn minh họa không được coi là kế hoạch đáp ứng kcal mục tiêu.

Không tìm thấy reference prototype trong workspace. Mã Hybrid này được triển khai mới theo mô tả trong plan. Không tuyên bố tái lập 17 test, 61 tình huống hoặc oracle 240 ca của baseline lịch sử. Oracle mới chỉ kiểm 12 trường hợp nhỏ trong unit test; cần mở rộng đánh giá trước khi tăng scope.

## Migration và vận hành

0004 thêm owner thực phẩm, hai bảng thư viện và snapshot trên buổi/bữa dự kiến. 0005 thêm RescueProposal; tổng 20 bảng domain. Seed thực phẩm công khai có owner null. Update/delete mẫu không sửa tài nguyên đã lên lịch. Readiness kiểm cột/bảng mới; launcher và Compose upgrade head trước mở API.

Downgrade bị chặn nếu có dữ liệu thư viện/snapshot/Rescue cần bảo toàn. Giữ schema và code tương thích hoặc dùng backup đã kiểm chứng. Không tự chạy code cũ bỏ qua xóa mềm. State kiểm browser chứa tài khoản được giữ trong `.local-demo/` mode 600 và không được upload vào evidence.

Rate limit tạo Rescue là 30 request/phút theo IP/path trong một process. API v1/additive, Core mock/BYOAI giữ tương thích. Chưa có scoped token riêng cho MCP hoặc server nhiều replica.

## Kiểm chứng mới

- **142 passed, 0 failed, 1 warning, 80,16 giây** trên PostgreSQL native riêng `_test`. Warning Starlette/httpx đã có từ baseline. Bao gồm ownership, snapshot, sửa mục, migration round trip, DST/ngày địa phương, no_solution/needs_context, strict permissions, rollback, release lock trong tìm kiếm, expiry/stale và concurrent same-key apply. Không cộng các lượt chọn lọc/chạy lại vào số test độc lập.
- Browser Core (trước tinh chỉnh thu gọn Rescue; CI kiểm lại giao diện cuối): **23 nhóm**, 358 response API quan sát; chỉ các lỗi console có chủ ý trong allowlist. Browser mới: **6 nhóm**, không có page error; đủ các luồng thư viện → tuần → sửa → nhận, thiếu ngữ cảnh/không có phương án, reject/cancel/stale/regenerate/apply và mobile/logout.
- Restart cả PostgreSQL/API native rồi đăng nhập mới: **6 tài nguyên** giữ nguyên dữ liệu (buổi, bữa dự kiến, Event, routine, bữa mẫu và proposal đã áp dụng). So sánh giá trị JSON; không so byte serialization giữa JavaScript và Python vì số `20`/`20.0` tương đương.
- Contract **62/62, 0 khác biệt**, success body của đủ 62 operation được validate; Spectral không có error; Ruff trên app/các file mới hoặc sửa và kiểm cú pháp/diff đạt. Giới hạn checker được nêu trong output; không thay thế runtime business tests.
- Benchmark tuần tự, nice 10, Intel i5-5350U, một client/API worker: mười mẫu HTTP độc lập sau một warmup; generate p50/p95 **34,447/45,635 ms**, apply **32,907/49,714 ms**, không lỗi ngoài dự kiến. Cả setup + warmup + pacing 0,2 giây mất 6,194 giây. Đây là smoke nhỏ; p95 mười mẫu là mẫu lớn nhất, không phải SLO hoặc kiểm tải production.
- Ba fixture thuật toán thuần, mỗi baseline chạy 5 giây: Selective, Full và Hybrid đều tìm được 2/3; Hybrid p95 0,446 ms. Không chứng minh Hybrid tốt hơn baseline trên ba fixture này. Không so độ trễ engine trực tiếp với HTTP. Chi tiết và fingerprint ở [evidence/connected-rescue](evidence/connected-rescue/verification.json).

Các lượt thất bại trong lúc phát triển đã phát hiện lỗi chuyển kiểu số khẩu phần và khác cách serialize số giữa hai runtime; không được tính thành lượt nghiệm thu đạt. CI bổ sung browser mới và kiểm lại sau restart Docker, chạy tuần tự với các bước Core hiện có.

## Việc còn lại sau gói này

Chưa có thử nghiệm với người dùng thật nên chưa kết luận use case đã đủ tiện cho pilot. Nên quan sát người dùng tự tạo tuần đầu, ghi một buổi/bữa và xử lý một xung đột; đo thời gian, bước nhầm và mức hiểu đánh đổi. Còn preferences giờ rảnh/nghỉ lưu lâu dài, lịch lặp, weekly review, tìm/chọn trong thư viện lớn, nhập lịch/ICS và các chức năng privacy/export/deletion trước pilot.

MCP/provider, backup/restore tại máy đích, SLO/tải nhiều người, đóng góp cá nhân, duyệt ADR/scope, xuất slide T15 và final release vẫn cần xử lý riêng theo gate trong plan. Các PR được mở để review; không tự merge, gắn final tag hoặc ghi các gate con người là hoàn thành.
