# ADR-003 — Timeline là read model của ba domain

Ngày 13/12/2026. Trạng thái: Implemented trên nhánh phát triển, chờ review theo PR; không ghi nhận nhóm/giảng viên đã duyệt. Thuộc G01/C14-3 trong [plan](../plan.md).

## Quyết định

Thêm GET `/api/v1/timeline` theo thay đổi additive, phiên bản candidate `1.3.0-timeline`. 32 operation Core giữ nguyên. Không thêm bảng, migration hay đường ghi. Timeline gọi `schedule_blocks` của Planner/Fitness/Nutrition; mỗi domain giữ owner predicate, lọc trạng thái và tính giờ kết thúc của mình. `scheduling.py` chứa value object thuần và thuật toán gom nhóm; orchestration không import model database của domain.

Đọc dưới `PlanningContext FOR UPDATE` cùng transaction request. Writer đang có luôn khóa context trước ghi domain; reader vì vậy chờ writer commit rồi đọc ba domain cùng revision. GET không bump revision, không sinh actual, không cập nhật representation. Trade-off: reader/writer cùng user bị tuần tự hóa; phù hợp demo một worker, cần đo lock contention trước tăng tải. Thay bằng snapshot isolation về sau phải bảo toàn quan hệ revision–resource.

Chọn khoảng `[fromDate,toDate)` theo IANA timezone, 1–7 ngày địa phương. Chuyển từng nửa đêm sang UTC thay vì cộng 24 giờ. Giữ nguyên mốc khối giao khoảng; loại khối kết thúc đúng đầu khoảng hoặc bắt đầu đúng cuối khoảng. Ngày bị bỏ hoàn toàn bởi đổi timezone và timezone không hợp lệ trả 422.

Tổng tối đa 500 khối. Mỗi interface SQL có LIMIT theo số chỗ còn lại + 1 để phát hiện vượt ngưỡng; lỗi 422 thay vì cắt dữ liệu. SQL chỉ lấy id, tên, trạng thái và mốc giờ cần dùng, bỏ snapshot JSON/note/set/log. Auth + kiểm revocation, context, ba domain và profile existence là 7 SELECT cố định; đã có test tăng số Event mà số truy vấn không đổi.

Gom nhóm overlap bằng sort + scan, O(n log n), response O(n). Mỗi nhóm là thành phần liên thông, không phải danh sách mọi cặp và không khẳng định tất cả cùng trùng nhau. Điều này tránh tối đa 124.750 cặp khi 500 khối trùng nhau. So sánh `<` giữ các khối kề nhau hợp lệ. Thứ tự theo start/end/blockId ổn định.

Event và buổi đang tập là `fixed`; workout/meal planned là `requires-confirmation`. Đây không phải quyền tự di chuyển. Buổi đang tập chưa có actual end giữ chỗ đến cuối range, `endEstimated=true`, nhóm liên quan mang nhãn `potential`. Availability chưa triển khai: trả `availabilityKnown=false`, không tính free slots. Profile tồn tại không chứng minh catalog/allergy đầy đủ; G02 vẫn phải kiểm ràng buộc chuyên ngành riêng.

## Kiểm chứng và phần tiếp theo

**Sửa portability sau CI:** lượt đầu Linux đạt 95 pytest và Docker restart nhưng browser nhận 422 với `Asia/Saigon`. Image slim có canonical timezone dùng trong Core nhưng thiếu alias browser gửi. Pin `tzdata==2026.6` trong cả requirements và lock để `ZoneInfo` có fallback, theo [hướng dẫn Python](https://docs.python.org/3/library/zoneinfo.html#data-sources) và [package do Python duy trì](https://pypi.org/project/tzdata/2026.6/). Một regression test tắt toàn bộ system TZPATH và xóa cache, kiểm alias Asia/Saigon/Ho_Chi_Minh và US/Eastern qua ngày DST. Không đổi timezone do browser gửi thành UTC hoặc bỏ kiểm tra input.

18 ca mới gồm thuật toán, ba domain, A/B, range/DST, 500/501, ongoing, không ghi actual/revision, SQL projection/query count và reader chờ writer PostgreSQL. Response success của toàn bộ 33 operation được validate bằng contract. Xem [Quality tuần 15](../reports/quality-T15.md).

G02–G05 (routine/template, Hybrid, RescueProposal, Decision Preview) còn mở. Chưa có opt-in/availability đầy đủ nên không dùng Timeline để tự sửa lịch. MCP/provider thật và các extension tiếp tục theo gate riêng.
