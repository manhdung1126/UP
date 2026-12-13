# UP — Roadmap phát triển dài hạn

**Tiếp nối UX 13/12/2026:** sửa/xóa dữ liệu, danh sách WeekPlan, phiên trình duyệt và điều hướng Today được triển khai trên `dung/ux-foundation`; 42 operation candidate. [Phạm vi và kiểm chứng](reports/ux-foundation.md). Đây là bước nền tảng, không đánh dấu G02–G05/Rescue hoàn tất; số operation trong bảng scope v0.4 bên dưới là baseline thiết kế lịch sử.

**Định hướng:** Adaptive Personal OS
**Cập nhật:** 06/12/2026
**Trạng thái:** Roadmap đề xuất theo Product Foundation và Design Review v0.4; không phải cam kết đã triển khai.

[product-brief.md](product-brief.md) trình bày định vị và nghiên cứu sản phẩm. [plan.md](plan.md) xác định việc cần làm trong đồ án SOA Tuần 13–15. Roadmap này giữ tầm nhìn sau môn học; mỗi giai đoạn được mở khi có đủ bằng chứng, không chạy theo số lượng module.

**Hiện trạng 06/12/2026:** Course Core đã triển khai 32/32 operation, gồm WeekPlan import/accept/reject, replay và UI xác nhận. Migration 0002 có 16 bảng; các module phối hợp qua service interface và một Unit of Work. C00–C05, Q01–Q04 đã hoàn tất kỹ thuật: kiểm local, fresh checkout/Docker CI trên Linux và bản bàn giao tám slide PPTX/PDF. Xem [báo cáo Core](reports/report-core.md), [backlog](design/backlog.md) và [release candidate](reports/release-core.md). Timeline/Rescue, Extension và Integration vẫn có điều kiện. Phê duyệt ADR, nghiệm thu máy đích được chỉ định và phát hành tag được theo dõi riêng.

## 1. Tầm nhìn

UP hướng tới một hệ thống quản lý cá nhân có khả năng thích nghi: người dùng quản lý các mục tiêu, thực hiện kế hoạch, ghi nhận kết quả và điều chỉnh khi điều kiện thay đổi. Planner, Fitness, Nutrition là ba mảng đầu tiên; Study và Finance được bổ sung khi chúng cung cấp dữ liệu hoặc khả năng ra quyết định mà hệ thống hiện tại chưa có.

Giá trị cốt lõi là **điều phối và duy trì mục tiêu**, không phải xây bản sao thu nhỏ của từng ứng dụng chuyên biệt. Rescue My Day là điểm bắt đầu để kiểm chứng giá trị đó; Today, Plan, Capture và Review tạo trải nghiệm sử dụng thường xuyên. API là sản phẩm có hợp đồng rõ ràng cho web app và consumer bên ngoài. AI hỗ trợ hiểu yêu cầu và giải thích lựa chọn, không thay thế quyền sở hữu dữ liệu và quyết định của người dùng.

## 2. Các giai đoạn phát triển

| Giai đoạn | Kết quả chính | Điều kiện chuyển tiếp |
|---|---|---|
| 0 — Course Core | UC1–5, API thật, PostgreSQL, auth, WeekPlan, 32 operations ứng viên | Core + Quality hoàn thành theo rubric, spec/runtime khớp |
| 1 — Connected UP | Timeline, routine, meal templates, preferences, chỉnh dữ liệu, onboarding | Các module có thể dùng hằng ngày và dữ liệu đủ tin cậy |
| 2 — Adaptive UP | Rescue hôm nay/ngày mai, Hybrid Repair, Decision Preview, Review | Luồng áp dụng thật, PG concurrency, có phản hồi người dùng |
| 3 — AI-native UP | Một provider adapter, MCP local; sau đó cân nhắc remote integration | Scoped auth, fallback, chi phí/độ trễ đo được |
| 4 — Product Pilot | Mobile/PWA, import lịch, privacy/export/deletion, usability và retention | Có nhu cầu lặp lại, feedback, quy trình sửa lỗi dữ liệu |
| 5 — Domain Expansion & R&D | Study, Finance, CP-SAT, Virtual Trainer theo bằng chứng | Mỗi hướng có PoC riêng, baseline, test và lý do mở rộng |

Thứ tự trên là độ trưởng thành của sản phẩm, không phải waterfall cứng. Golden Slice (32 Core + 5 operation = 37) được phép triển khai sớm bằng seed minh bạch trước khi tất cả CRUD Connected UP hoàn thành, nếu đủ capacity. MCP là PoC nâng cao duy nhất trong đồ án và có thể thử sớm khi Core/Golden/Quality không bị ảnh hưởng. Target contract v0.4 đầy đủ là 52 operations, gồm 15 extension ngoài 37; không mặc định toàn bộ là deadline của môn SOA.

```mermaid
flowchart LR
    A[Course Core] --> B[Connected UP]
    A --> C[Golden Rescue]
    B --> D[Adaptive UP]
    C --> D
    D --> E[AI-native UP]
    D --> F[Product Pilot]
    E --> F
    F --> G[Study / Finance / R&D]
```

## 3. Giai đoạn 0 — Course Core

**Mục đích:** hoàn thành đồ án bằng hệ thống thật có thể clone, chạy, kiểm thử và bảo vệ. Căn cứ công việc chi tiết nằm trong plan.md; không tăng scope vì có AI hỗ trợ viết code.

- Identity: tài khoản, JWT, refresh rotation/revocation, authorization và ownership.
- Planner: Task, Event, deadline/duration, owner, validation, version.
- Fitness: Exercise catalog có nguồn, WorkoutSession và WorkoutSet, ghi dữ liệu thực tế và lịch sử.
- Nutrition: Food, MealLog, NutritionProfile/Target, snapshot dữ liệu bữa đã ăn; PlannedMeal internal để WeekPlan không ghi actual giả.
- WeekPlan: mock, export/import BYOAI, typed draft, accept/reject, transaction và chống trùng.
- Engineering: migration/seed, Compose, OpenAPI design-first, Spectral/Redocly/Prism, pytest/Postman, API load/security/lifecycle/DX, release evidence.

**Đầu ra:** 5 UC hoàn chỉnh, ít nhất một luồng E2E thật, test negative/ownership, API contract đã duyệt, báo cáo hiệu năng và bảo mật. Mock Provider chỉ thay nguồn AI, không thay backend hoặc DB. Không gọi R0 hoàn thành nếu mới demo Prism.

## 4. Giai đoạn 1 — Connected UP

**Mục đích:** làm các module hữu ích khi sử dụng riêng và cùng nhau, giảm ma sát tạo dữ liệu. Phát triển dần từ những gì đã có trong Course Core.

| Hạng mục | Nâng cấp | Lý do |
|---|---|---|
| Identity/preferences | Timezone, availability, rest time, mục tiêu và ngân sách ăn tùy chọn | Lập lịch dựa trên giới hạn thật |
| Planner | Event edit/delete, recurring weekly, time blocking, time budget | Tạo và sửa lịch đủ tiện dụng |
| Fitness | WorkoutRoutine, RoutineExercise, planned session, previous sets, quick logging | Không phải nhập lại buổi tập thường xuyên |
| Nutrition | MealTemplate, MealTemplateItem, PlannedMeal và favorite meals | Dùng lại bữa quen thuộc; phân biệt dự kiến/đã ăn |
| Timeline | Aggregate theo thời gian, hiển thị source, fixed/flexible, missing coverage | Một timeline đọc dữ liệu nhiều domain mà không nhân bản |
| UX | Today-first, Capture nhanh, preset tự chọn và chỉnh sửa | Nhận giá trị trước khi hoàn tất onboarding |

Lịch lặp bản đầu: một thứ mỗi request, tối đa 12 occurrence, giờ địa phương và timezone IANA; xử lý giờ DST không hợp lệ, không sửa cả chuỗi ngoài ý muốn. Chưa cần full recurrence engine. Routine/template chỉ có create/list/detail trong extension contract hiện tại; khả năng update/delete, sửa log sai, data deletion và xử lý lịch sử cần bổ sung trước pilot lâu dài. Khi chỉnh template, snapshot buổi/bữa đã duyệt không tự thay đổi.

**Đầu ra:** người dùng có thể tạo/chỉnh dữ liệu cần cho lịch, nhìn các cam kết trên Today, ghi set/bữa thật, không bị mất dữ liệu sau reload. Có đường sửa dữ liệu sai và kiểm thử luồng thực tế. Thử onboarding với preset và nhập thủ công; đo thời gian tạo giá trị đầu tiên thay vì yêu cầu khai báo hết hồ sơ.

## 5. Giai đoạn 2 — Adaptive UP

### 5.1 Rescue My Day

Khi lịch học hoặc công việc thay đổi, UP xác định các hoạt động bị ảnh hưởng, sinh lựa chọn, xếp lịch toàn cục, kiểm tra hard constraints, chấm điểm và cho người dùng duyệt. Phạm vi sửa ban đầu là phần còn lại của hôm nay và ngày mai theo timezone địa phương; có thể đọc mục tiêu cả tuần nhưng không tự sửa ngoài horizon.

Golden demo: một Event học bù trùng buổi tập, có deadline bài tập và giờ nghỉ; so sánh phương án giữ routine với rút ngắn buổi tập và đổi bữa. Seed routine/template chỉ phục vụ demo kỹ thuật; bản dùng thật phải có input có thể chỉnh. Không có phương án thì hiển thị `no_solution` theo giới hạn tìm kiếm; nếu thiếu ràng buộc cần thiết thì `needs_context`. Không tự dời lịch khóa, bỏ buổi, thay bữa hay nới deadline.

### 5.2 Thuật toán điều phối

- Domain Variants: Planner mô tả task/duration/deadline; Fitness tạo biến thể full/short/move/skip hợp lệ; Nutrition lựa chọn meal dựa trên thành phần, thời lượng, giá ước tính và opt-in. Các domain không tự tranh slot.
- Hybrid Repair: Full Greedy + Selective Repair, tối đa 3 hoạt động bị ảnh hưởng, 3 biến thể mỗi hoạt động, 54 lượt lập lịch. Validate toàn cục, loại trùng, xếp hạng theo `preserve_goals` hoặc `minimize_changes`. Giải thích thay đổi bằng thời lượng, số block, mục tiêu dự kiến thay vì điểm sức khỏe giả.
- Proposal có typed actions, options bất biến, user chọn một option. ETag, context revision, per-user row lock, ACID và idempotency; không tự áp dụng từ AI.
- Chỉ nâng số hoạt động/phạm vi thời gian sau khi test cho thấy có lợi ích. Xung đột dây chuyền, hard deadline và các khoảng rảnh phân mảnh là ca cần khảo sát thêm.

**Baseline thực nghiệm v0.4:** 17 unit tests pass, 61 tình huống giả lập; Hybrid và Full/Selective đều tìm 59/61. Oracle 240 case nhỏ, 190 có nghiệm trên lưới 5 phút, Hybrid tìm 187 và bỏ lỡ 3; không cam kết tối ưu. 6 test SQLite chứng minh protocol mẫu, chưa thay PG test. Kế hoạch tiếp theo là chuyển reference sang Core, kiểm domain thật, so sánh với oracle/fixtures lớn hơn và đo API p95.

### 5.3 Weekly Review và vòng phản hồi

Sau khi có plan/actual đúng nghĩa, tổng hợp mục tiêu tuần với dữ liệu thực tế. Phân biệt chưa ghi log với không thực hiện. Hiển thị các task đã hoàn thành, buổi tập dự kiến/đã tập, lượng dinh dưỡng đã ghi nhận và phần thiếu dữ liệu. Gợi ý điều chỉnh kế hoạch tiếp theo dựa trên số liệu đã xác nhận, không tự suy diễn hành vi hoặc hiệu quả sức khỏe từ số phút/volume. Lưu preferences và lịch sử chọn phương án bằng PostgreSQL; chưa cần mô hình học hành vi riêng.

**Đầu ra:** chạy E2E trên DB thật, rollback/concurrency/idempotency pass; test no_solution, missing context, stale và expiry. Người dùng thử prototype/feature với tình huống thật và cho phản hồi về time-to-resolve, độ hữu ích và khả năng duy trì mục tiêu. Không xem số lượng proposal được sinh là thành công.

## 6. Giai đoạn 3 — AI-native UP

### 6.1 AI Provider và Action Layer

Giữ một contract intent thống nhất cho form thủ công, Mock Provider, provider thật và BYOAI export/import. Model dùng structured output để hiểu yêu cầu, làm rõ sở thích và giải thích kết quả; Core tính số liệu, kiểm quyền và thực hiện nghiệp vụ. Ưu tiên một provider chính thức, chỉ chọn sau khi xác nhận quyền API, chi phí, quota và chất lượng schema. Không yêu cầu tài khoản AI trả phí để dùng tracking hoặc Rescue rule-based.

| Cách tích hợp | Vai trò | Điều kiện |
|---|---|---|
| Mock | Demo/test xác định, fixture có nhãn | Bắt buộc giữ |
| Export/Import | Dự phòng dùng trợ lý tùy chọn | Xem trước dữ liệu xuất; JSON luôn validate |
| Official Provider Adapter | Natural language intent và giải thích | Quyền API, timeout, ngân sách, secret quản lý server |
| MCP | AI consumer độc lập khai thác Core | Client thật, scope, lỗi mạng xử lý đúng |
| Local LLM | Tùy chọn nghiên cứu sau | Đo tài nguyên, độ trễ, tỷ lệ JSON hợp lệ |

Subscription ChatGPT/Gemini không mặc định bao gồm API credits. Không lấy cookie/token trình duyệt hay dùng API không chính thức. Không đưa key vào repo/frontend/log hoặc tự chuyển sang nhà cung cấp trả phí khi lỗi. Export tối thiểu dữ liệu, có consent và thông báo rõ phạm vi.

### 6.2 MCP

PoC local stdio trong tiến trình độc lập, gọi REST Core qua HTTP. Ba tool: `get_today_context`, `get_schedule_conflicts`, `create_rescue_proposal`; token chỉ `context:read` và `proposal:create`. Core chịu trách nhiệm authorize, không cấp quyền apply cho MCP. Test list/call thực tế, timeout, Core down, sai scope và khác owner. Khi ổn định mới nghiên cứu remote MCP với HTTPS, OAuth/authorization chính thức, token audience, scope/revocation, audit và consent. Không triển khai token passthrough hoặc public server thiếu auth.

Nếu người dùng muốn dùng AI trong UP mà không cần mở chatbot riêng, frontend có thể cung cấp giao diện intent/preview trên cùng action contract. Không cần thêm multi-agent chỉ để gọi ba domain. Một REST consumer độc lập là phương án dự phòng của đồ án, không được gọi là MCP đã triển khai.

**Đầu ra:** consumer gọi API thật, tạo proposal được và không thể apply, fallback hoạt động, độ trễ/chi phí có ghi nhận. Chỉ mở tích hợp mới nếu tăng giá trị hoặc giảm ma sát đủ rõ.

## 7. Giai đoạn 4 — Product Pilot

Đây là bước chuyển từ demo đồ án sang sản phẩm có người dùng thực tế. Ưu tiên chất lượng nhập liệu, trải nghiệm và dữ liệu trước khi mở rộng domain.

### 7.1 Trải nghiệm và khả năng dùng hằng ngày

- Today: hiển thị việc quan trọng, xung đột và cam kết tiếp theo; không hiển thị số liệu vô nghĩa khi thiếu log.
- Capture: nhập Task, set và meal nhanh, reuse template, correction và undo phù hợp; không thay đổi actual ngoài ý muốn.
- Plan: tạo lịch ngày/tuần, import lịch một chiều hoặc file ICS có kiểm soát; chưa làm sync hai chiều khi chưa xử lý conflict, duplicate và quyền.
- Rescue: xuất hiện theo nhu cầu hoặc cảnh báo xung đột, không tự chạy liên tục; người dùng chủ động yêu cầu và chọn phương án.
- Review: đối chiếu thực tế và mục tiêu, giải thích dữ liệu thiếu. Responsive web/PWA trước; chỉ làm native khi có nhu cầu thiết bị cụ thể.

### 7.2 Trust, dữ liệu và vận hành

Thêm export dữ liệu, sửa/xóa bản ghi cá nhân, quản lý consent tích hợp, privacy, thu hồi quyền và kiểm tra bảo mật. Backup/restore, migration rollback, health/readiness, monitoring lỗi và chi phí. Đánh giá license nguồn Exercise/Food, media và template; seed có nguồn không đồng nghĩa được quyền phân phối mọi asset. Không đưa dữ liệu sức khỏe nhạy cảm thật vào pilot nếu chưa có quy trình bảo vệ phù hợp.

### 7.3 Kiểm chứng thị trường

Thử 8–12 người ở nhóm sinh viên vừa học vừa tập. Tập trung vào hành vi gần đây thay vì hỏi "bạn có thích ý tưởng không". Cho thực hiện cùng tình huống bằng phương pháp hiện tại và UP; ghi thời gian, lỗi, số bước, tỷ lệ chấp nhận, lý do từ chối và kết quả thực tế. Theo dõi việc quay lại sử dụng khi phát sinh tình huống mới; không chỉ đo số lần click Rescue.

| Giả thuyết | Bằng chứng cần thu | Quyết định nếu không đạt |
|---|---|---|
| Người dùng thường gặp xung đột nhiều mục tiêu | Tình huống thật và tần suất tự báo cáo | Thu hẹp vào nhóm nhu cầu rõ hơn |
| Rescue tiết kiệm công sức | So sánh task test với tự sửa lịch | Cải thiện UX hoặc bỏ bớt automation |
| Người dùng chấp nhận nhập ngữ cảnh | Thời gian onboarding, abandonment, feedback | Giảm trường bắt buộc, import/preset có kiểm soát |
| Điều phối đa domain có giá trị | So sánh Planner-only với Planner+Fitness/Nutrition | Không phát triển module không tạo thêm giá trị |
| Có tiềm năng trả tiền | Phỏng vấn và thử giá minh bạch sau khi có giá trị | Không kết luận dựa trên tuổi hoặc nghề nghiệp |

Chỉ sau khi kiểm chứng sử dụng lặp lại mới nghiên cứu phân khúc người đi làm trẻ, mô hình freemium hoặc subscription. Chưa chốt giá, doanh thu hay quy mô thị trường vì chưa có dữ liệu.

## 8. Giai đoạn 5 — Mở rộng domain và R&D

### 8.1 Study — Adaptive Learning Allocation

Ban đầu học tập đã biểu diễn được bằng Task, deadline, Event. Chỉ tách Study khi cần quản lý môn/chủ đề, mức độ nắm vững và lịch ôn tập mà Planner không biểu diễn hợp lý.

- StudySession, môn học, chủ đề, exam deadline, kết quả tự kiểm tra.
- Retrieval practice và spaced repetition; đánh giá theo kết quả nhớ/hiểu, không chỉ số giờ.
- Cung cấp workload/priority cho Orchestrator, điều chỉnh phiên ôn khi lịch thay đổi.
- RAG chỉ khi cần truy vấn tài liệu/ghi chú phi cấu trúc; phải kiểm nguồn, quyền file và đánh giá câu trả lời. Không bắt buộc Vector DB cho dữ liệu có cấu trúc.

**Điều kiện mở:** người dùng thật có nhu cầu lập lịch học theo tiến độ; có workflow và test riêng, không tạo module chỉ để quản lý thêm CRUD.

### 8.2 Finance — Resource Budget Management

Giai đoạn đầu dùng ngân sách ăn tự đặt trong preferences (ước tính, không phải giao dịch thật). Finance về sau cung cấp giới hạn tài chính cho Meal Alternatives và kế hoạch tuần.

- Tài khoản/danh mục/giao dịch, ngân sách và mục tiêu tiết kiệm.
- Phân biệt planned expense và actual transaction; không coi chi phí món ước tính là khoản tiền đã chi.
- Cho phép người dùng nhập/điều chỉnh dữ liệu; kiểm định dạng tiền, quyền và lịch sử.
- Chưa kết nối ngân hàng hoặc thanh toán trực tiếp. Những tích hợp đó cần đánh giá pháp lý, bảo mật và consent riêng.

**Điều kiện mở:** chứng minh ngân sách là ràng buộc thường xuyên ảnh hưởng quyết định; nguồn dữ liệu chi phí đủ tin cậy.

### 8.3 Advanced Scheduling — CP-SAT và thuật toán tối ưu

Giữ Hybrid làm baseline. Chỉ nghiên cứu CP-SAT khi heuristic bỏ lỡ nghiệm hoặc không xử lý đủ số hoạt động/phạm vi thực tế. So sánh trên cùng constraints, input, time budget và metric: tỷ lệ tìm nghiệm, điểm mục tiêu, số thay đổi, runtime, explainability. Tách solver qua interface để consumer không phải đổi API. Không claim optimal nếu solver timeout hoặc chỉ tìm feasible solution. Nếu cải tiến không đáng kể, giữ phương án đơn giản hơn.

### 8.4 Virtual Trainer — Computer Vision

Hướng R&D của Fitness, không nằm trong deadline đồ án. Nguồn tham khảo trước đây: [Tri_Tue_Nhan_Tao](https://github.com/24021368-DucAnh/Tri_Tue_Nhan_Tao), commit `0d08d3d67bb5a3f88aafa9873782da517f103c7c`. Đã khảo sát mã trong các vòng trước; chưa chạy/đánh giá độ chính xác và chưa xác nhận đầy đủ license.

- PoC cục bộ 1–2 bài (ví dụ squat, bicep curl); MediaPipe Pose landmarks → feature/góc khớp → rep counter/state machine → summary. SVM nếu dùng chỉ nhận diện bài tập, không mặc định chấm đúng/sai tư thế.
- Đánh giá độc lập bằng clip và số rep gán nhãn, camera angle, pose confidence, missing landmarks, latency, điều kiện chạy trên thiết bị đích. Không nạp pickle không tin cậy; kiểm license mã, model, video và credit trước phân phối.
- Camera chạy local khi khả thi; không gửi video lên LLM. Người dùng xác nhận set summary rồi mới gọi Fitness API. Không tuyên bố phòng ngừa chấn thương hoặc chẩn đoán dựa trên mô hình chưa kiểm chứng.
- Nếu PoC đạt, nghiên cứu browser MediaPipe hoặc local runtime bridge; không mặc định Python/OpenCV desktop chạy trực tiếp trong web.

## 9. Tiến hóa kiến trúc

```text
Web / PWA / external consumers
          | REST / MCP Adapter
          v
UP Core (FastAPI modular monolith)
  Identity | Planner | Fitness | Nutrition | Orchestrator
             Shared service contracts + Unit of Work
                          |
                      PostgreSQL
```

FastAPI/PostgreSQL là hướng hiện tại, thay cho mô tả Flask/Blueprint ở roadmap cũ. Duy trì contract-first, module boundaries, schema validation, migration và test. MCP process độc lập là ranh giới mạng đầu tiên, không có quyền DB. Không thêm Kafka, Kubernetes, Vector DB hoặc nhiều agent nếu chưa có vấn đề cụ thể. Nếu một module có nhu cầu deploy/scale độc lập hoặc isolation rõ, mới xem xét tách service; khi tách DB cần nghiên cứu eventual consistency, Saga/compensation, idempotency và lỗi mạng thay vì giả định ACID liên service vẫn còn.

Vận hành theo mức sử dụng: local Compose → staging → deployment có HTTPS, backup, monitoring, secrets và giới hạn chi phí. Chọn hạ tầng sau khi đo workload; không coi cloud service càng nhiều là kiến trúc càng tốt. Giữ quyền sở hữu kỹ thuật trong nhóm: mỗi module có owner, review chéo, test và tài liệu giúp người khác debug được.

## 10. Tiêu chí quyết định đầu tư tiếp

| Nhóm | Metric / bằng chứng |
|---|---|
| Product | Time to First Value, thời gian xử lý xung đột, tỷ lệ chọn và thực hiện proposal, repeat usage, feedback |
| Algorithm | Số case có phương án, hard violations, goal penalty, block/shift, runtime, oracle gap |
| API | p50/p95, throughput, error rate, security/ownership, atomic apply, retries |
| Data | Không nhầm planned/actual, snapshot ổn định, missing/unknown rõ, correction/export/deletion |
| AI | Structured output hợp lệ, fallback, scope, latency, chi phí/token, không tự apply |
| Delivery | Effort thực tế, PR review, test report, người phụ trách hiểu và giải thích code |

Sau mỗi giai đoạn: kiểm kết quả, ghi ADR khi đổi thiết kế, cập nhật backlog, ưu tiên xử lý blocker trước khi bổ sung feature. Chưa đặt deadline cho các giai đoạn sau môn học vì còn phụ thuộc thời gian, người dùng và bằng chứng. Course Core đã có vòng đời WeekPlan đầy đủ và evidence Quality local; bước tiếp theo là review release candidate và kiểm chứng triển khai trên môi trường bàn giao. ADR-001 vẫn Proposed. Timeline/Rescue, MCP/provider thật, UX pilot và review bên ngoài còn là các mốc tiếp theo; số liệu Hybrid/reference ở mục 5 không phải kết quả runtime hiện tại.

## Cập nhật triển khai Connected/Rescue

Candidate `1.6.0-rescue` bổ sung thư viện và form chỉnh kế hoạch 7 ngày, G02–G05 ở phạm vi giới hạn; xem [phạm vi, evidence và việc còn lại](reports/connected-rescue.md). Đây là thuật toán triển khai mới từ mô tả bounded Hybrid; chưa tìm thấy reference prototype trong workspace, không tuyên bố tái lập bộ 61/240 ca ở mục 5.2. Recurrence, preferences lưu lâu dài, weekly review và pilot chưa được đánh dấu hoàn thành.
