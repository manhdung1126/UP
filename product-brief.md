# UP — Phác thảo sản phẩm

*Adaptive Personal OS — Stay on track, even when life changes.*

UP là ứng dụng quản lý cá nhân giúp người dùng lên kế hoạch, theo dõi và điều phối công việc, học tập, tập luyện và ăn uống. Điểm tập trung không chỉ là gom các công cụ vào một nơi mà là giúp người dùng duy trì những mục tiêu quan trọng khi lịch trình hoặc điều kiện thực tế thay đổi. AI hỗ trợ hiểu yêu cầu, đề xuất và giải thích; người dùng quyết định trước khi áp dụng.

## Mục tiêu

- **Đồ án SOA:** xây dựng API thật, có hợp đồng rõ ràng, phân chia nghiệp vụ, dữ liệu bền vững, phân quyền, kiểm thử, quản lý phiên bản và một luồng điều phối nhiều module.
- **Portfolio:** thể hiện khả năng thiết kế hệ thống, lập lịch, xử lý đồng thời, tích hợp AI có kiểm soát và đánh giá bằng kết quả thực nghiệm thay vì chỉ làm CRUD.
- **Sản phẩm:** giảm công sức lập lại kế hoạch khi cuộc sống thay đổi; có thể phát triển thành hệ thống quản lý cá nhân dùng hằng ngày.
- **Dài hạn:** mở rộng sang học tập, tài chính và các tích hợp bên ngoài khi chúng thực sự đóng góp vào việc điều phối mục tiêu.

## Bài toán và người dùng

Một sinh viên có thể dùng Calendar để xem lịch học, TickTick để theo dõi bài tập, Hevy để ghi buổi tập và một ứng dụng khác để quản lý ăn uống. Từng công cụ làm tốt nhiệm vụ riêng, nhưng khi lịch học kéo dài hoặc có deadline mới, người dùng vẫn phải tự cân nhắc nên chuyển buổi tập, rút ngắn hay bỏ buổi; ăn lúc nào và có đủ thời gian làm bài hay không.

Vấn đề UP muốn kiểm chứng là **xung đột nguồn lực giữa các mục tiêu cá nhân**, đặc biệt là thời gian và những giới hạn do người dùng đặt ra. Không phải cứ có thêm một ứng dụng lập lịch là vấn đề được giải quyết.

Đối tượng thử nghiệm ban đầu là sinh viên có lịch học thay đổi, đang tập luyện và muốn duy trì sinh hoạt ổn định. Người trẻ đi làm có thể là phân khúc tiếp theo, nhưng chưa có khảo sát để kết luận mức sẵn sàng chi trả của từng nhóm.

## Các app có định hướng tương tự, cạnh tranh đã xuất hiện

Những nhận định dưới đây được tổng hợp từ các vòng nghiên cứu đối thủ trước của UP và tài liệu sản phẩm công khai đã tham khảo. Đây không phải khảo sát thị phần, đánh giá sử dụng trực tiếp mọi ứng dụng hay xác nhận danh sách tính năng mới nhất tại ngày viết.

### Đối thủ trực tiếp — Các ứng dụng có ý tưởng gần UP

#### Aiah — AI Life Operating System

**Mức độ tương đồng với UP: rất cao.** Aiah giới thiệu hệ thống lập kế hoạch tuần theo lịch và mục tiêu cá nhân, kết hợp workout, meal plan, thói quen và nhật ký; cũng theo đuổi điều chỉnh khi lịch thay đổi.

Website: [aiah.app](https://aiah.app/)

**Bài học cho UP:** Kết hợp công việc, tập luyện, dinh dưỡng và AI không còn đủ độc đáo. UP cần chứng minh việc điều phối liên module, giải thích đánh đổi và giữ lịch ổn định giúp người dùng giải quyết một tình huống cụ thể tốt hơn.

#### LifeOS — Personal workspace

**Mức độ tương đồng: cao về phạm vi sản phẩm.** Một hướng sản phẩm LifeOS tập trung hợp nhất task, lịch, routine, thói quen và dữ liệu cá nhân.

Website: [getlifeosapp.com](https://getlifeosapp.com/)

**Bài học cho UP:** Trải nghiệm thống nhất có giá trị, nhưng một dashboard nhiều số liệu chưa tự nó tạo ra năng lực ra quyết định. Không xây thêm module chỉ để có thêm một tab.

### Đối thủ theo từng module

#### Planner — Motion, Reclaim, Structured, Sunsama, TickTick

| Sản phẩm | Điểm đáng học | Hướng UP |
|---|---|---|
| [Motion](https://www.usemotion.com/) | Lập lịch theo deadline, ưu tiên và thời lượng | Giữ một engine lập lịch chung; ưu tiên khả năng giải thích khi thiếu thời gian |
| [Reclaim](https://reclaim.ai/) | Lịch linh hoạt, thói quen, bảo vệ thời gian, tự điều chỉnh | Không coi auto-rescheduling là điểm khác biệt riêng |
| [Structured](https://structured.app/) | Timeline dễ đọc và Replan | Today-first; xử lý những việc bị gián đoạn |
| [Sunsama](https://www.sunsama.com/) | Daily planning, timeboxing, khối lượng công việc | Hiển thị capacity và đánh đổi, không nhồi kín lịch |
| [TickTick](https://ticktick.com/) | Task, calendar, recurring, quản lý công việc hằng ngày | Giữ thao tác nhập liệu và theo dõi cơ bản đủ tiện dụng |

Planner không cần cạnh tranh bằng toàn bộ chức năng của các ứng dụng chuyên biệt. Vai trò của nó là quản lý nguồn lực thời gian và xác định những hoạt động có thể thực hiện.

#### Fitness — Hevy, Fitbod, MacroFactor Workouts

| Sản phẩm | Điểm đáng học | Hướng UP |
|---|---|---|
| [Hevy](https://www.hevyapp.com/) | Routine, ghi set, lịch sử, progressive overload, tích hợp AI/MCP | Ghi tập nhanh, giữ dữ liệu thực tế chính xác; API cũng có giá trị với consumer bên ngoài |
| [Fitbod](https://fitbod.me/) | Điều chỉnh buổi tập theo thời gian, thiết bị và mục tiêu | Tạo biến thể ngắn hoặc phù hợp điều kiện thay đổi |
| [MacroFactor Workouts](https://macrofactor.com/workouts/) | Tiến trình tập và điều chỉnh chương trình | Tách routine dự kiến khỏi set thực tế; không cố xây thuật toán huấn luyện tương đương ngay |

**Bài học:** Adaptive Workout đã có trên thị trường. UP cần kiểm chứng lợi ích khi đặt quyết định tập luyện trong toàn bộ lịch và mục tiêu của người dùng.

#### Nutrition — MacroFactor, WAO, Eat This Much

| Sản phẩm | Điểm đáng học | Hướng UP |
|---|---|---|
| [MacroFactor](https://macrofactor.com/) | Tracking và điều chỉnh mục tiêu dinh dưỡng theo dữ liệu | Giữ phép tính xác định bằng code, không cố thay thế thuật toán chuyên sâu |
| [WAO](https://wao.vn/) | Món ăn Việt và giảm ma sát ghi nhận | Chú ý ngữ cảnh món quen thuộc, khẩu phần, dữ liệu có nguồn |
| [Eat This Much](https://www.eatthismuch.com/) | Meal planning theo sở thích, lịch và ngân sách | Lựa chọn bữa thay thế dựa trên template và ràng buộc thực tế |

**Bài học:** UP không cần xây database hàng chục nghìn món ngay. Meal Template của những bữa người dùng thường ăn có thể mang lại giá trị lập kế hoạch với chi phí nhập liệu thấp hơn.

#### Study và Finance — MyStudyLife, YNAB

[MyStudyLife](https://mystudylife.com/) tập trung lịch học, bài tập và kỳ thi. [YNAB](https://www.ynab.com/) tập trung phân bổ ngân sách theo ưu tiên. Đây là hướng tham khảo dài hạn; chưa xây hai module độc lập trong đồ án. Giai đoạn hiện tại dùng Task cho việc học, deadline và ngân sách ăn uống tự đặt trong preferences.

## Định hướng sản phẩm

**Tầm nhìn:** Personal Super App.

**Giá trị cốt lõi:** Adaptive Personal OS — điều phối và duy trì mục tiêu khi hoàn cảnh thay đổi.

**Tính năng mũi nhọn:** Rescue My Day — giúp người dùng phục hồi kế hoạch thay vì phải lập lại từ đầu.

**Chiến lược công nghệ:** API-first, AI-native; thuật toán và nghiệp vụ độc lập với nhà cung cấp AI; Modular Monolith và MCP/Integration Service độc lập.

Điểm khác biệt cần kiểm chứng là sự kết hợp của bốn năng lực: thích nghi liên lĩnh vực, giải thích đánh đổi, hạn chế xáo trộn và hữu ích ngay cả khi người dùng chưa nhập đủ dữ liệu. Chưa thể gọi đây là lợi thế cạnh tranh đã được chứng minh.

## Rescue My Day

Ví dụ: người dùng có lịch học bổ sung 16:00–18:30, trùng buổi tập 17:00–18:15. Tối còn bài tập SOA cần 90 phút trước 22:00 và muốn giữ giờ nghỉ 22:30.

| Phương án minh họa | Lịch thay đổi | Đánh đổi |
|---|---|---|
| Giữ buổi tập hôm nay | Tập 18:40–19:15, chọn bữa tối nhanh, làm bài 20:00–21:30 | Giảm 40 phút tập dự kiến, thay đổi bữa ăn |
| Giữ nguyên routine | Chuyển buổi tập sang một slot 75 phút ngày mai, giữ bữa ăn và bài tập hôm nay | Thay đổi lịch ngày mai; chỉ hợp lệ khi đã xác nhận slot khả dụng |
| Bỏ buổi và tiếp tục | Giữ lịch học, ăn và làm bài | Có thể thiếu một buổi tập; chỉ xét nếu người dùng cho phép |

Các phương án trên là ví dụ UX, không phải lịch được tính từ dữ liệu thật. Engine phải kiểm tra cả thời gian di chuyển/chuẩn bị nếu có dữ liệu, deadline, lịch khóa, dị ứng và các giới hạn liên quan. Không có phương án hợp lệ thì báo rõ giới hạn tìm kiếm, không tự phá ràng buộc.

## Các module

### Planner — Adaptive Planner

- Task, Event, deadline, độ ưu tiên, thời lượng ước tính và time block.
- Lịch cố định/linh hoạt, thời gian khả dụng, lịch lặp theo tuần (mở rộng có điều kiện trong đồ án).
- Timeline tổng hợp Planner, Fitness, Nutrition. Mỗi module sở hữu thời gian của resource mình, không lưu một Event trùng giờ cho gym/bữa ăn.
- Conflict detection và Hybrid Repair (Greedy + Selective Repair); chỉ điều chỉnh hoạt động được phép trong hôm nay và ngày mai.

### Fitness — Training Continuity

- Thư viện Exercise, WorkoutSession, WorkoutSet, lịch sử và tổng volume.
- Routine là chương trình dự kiến, buổi đã lên lịch giữ snapshot nội dung; set chỉ được ghi sau khi thực hiện.
- Ba lựa chọn thích nghi: Short Session, Move Session, Skip & Resume. Rút ngắn hoặc bỏ buổi cần được người dùng cho phép. Không tự tăng tải để bù buổi đã bỏ.
- Virtual Trainer, phân tích chuyển động và đếm rep là hướng R&D sau môn học, không chặn core.

### Nutrition — Adaptive Meal Planning

- Giữ Food, MealLog, NutritionProfile và NutritionTarget; tính kcal/macro bằng code.
- Meal Template lưu bữa thường dùng, thành phần, khẩu phần, thời gian chiếm dụng và giá ước tính nếu biết.
- PlannedMeal khác MealLog. Nhận kế hoạch không được tính calories đã ăn. MealLog giữ snapshot dinh dưỡng lịch sử.
- Chọn bữa thay thế trong tập món có dữ liệu phù hợp; không coi dữ liệu dị ứng hoặc chi phí chưa biết là an toàn/phù hợp.

### Weekly Planner — Personal Orchestration

Plan tạo cam kết mới, Rescue sửa cam kết hiện có, Review đối chiếu với thực tế. WeekPlan và RescueProposal là hai resource riêng nhưng dùng chung khả năng thu thập context, kiểm tra ràng buộc và lập lịch. Fitness/Nutrition cung cấp biến thể nghiệp vụ; engine chung xếp lịch toàn cục. Không sao chép business logic của domain sang Orchestrator.

### AI Action Layer

AI chuyển yêu cầu tự nhiên thành intent có cấu trúc, hỗ trợ diễn giải phương án; backend kiểm quyền, tính số liệu, sinh/kiểm lịch và áp dụng. Có manual, Mock Provider, một provider adapter thật (nếu có quyền API) và export/import BYOAI dự phòng. MCP là PoC kết nối độc lập; chỉ đọc context và tạo proposal, không apply. Không dùng subscription như API credits mặc định.

### Identity và trải nghiệm chung

Identity quản lý tài khoản, phiên, quyền, timezone, preferences; bảo vệ dữ liệu cá nhân. Today hiển thị lịch và xung đột; Plan chuẩn bị kế hoạch; Capture ghi nhanh task/set/bữa ăn; Review xem tiến độ thật. Các màn hình chuyên biệt vẫn tồn tại. Người dùng không cần hoàn tất cả ba module mới dùng được UP.

## Trải nghiệm và nguyên tắc

- First Value trước, personalization sau; seed/preset chỉ là mẫu, không tự coi là dữ liệu thật.
- Dữ liệu thiếu phải hiển thị rõ; không suy ra người dùng chưa ăn hoặc toàn bộ thời gian chưa khai báo là rảnh.
- Ràng buộc bắt buộc được kiểm tra trước khi chấm điểm. Giữ mục tiêu và ít xáo trộn là hai chính sách ưu tiên khác nhau.
- Xem trước thay đổi, người dùng chọn một phương án hoàn chỉnh; không ghi actual khi chấp nhận plan.
- Ngày không có xung đột vẫn dùng Today, Capture và tracking. AI không khả dụng thì các nghiệp vụ cơ bản và Rescue theo form vẫn chạy.

## Phạm vi phiên bản đầu

| Mức | Nội dung |
|---|---|
| Course Core | 5 UC đã cam kết, 32 operations ứng viên (27 baseline + 5 bổ sung), dữ liệu thật và chất lượng API |
| Golden Rescue | 5 operation bổ sung, lũy kế 37; có thể seed routine/template/preferences minh bạch để demo. Chỉ nhận khi đủ nguồn lực |
| Connected/Adaptive mở rộng | 15 operation còn lại, lũy kế tối đa 52; thêm quản lý routine/template, lịch lặp, chỉnh lịch và nhập liệu |
| PoC | MCP stdio gọi REST Core; một provider adapter nếu có quyền và ngân sách |

Không xem demo seed là product MVP dùng dài hạn. Cần thêm quản lý dữ liệu, sửa bản ghi sai, onboarding và kiểm thử người dùng trước pilot thật. Chi tiết phạm vi, endpoint và phân công nằm trong [plan.md](plan.md); hướng dài hạn trong [plan-roadmap.md](plan-roadmap.md).

## Kiểm chứng giá trị

Thử nghiệm đề xuất với 8–12 người trong phân khúc ban đầu: hỏi về một lần lịch bị phá vỡ gần đây, cho họ giải quyết cùng tình huống bằng cách cũ và prototype UP. Đo time-to-first-value, thời gian xử lý, tỷ lệ chọn phương án, mức hữu ích và việc quay lại. Không xem tỷ lệ accept là bằng chứng người dùng đã thực hiện thành công. North Star ứng viên: số tình huống được giải quyết và người dùng thực sự thực hiện phương án mỗi tuần.

Kết quả kỹ thuật v0.4 mới là thử nghiệm cục bộ: 17 unit tests thuật toán, 240 tình huống synthetic kiểm bằng oracle (187/190 tình huống có nghiệm trên lưới 5 phút được Hybrid tìm thấy; 3 misses), 6 test SQLite transaction. Chưa có PostgreSQL integration, MCP thật, khảo sát người dùng hay đánh giá độc lập bên ngoài. Nguồn chi tiết: `review-rounds-6-9.md`, `oracle-audit.txt`, `transaction-spike.txt` trong gói design review v0.4 lưu riêng; chưa merge vào repository.
