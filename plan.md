# Kế hoạch dự án UP — Tuần 13–15 (SOA)

**Tiếp nối Connected/Rescue:** candidate `1.6.0-rescue` trên `dung/connected-planning`, tổng 62 API. Đã triển khai thư viện riêng, daily summary, weekly draft 7 ngày/editor và G02–G05 ở phạm vi tối đa 3 hoạt động, 54 lượt xếp, xác nhận atomic. [Báo cáo mới](reports/connected-rescue.md) ghi kiểm chứng và giới hạn. Những dòng trạng thái cũ bên dưới là snapshot tại từng mốc; các gate con người, pilot, MCP/provider, slide T15 và release vẫn chưa hoàn tất.


**Tiếp nối UX 13/12/2026:** sửa/xóa dữ liệu, danh sách WeekPlan, phiên trình duyệt và điều hướng Today được triển khai trên `dung/ux-foundation`; 42 operation candidate. [Phạm vi và kiểm chứng](reports/ux-foundation.md). Đây là bước nền tảng, không đánh dấu G02–G05/Rescue hoàn tất; số operation trong bảng scope v0.4 bên dưới là baseline thiết kế lịch sử.

**Nhóm:** Dũng, Hiếu, Cảnh.
**Ngày cập nhật:** 28/11/2026.
**Trạng thái:** Đề xuất v0.4, chờ nhóm duyệt trước khi cập nhật hợp đồng và triển khai.

Tài liệu này xác định phạm vi, thiết kế, phân công và các mốc nghiệm thu của đồ án. [Phác thảo sản phẩm](product-brief.md) giải thích bài toán, thị trường và định hướng; [plan-roadmap.md](plan-roadmap.md) là kế hoạch phát triển dài hạn. Cơ sở kỹ thuật: bộ UP Design Review v0.4, `domain-design.md`, `erd-candidate.mmd`, `openapi-delta.yaml`, `backlog.md`, `review-rounds-6-9.md` và hợp đồng Week 12 trên [repository UP](https://github.com/manhdung1126/UP). Yêu cầu môn học lấy từ tài liệu SOA-report-T12, T13, T14, T15.

**Theo dõi triển khai ngày 06/12/2026:** Course Core đã có 32 API runtime, import/accept/reject và hoàn tất kỹ thuật C00–C05, Q01–Q04. Đã kiểm local trên Mac Intel và fresh checkout/Docker trên GitHub Actions Linux; có tám slide PPTX/PDF đã render/kiểm layout. Xem [báo cáo Core](reports/report-core.md) và [bản bàn giao](reports/release-core.md). Trạng thái đề xuất/phê duyệt của kế hoạch và các gate có yếu tố con người bên dưới không tự thay đổi thành đã duyệt.

## 1. Bài toán và người dùng

**Tiếp nối 13/12/2026:** đã triển khai G01/C14-3 ở mức read-only: Timeline API/UI tổng hợp ba domain, range/timezone/DST, conflict groups, coverage chưa đủ và giới hạn 500 khối. Runtime/contract hiện 33 operation, 32 Core giữ nguyên. Suite local ban đầu 95 test đạt; sau sửa dependency timezone có 96 ca được collect và 19/19 Timeline chọn lọc đạt; CI Linux bản fix đạt 96/96 cùng Docker restart/browser; Quality được dành riêng cho kiểm security/lifecycle, benchmark ngắn và DX ([báo cáo T15](reports/report-T15.md)). G02–G05, MCP/provider vẫn chưa triển khai; G3 và các duyệt của con người vẫn mở. Chưa có final tag hay bộ slide T15 đã xuất.

UP giúp người dùng quản lý công việc, lịch, tập luyện và dinh dưỡng; phối hợp các mục tiêu khi lịch trình thay đổi. Người dùng thử nghiệm đầu tiên là sinh viên vừa học tập vừa tập luyện, có lịch và thời gian không ổn định. Giả thuyết cần kiểm chứng: việc xử lý xung đột giữa nhiều mục tiêu trong UP nhanh và dễ hiểu hơn tự điều chỉnh từng ứng dụng riêng.

Tính năng mũi nhọn là Rescue My Day. UP thu thập ngữ cảnh, tìm các phương án thay đổi hợp lệ, giải thích đánh đổi và chờ xác nhận. Fitness và Nutrition chịu trách nhiệm về lựa chọn chuyên ngành, Planner cung cấp ràng buộc thời gian, Orchestrator kết hợp và xếp lịch. AI hiểu yêu cầu và giải thích, không tự ghi database.

**API consumers:** frontend UP; MCP Adapter độc lập gọi REST; về sau có thể có mobile app và các consumer khác. Core hoạt động không cần AI Provider hay MCP.

## 2. Use case và phạm vi

| UC | Nội dung bắt buộc của đồ án | Điều kiện nghiệm thu |
|---|---|---|
| UC1 | Đăng ký, đăng nhập, refresh, hồ sơ cá nhân | Token đúng, rotation/revocation, A không đọc dữ liệu B |
| UC2 | Task và Event | Tạo/đọc/sửa/xóa mềm Task, tạo/đọc Event, phân trang/lọc, owner, thời gian hợp lệ |
| UC3 | Exercise, WorkoutSession, WorkoutSet | Ghi set thật, xem lịch sử, volume do code tính, If-Match khi sửa/thêm set |
| UC4 | Food, MealLog, NutritionProfile, NutritionTarget | Ghi bữa đã ăn, snapshot, tổng kcal/macro và mục tiêu do code tính |
| UC5 | WeekPlan mock và BYOAI, nhập và xác nhận/từ chối | Draft lưu thật; accept tạo Task/Event, planned workout, PlannedMeal trong transaction; không tạo set/meal log giả |

Phạm vi mới không tự thay thế các cam kết đã báo cáo Week 12. Mọi thay đổi hợp đồng và phạm vi cần nhóm duyệt và xác nhận với giảng viên.

| Mức | Operations lũy kế | Nội dung |
|---|---:|---|
| Week 12 | 27 | 19 paths, thiết kế/mock; giữ làm bằng chứng lịch sử |
| Course Core (R0) | 32 | 27 cũ + 5 bổ sung sửa thiếu sót UC1–5; 7 operation cũ được sửa |
| Golden Rescue (G) | 37 | R0 + Timeline và 4 operation Rescue; mục tiêu có điều kiện |
| Extension (E) | 52 | 15 operation còn lại: preferences, chỉnh Event, routine/template, planned resources, recurrence |
| Integration (I) | Không thêm operation Core bắt buộc | MCP local 3 tool, một provider thật nếu qua gate; Mock/BYOAI giữ |

Golden Slice dùng routine/template/preferences seed để kiểm chứng E2E, không xem seed là trải nghiệm nhập liệu hoàn chỉnh. Pilot thật cần form sửa Event, routine/template, availability và sửa log sai. Nếu thiếu giờ, giảm Extension, MCP/provider thật, UI phụ và sau đó thu hẹp Golden; giữ Core + Quality. Không tự cắt UC4 hoặc UC5. Không đưa Virtual Trainer, CP-SAT, RAG, multi-agent, Finance/Study riêng, Calendar Sync hay native mobile vào deadline.

## 3. Luồng nghiệp vụ và demo

### 3.1 UC5 — WeekPlan

1. Login nhận token; truy vấn Task/Event, Fitness, Nutrition theo đúng user.
2. `POST /week-plans`: đề xuất `201 Created` nếu bản nháp đã tạo/lưu đồng bộ; export trả trạng thái `awaiting-input`. Mock có nhãn rõ. Thay đổi từ `202` cũ phải được duyệt trước khi sửa spec. Nếu giữ 202, phải có xử lý bất đồng bộ thật và trạng thái lỗi, không giả pending.
3. `GET /week-plans/{id}` đọc draft/prompt và ETag, không thực hiện sinh kế hoạch khi GET. `:import` chỉ khi `awaiting-input`, xác thực schema, version, context, reference ID và ràng buộc; không ghi cam kết nếu lỗi.
4. `:accept` với `If-Match`, `Idempotency-Key`: nhận toàn bộ hoặc danh sách item unique, không đồng thời `acceptAll=true` và `itemIds`. Task mới tạo Task + Event; Task cũ tạo Event liên kết; workout tạo session dự kiến có snapshot; meal tạo PlannedMeal. Ghi resource refs, version, revision trong cùng transaction. Partial accept chỉ nhận phần hợp lệ theo request và revalidate tổ hợp; cập nhật revision cho chính plan để có thể nhận tiếp. Không undo phần đã nhận khi reject.
5. Kiểm retry, stale, owner khác, JSON sai, xung đột và rollback. Tải lại app vẫn có dữ liệu. Nếu không có AI API, demo bằng Mock + BYOAI fallback.

### 3.2 Golden Rescue — một lát cắt liên module

Seed minh bạch một routine 75 phút, hai meal template có thông tin thành phần/ước tính, một Task 90 phút trước 22:00, giờ nghỉ 22:30 và availability hôm nay/ngày mai. WeekPlan accept tạo cam kết thật. Tạo Event học bù 16:00–18:30 trùng buổi tập 17:00–18:15. GET timeline phát hiện xung đột; POST rescue-proposals nhận intent và giới hạn người dùng. Tìm phương án Short Session + bữa nhanh, hoặc Move Session sang ngày mai nếu khả thi. Xem trade-offs, chọn option, :apply; GET timeline và đối chiếu DB. Không tự động tạo actuals. Kiểm thiếu Nutrition, không có phương án, hết hạn, stale, xác nhận đồng thời, retry và rollback.

```mermaid
sequenceDiagram
    participant W as Web / AI consumer
    participant O as Core Orchestrator
    participant D as Domain services
    participant P as PostgreSQL
    W->>O: Generate (structured intent)
    O->>D: Read context + variants
    D->>P: Read user data
    O->>O: Hybrid Repair, validation, ranking
    O->>P: Store draft + revision
    O-->>W: Options + trade-offs
    W->>O: Confirm option (ETag + key)
    O->>P: Begin, lock user context
    O->>D: Revalidate + apply selected option
    D->>P: Write using shared transaction
    O->>P: Save result, bump revision, commit
    O-->>W: Applied result
```

MCP không có tool confirm; nếu MCP tạo draft thì người dùng mở UP để duyệt. Nếu Golden chưa đạt, demo WeekPlan thật, không báo Rescue hoàn thành.

## 4. Resource model

Resource là giao diện nghiệp vụ consumer sử dụng; bảng database có thể khác. Bên dưới là mô hình đích, không phải mọi resource phải có CRUD riêng trong deadline.

| Module | Resource | Endpoint chính / biểu diễn |
|---|---|---|
| Identity | User, UserPreferences | `/users/me`, `/users/me/preferences` (extension) |
| Planner | Task, Event | `/tasks`, `/events`; Event có taskId tùy chọn |
| Fitness | Exercise, WorkoutRoutine, RoutineExercise | `/exercises`, `/workout-routines`; RoutineExercise nested |
| Fitness | WorkoutSession, WorkoutSet | `/workout-sessions`, `/{id}/sets`; dự kiến khác thực tế |
| Nutrition | Food, MealTemplate, MealTemplateItem | `/foods`, `/meal-templates`; item nested |
| Nutrition | PlannedMeal, MealLog, MealLogItem | `/planned-meals`, `/meal-logs`; item nested |
| Nutrition | NutritionProfile, NutritionTarget | `/nutrition-profile`, `/nutrition-profile/targets` tính bằng code |
| Orchestration | WeekPlan, WeekPlanItem | `/week-plans`; item nested, typed payload |
| Orchestration | RescueProposal, RescueOption | `/rescue-proposals`; option bất biến, không CRUD riêng |
| Composition | Timeline | `/timeline` computed read model |

Quy ước: UUID, JSON camelCase, URL kebab-case, thời gian ISO 8601 UTC khi truyền thời điểm; giờ lặp/availability theo timezone IANA. Danh sách phân trang `page,size,sort`, `size<=100`; Timeline giới hạn 7 ngày địa phương, tối đa 500 block, báo lỗi nếu vượt thay vì cắt ngầm. Hành động nghiệp vụ dùng `:accept`, `:apply`, `:reject` theo convention hiện tại.

## 5. ERD và nghiệp vụ

ERD đích có 22 entity: 12 cũ, 10 mới. Migrations chỉ tạo những bảng cần thiết theo lát cắt, không nhất thiết triển khai hết 22 ngay.

```mermaid
erDiagram
  USER ||--o{ REFRESH_TOKEN : authenticates
  USER ||--|| USER_PREFERENCES : configures
  USER ||--|| PLANNING_CONTEXT : versions
  USER ||--o{ TASK : owns
  USER ||--o{ EVENT : owns
  TASK o|--o{ EVENT : schedules
  USER ||--o{ WORKOUT_ROUTINE : owns
  WORKOUT_ROUTINE ||--|{ ROUTINE_EXERCISE : contains
  EXERCISE ||--o{ ROUTINE_EXERCISE : references
  USER ||--o{ WORKOUT_SESSION : owns
  WORKOUT_ROUTINE o|--o{ WORKOUT_SESSION : originates
  WORKOUT_SESSION ||--o{ WORKOUT_SET : records
  EXERCISE ||--o{ WORKOUT_SET : references
  USER ||--o{ MEAL_TEMPLATE : owns
  MEAL_TEMPLATE ||--|{ MEAL_TEMPLATE_ITEM : contains
  FOOD ||--o{ MEAL_TEMPLATE_ITEM : references
  USER ||--o{ PLANNED_MEAL : owns
  MEAL_TEMPLATE o|--o{ PLANNED_MEAL : originates
  USER ||--o{ MEAL_LOG : owns
  PLANNED_MEAL o|--o| MEAL_LOG : realizes
  MEAL_LOG ||--|{ MEAL_LOG_ITEM : contains
  FOOD ||--o{ MEAL_LOG_ITEM : references
  USER ||--o| NUTRITION_PROFILE : has
  USER ||--o{ WEEK_PLAN : requests
  WEEK_PLAN ||--o{ WEEK_PLAN_ITEM : contains
  USER ||--o{ RESCUE_PROPOSAL : requests
  USER ||--o{ IDEMPOTENCY_RECORD : owns
```

- Timeline, NutritionTarget, totalVolumeKg và tổng bữa là giá trị tính ra; không lưu trùng. MealLogItem lưu snapshot giá trị dinh dưỡng, tên/khẩu phần cần thiết để tổng lịch sử không đổi khi Food cập nhật. Rounding tổng kcal theo baseline integer, cộng giá trị chưa làm tròn rồi half-up một lần (cần nhóm duyệt).
- `RefreshToken`, `PlanningContext`, `IdempotencyRecord` nội bộ, không public CRUD. RescueOption/actions là typed JSONB bất biến; validate schema và reference ownership; không dùng JSON tùy ý làm lệnh update DB.
- Cùng user cho mọi FK private; thư viện chung Exercise/Food seed chỉ đọc runtime. Unique `(session_id,set_number)`, `(routine_id,position)`, `MealLog.planned_meal_id` khi có, `(user_id,operation_scope,key)`. `version>=1`, revision không âm, planned end > start, actual end >= start; servings >0, weight >=0.
- Xóa mềm Task thì detach Event liên kết, giữ Event độc lập, cảnh báo người dùng; không tự xóa lịch. Manual overlap được lưu và hiển thị cảnh báo; phương án mới không tạo overlap vi phạm. Task done không đồng nghĩa Event bị xóa.
- WorkoutSession: planned → in_progress → completed, planned → skipped. Manual create buổi đã bắt đầu/hoàn thành theo baseline; add set chỉ in_progress (cần duyệt). `scheduledAt + estimatedDurationMinutes` ra scheduled end, `startedAt/endedAt` là thực tế. Routine snapshot không thay đổi ngầm khi template sửa; essential exercises do user đánh dấu. Không tự tăng tải hoặc tập bù.
- PlannedMeal: planned → logged hoặc skipped. Khi log, người dùng xác nhận món thực ăn; optional plannedMealId có owner/unique, cập nhật plan và log cùng transaction. Food có `allergenDataKnown`; nếu dị ứng bắt buộc và thông tin thiếu thì không chọn tự động. Chi phí không biết khác 0. Giữ Food serving range 0.1–50 ở request khẩu phần.
- WeekPlan và RescueProposal có lifecycle riêng. Rescue draft → applied/rejected/stale/expired; no_solution/needs_context/no_changes trả 200 và không lưu draft rỗng. Option ID do server sinh. `GET` không đổi representation âm thầm. Nếu stale/expired, chỉ có thể cập nhật metadata trạng thái/version và trả 409; không ghi thay đổi domain.

## 6. Kiến trúc và công nghệ

```mermaid
flowchart TD
    Web[Web App] -->|REST| Core
    AI[External AI Client] -->|MCP stdio| MCP[MCP Adapter process]
    MCP -->|HTTP REST scoped token| Core
    subgraph Core[FastAPI Core - Modular Monolith]
        Identity[Identity / API routers]
        O[WeekPlan and Rescue Orchestrator]
        P[Planner]
        F[Fitness]
        N[Nutrition]
        A[Provider adapter: mock / official / BYOAI]
        U[Shared Unit of Work]
        Identity --> O
        O --> P & F & N & A
        P & F & N --> U
    end
    U --> DB[(PostgreSQL)]
```

| Hạng mục | Lựa chọn và lý do |
|---|---|
| Backend | FastAPI, APIRouter, Pydantic, SQLAlchemy 2.x, Alembic, Uvicorn; chốt phiên bản tương thích và pin dependency |
| Database | PostgreSQL + migration/seed; SQLite chỉ spike/unit test phù hợp, không thay integration test concurrency |
| Frontend | JS module, tái sử dụng prototype/assets đã review; `docs/` giữ tham khảo, `frontend/` đề xuất; không đổi framework nếu không có lý do |
| Contract | OpenAPI 3.0.3 design-first, Spectral, Redocly bundle, Swagger, Prism; đối chiếu runtime |
| Testing | pytest, Postman/Newman, kiểm hợp đồng, k6 hoặc Locust; test CI không cần AI key |
| Deploy | Docker Compose, `/healthz`, `/ready` kiểm DB; chạy lại trên máy khác; kiểm tương thích ARM64 Mac nếu dùng |
| Integration | MCP stdio local, separate process gọi REST qua HTTP, không chạm DB |
| AI | Mock + một official provider adapter nếu có quyền + export/import; manual intent không phụ thuộc AI |

Domain sở hữu bảng và logic riêng, gọi nhau qua service interface, không đọc/ghi model chéo tùy tiện. Orchestrator không tự tính dinh dưỡng hoặc sửa bảng Fitness. Session DB per request; chung unit of work, không `commit()` trong từng service. Dùng route sync khi I/O sync, không chặn event loop. Lỗi API dùng Problem Details (`application/problem+json`, format hiện có theo RFC 7807, RFC 9457 kế nhiệm), giữ schema thống nhất. Không network call trong DB transaction. Không cần Kafka/Kubernetes/microservices riêng, Saga chỉ nghiên cứu khi thực sự tách DB.

### 6.1 Hybrid Repair

Horizon `[now, 00:00 ngày sau ngày mai)` theo timezone địa phương, convert UTC; đọc mục tiêu tuần khi cần, không sửa ngoài horizon. Interval `[start,end)`; hai slot kề nhau hợp lệ. Lock lịch cố định, lịch đã hoàn thành/đang thực hiện; nếu chưa biết thời điểm kết thúc hoạt động đang diễn ra, báo cần context. Thiếu module dùng neutral variant, không coi lịch chưa nhập là chắc chắn rảnh.

1. Lấy snapshot nhất quán gồm context revision, availability, deadline, lịch, routine/template, goal và dữ liệu actual cần thiết. Giải phóng transaction trước khi sinh ứng viên.
2. Chọn tối đa 3 hoạt động bị ảnh hưởng được phép sửa (reference prototype giới hạn một/domain), mỗi hoạt động tối đa 3 biến thể. Domain tạo biến thể nội dung/thời lượng; engine chung gán thời gian. Các lựa chọn rút ngắn/bỏ buổi/thay bữa mặc định false, chỉ xét khi opt-in.
3. Sinh hai lượt: Selective Repair giữ các block hợp lệ, tìm slot gần giờ cũ bằng clamp vào khoảng trống hợp lệ; Full Greedy xếp lại allowed subset theo deadline, priority, ID ổn định. Không sửa hoạt động ngoài phạm vi được phép. Tối đa 54 lượt xếp lịch trong giới hạn đó.
4. Validate toàn cục hard constraints, loại trùng, rank. `preserve_goals`: (goal penalty, changed blocks, shift minutes); `minimize_changes`: (changed blocks, shift minutes, goal penalty). Đếm đổi nội dung dù thời lượng không đổi. Trả phương án chính, phương án ưu tiên khác nếu khác biệt, tùy chọn phương án thứ ba không bị trội với score vector khác. Không ép đủ 3.
5. Trả trade-offs; `no_solution` là chưa tìm được phương án trong tập đã xét, không phải chứng minh vô nghiệm. Hard constraint không tự nới, negotiable cần ý định rõ ràng. Không dùng goal penalty để khẳng định sức khỏe hoặc % tối ưu.

### 6.2 Transaction, concurrency, idempotency

- Mỗi user có `PlanningContext.revision`, tạo cùng đăng ký. Mọi writer ảnh hưởng lập lịch (Task, Event, session/set, meal/log, preferences, profile, routine/template, WeekPlan accept) lấy khóa context row trước các khóa resource khác, bump revision trong cùng transaction. Seed catalog bất biến trong demo; nếu cho sửa về sau cần invalidation catalog.
- Khi generate, đọc nhất quán rồi nhả lock; lưu draft với revision đã đọc. Khi apply, xác thực + scope + ownership, kiểm header bắt buộc, lock context, tìm idempotency record đúng scope, lock proposal, kiểm fingerprint/ETag/state/revision/expiry/giờ hiện tại, validate domain lại, apply một option hoàn chỉnh, ghi kết quả, tăng revision, lưu response/key rồi commit. Lỗi giữa chừng rollback mọi nghiệp vụ. Mọi writer phải cùng protocol.
- `If-Match` bảo vệ version; revision chống stale do nguồn dữ liệu thay đổi; `Idempotency-Key` chống retry/double-click; ACID tránh ghi dang dở. Key scope theo user+method/path/resource; fingerprint body và If-Match. Exact replay sau auth trả kết quả cũ trước stale check; khác body/key tái dùng trả 422. Lưu replay tối thiểu 24h theo đề xuất; unique và trạng thái vẫn chống trùng sau hết hạn.
- 401 chưa auth; 403 thiếu scope; 404 resource không tồn tại/khác owner; 400 thiếu key bắt buộc; 428 thiếu If-Match; 412 version sai; 409 stale context/state/expiry; 422 input/option/constraint sai; 429 rate limit + Retry-After; 503 provider không khả dụng nếu luồng yêu cầu provider. `:apply` không nhận danh sách action tự do.

### 6.3 AI và MCP

Mock Provider phục vụ test/demo, validate fixture theo seed. BYOAI export xem trước và giảm dữ liệu, nhập typed JSON rồi validate, chỉ ghi draft. Một provider chính thức chọn sau khi kiểm API access, structured output, quota, giá và chính sách; key qua env, timeout hữu hạn; không tự chuyển sang API tính phí. ChatGPT/Gemini subscription không đồng nghĩa API credits; không lấy cookie/token web chat. Manual/engine vẫn hoạt động khi AI lỗi.

MCP PoC độc lập local stdio: `get_today_context`, `get_schedule_conflicts` (GET timeline), `create_rescue_proposal` (POST rescue-proposals). Dedicated test token với `context:read`, `proposal:create`, đúng user/audience; Core thực thi scope, không tin `userId` client. Không có apply tool; GET proposal/apply/reject và các ghi khác chỉ qua UI với user authorization. Không public remote trước khi có authorization đúng chuẩn. Tiêu chí PoC: client list/call đủ tool, dữ liệu thật, proposal lưu DB, Core down/timeout/401/403/404 xử lý đúng, không ghi trực tiếp. Nếu không đạt, REST client độc lập làm demo API as a Product; ghi rõ không phải MCP evidence.

## 7. API contract

Nguồn sự thật khi được duyệt: `api/openapi.yaml` và các file `$ref` modular. Baseline bundle blob `850802e88ba66e00ffdb54adac7b78a95c90ab82`; delta v0.4 là 32 operations (25 add, 7 replace), không được ghi đè toàn bộ hợp đồng. Bảng dưới phân theo delivery priority; method đều tính dưới `/api/v1`. Auth register/login/refresh theo contract tương ứng, các resource nghiệp vụ cần bearer.

| Method | Path | Phạm vi | So với Week 12 | Thành công dự kiến |
|---|---|---|---|---|
| POST | `/auth/register` | Core | Giữ | Theo baseline |
| POST | `/auth/login` | Core | Giữ | Theo baseline |
| POST | `/auth/refresh` | Core | Giữ | Theo baseline |
| GET | `/users/me` | Core | Giữ | Theo baseline |
| GET | `/tasks` | Core | Giữ | Theo baseline |
| POST | `/tasks` | Core | Giữ | Theo baseline |
| GET | `/tasks/{id}` | Core | Giữ | Theo baseline |
| PATCH | `/tasks/{id}` | Core | Giữ | Theo baseline |
| DELETE | `/tasks/{id}` | Core | Giữ | Theo baseline |
| GET | `/events` | Core | Sửa | 200 |
| POST | `/events` | Core | Sửa | 201 |
| GET | `/exercises` | Core | Giữ | Theo baseline |
| GET | `/exercises/{id}` | Core | Giữ | Theo baseline |
| GET | `/workout-sessions` | Core | Giữ | Theo baseline |
| POST | `/workout-sessions` | Core | Giữ | Theo baseline |
| GET | `/workout-sessions/{id}` | Core | Giữ | Theo baseline |
| PATCH | `/workout-sessions/{id}` | Core | Sửa | 200 |
| POST | `/workout-sessions/{id}/sets` | Core | Giữ | Theo baseline |
| GET | `/foods` | Core | Giữ | Theo baseline |
| GET | `/meal-logs` | Core | Giữ | Theo baseline |
| POST | `/meal-logs` | Core | Sửa | 201 |
| GET | `/nutrition-profile` | Core | Giữ | Theo baseline |
| PUT | `/nutrition-profile` | Core | Giữ | Theo baseline |
| GET | `/nutrition-profile/targets` | Core | Giữ | Theo baseline |
| POST | `/week-plans` | Core | Sửa | 201 |
| GET | `/week-plans/{id}` | Core | Sửa | 200 |
| POST | `/week-plans/{id}:accept` | Core | Sửa | 200 |
| GET | `/meal-logs/{id}` | Core | Thêm | 200 |
| GET | `/planned-meals/{id}` | Core | Thêm | 200 |
| POST | `/week-plans/{id}:import` | Core | Thêm | 200 |
| POST | `/week-plans/{id}:reject` | Core | Thêm | 200 |
| GET | `/events/{id}` | Core | Thêm | 200 |
| GET | `/timeline` | Golden | Thêm | 200 |
| POST | `/rescue-proposals` | Golden | Thêm | 201, 200 |
| GET | `/rescue-proposals/{id}` | Golden | Thêm | 200 |
| POST | `/rescue-proposals/{id}:apply` | Golden | Thêm | 200 |
| POST | `/rescue-proposals/{id}:reject` | Golden | Thêm | 200 |
| PATCH | `/planned-meals/{id}` | Extension | Thêm | 200 |
| GET | `/users/me/preferences` | Extension | Thêm | 200 |
| PATCH | `/users/me/preferences` | Extension | Thêm | 200 |
| PATCH | `/events/{id}` | Extension | Thêm | 200 |
| DELETE | `/events/{id}` | Extension | Thêm | 204 |
| GET | `/workout-routines` | Extension | Thêm | 200 |
| POST | `/workout-routines` | Extension | Thêm | 201 |
| GET | `/workout-routines/{id}` | Extension | Thêm | 200 |
| GET | `/meal-templates` | Extension | Thêm | 200 |
| POST | `/meal-templates` | Extension | Thêm | 201 |
| GET | `/meal-templates/{id}` | Extension | Thêm | 200 |
| POST | `/workout-sessions:plan` | Extension | Thêm | 201 |
| GET | `/planned-meals` | Extension | Thêm | 200 |
| POST | `/planned-meals` | Extension | Thêm | 201 |
| POST | `/events:repeat` | Extension | Thêm | 201 |

Merge theo method/path và schema, giữ operation ID và metadata cũ; cập nhật examples của EventList, WorkoutSession, MealLog/Food, WeekPlan kể cả endpoint không đổi; tái sử dụng Problem/PageMeta/IfMatch. Kiểm `$ref`, enum, required, nullable, readOnly, `oneOf`/discriminator, ETag, Location và mọi response example. `acceptAll` true không có itemIds, false có unique nonempty list. Opt-in và skip default false (regression bắt buộc). Chạy Spectral, Redocly bundle, Prism, so sánh runtime FastAPI, update Swagger/CI/docs. Các thay đổi breaking (202→201, required If-Match, typed payload, thời gian item bắt buộc) cần duyệt trước release; không tuyên bố full spec đã pass.

## 8. Phân công 3 thành viên

Giữ ownership module như plan cũ. Điều chỉnh frontend theo vertical slice: mỗi người làm giao diện nghiệp vụ module mình; Dũng sở hữu shell/Today/Rescue, không ôm toàn bộ frontend. Phân công dưới đây là đề xuất; chốt số giờ thật và có thể chuyển task hỗ trợ giữa các thành viên sau checkpoint. Mỗi PR có ít nhất một người khác review.

| Thành viên | Sở hữu chính | Phối hợp / reviewer |
|---|---|---|
| Cảnh | Identity, Planner, DB/Compose, migration, contract chung, context revision/transaction, CI | Dũng review Planner/DB, Hiếu review auth/contract |
| Dũng | Fitness, ERD/resource model, engine Hybrid, benchmark, frontend shell/Fitness/Today/Rescue | Cảnh review engine/time, Hiếu review snapshot/UX |
| Hiếu | Nutrition, WeekPlan, proposal orchestration, Mock/BYOAI, MCP/provider có điều kiện, Nutrition/WeekPlan UI | Dũng review domain variants, Cảnh review transaction/security |
| Cả nhóm | Golden Slice, E2E, chất lượng, báo cáo, demo, release | Review chéo và có bằng chứng từng người |

### 8.1 Tuần 13 — Backend Foundation và E2E đầu tiên

Mục tiêu: backend thật chạy với PostgreSQL; khoảng 60–70% MVP theo rubric là khuyến nghị, không tính hoàn thành chỉ bằng số endpoint. Demo tối thiểu 3 thao tác API liên quan + một lỗi thật. Bắt đầu triển khai Fitness/Nutrition ngay khi contract chung và auth sẵn, không đợi sang tuần 14.

| ID | Người | Việc | Phụ thuộc | Sản phẩm và nghiệm thu |
|---|---|---|---|---|
| C13-1 | Cảnh + nhóm | Duyệt scope, contract, 202→201, nhánh hiện tại; merge delta Core theo PR | Gate 0 | Spec modular + lint/bundle/mock, ghi ADR/CHANGELOG; không ghi đè baseline |
| C13-2 | Cảnh | FastAPI scaffold, Compose, DB session, Alembic, health/readiness, common error | C13-1 (có thể dựng song song) | Clone/run được, seed/migration, restart còn dữ liệu, Problem response |
| C13-3 | Cảnh | Register/login/refresh/me, hash password, rotation/revocation, context row | C13-2 | 201/200, 401, refresh reuse bị chặn, owner test, token không vào log |
| C13-4 | Cảnh | Tasks, Events core, owner/If-Match, Task–Event FK, revision writers | C13-3 | Task CRUD, Event list/create/detail, invalid time 422, stale 412; auth/planner UI tối thiểu |
| D13-1 | Dũng | Review ERD, resource model và Fitness spec/examples; thống nhất service contracts | C13-1 | Sơ đồ phù hợp Core/target, PR Fitness không phá fields baseline |
| D13-2 | Dũng | Exercise seed và API list/detail, kiểm license/source | C13-2 | Danh mục đọc được, filter/pagination, UUID khác sourceId, seed repeat không trùng |
| D13-3 | Dũng | WorkoutSession/Set vertical slice, volume, owner, version | C13-3, D13-2 | Tạo session, thêm set, GET detail, 412/428, dữ liệu bền; snapshot dự kiến có internal service |
| D13-4 | Dũng | Frontend shell, shared API client theo contract, Fitness form/list | C13-1, D13-3 | Loading/error/empty, login state, không log token; hỗ trợ Swagger demo |
| H13-1 | Hiếu | Nutrition/WeekPlan spec typed payload; Food seed có nguồn | C13-1/2 | PR schema, dữ liệu nhỏ có nguồn, allergen known/unknown, khẩu phần đúng |
| H13-2 | Hiếu | Food, NutritionProfile/Target, MealLog core + snapshot | C13-3, H13-1 | Kcal/macro code tính, owner, seed và profile test; planned meal internal/GET detail |
| H13-3 | Hiếu | WeekPlan mock draft persistence và context interface, UI tối thiểu | C13-3, H13-1 | Tạo/read draft thực có nhãn mock; validate refs; nếu chưa đủ domain, ghi rõ accept chưa xong |
| G13-1 | Cả nhóm | Walking Skeleton, kết nối domain, integration tests | C13-3/4, D13-3, H13-2 | Luồng >=3 API thật + lỗi, Postman/pytest, DB evidence, runtime OpenAPI diff |
| G13-2 | Cả nhóm | Báo cáo tiến độ, slide 5–7, demo | G13-1 | Báo cáo 1–2 trang, link repo/PR, Swagger, test results, phần việc từng người |

**Trình tự trong tuần:** đầu tuần thống nhất contract và dựng foundation; giữa tuần mỗi người hoàn thiện vertical slice của mình; cuối tuần tích hợp E2E và chạy test. Nếu có thể, thử WeekPlan accept trên seed sớm; không chặn demo bằng việc chờ frontend đủ mọi màn hình.

### 8.2 Tuần 14 — Hoàn thành 5 UC và Golden Slice có điều kiện

Mục tiêu bắt buộc: đủ UC1–5 đã cam kết, API và tài liệu nhất quán, test automated, môi trường tái hiện được. Gate Golden chỉ mở nếu Core không bị chặn và đã giữ ngân sách Quality tuần 15.

| ID | Người | Việc | Phụ thuộc | Sản phẩm và nghiệm thu |
|---|---|---|---|---|
| C14-1 | Cảnh | Hoàn thiện Planner/Auth, context lock protocol cho mọi writer | C13-4 | Integration test PostgreSQL, FK owner, revision bump; không bỏ qua đường ghi |
| C14-2 | Cảnh | Transaction/idempotency helper, hỗ trợ WeekPlan accept | C14-1, H13-3 | Cùng session, replay exact, key mismatch, rollback, stale; không gọi LLM trong lock |
| C14-3 | Cảnh + Dũng | Timeline aggregation, availability/timezone, conflict detection | C14-1, D13-3, H13-2; Gate Golden | GET timeline, range bound, unknown coverage, interval adjacency |
| C14-4 | Cảnh | Extension Event PATCH/DELETE, preferences, recurrence nếu đủ giờ | C14-3; Gate E | ETag, local timezone, tối đa 12 occurrence, DST, retry; nếu hoãn ghi rõ |
| D14-1 | Dũng | Hoàn thiện Fitness planned session/snapshot, set tests, giao diện | D13-3 | WeekPlan tạo planned session không set, start/add/complete hợp lệ, ownership |
| D14-2 | Dũng | Routine seed, Short/Move/Skip variants, kiểm essential và opt-in | D14-1; Gate Golden | Giảm bài/hiệp đúng policy, no actual write; defaults false |
| D14-3 | Dũng | Port Hybrid reference vào service thuần, cùng Cảnh review | C14-3, D14-2, H14-2 | 17 test tham chiếu + integration fixture, no_solution/missing context, oracle/benchmark có giới hạn |
| D14-4 | Dũng | Today/Decision Preview/Confirm UI và stale/error UX | C14-3, H14-4; Gate Golden | Chọn option ID, hiển thị trade-offs, refresh; không cho apply trực tiếp từ AI |
| D14-5 | Dũng | Routine create/list/detail và plan workout UI/API nếu qua Gate E | D14-2 | Form và API thật, snapshot, không tuyên bố CRUD đầy đủ nếu còn thiếu sửa/xóa |
| H14-1 | Hiếu | Hoàn thiện UC4 actual snapshot, PlannedMeal, Nutrition UI | H13-2 | Planned khác actual; một plan chỉ log một lần; unknown allergy/budget rõ ràng |
| H14-2 | Hiếu | MealTemplate seed, meal variants và thời lượng/chi phí | H14-1; Gate Golden | Chọn món hợp lệ, không giả định data unknown, chỉ thay khi opt-in |
| H14-3 | Hiếu + Cảnh + Dũng | WeekPlan create/import/accept/reject, typed items, domain refs | H13-3, C14-2, D14-1, H14-1 | UC5 mock + export/import E2E; partial accept, reject, retry không trùng, rollback |
| H14-4 | Hiếu + Cảnh | RescueProposal create/get/apply/reject và immutable options | H14-3, D14-3; Gate Golden | Atomic apply hai hoặc ba domain, 409 stale, 412, 428, idempotent, PG tests |
| H14-5 | Hiếu | Extension MealTemplate và PlannedMeal quản lý nếu Gate E | H14-2 | API/UI nhập template/plan thật, kiểm owner/ETag; không tăng scope nếu core trễ |
| G14-1 | Cả nhóm | Contract/runtime diff, test E2E + security, review code | H14-3 và Golden nếu có | UC1–5 pass, positive/negative tests, môi trường demo phục hồi |
| G14-2 | Cả nhóm | Demo pattern + lỗi, slide 7–10, báo cáo, freeze | G14-1 | Giải thích service composition, draft-confirm, ACID; nêu phần chưa hoàn thành |

Nếu Golden không kịp, giữ demo UC5 thật và thu hẹp Golden thành technical spike riêng. Không đánh đổi UC1–5 hoặc quality để hoàn thành toàn bộ 52 operation. Không tự tăng lượng feature sau checkpoint cuối Tuần 14.

### 8.3 Tuần 15 — Quality, Lifecycle và Final Defense

Mục tiêu: chứng minh chất lượng của phần đã triển khai, không bắt đầu module mới. MCP là PoC nâng cao duy nhất, chỉ làm khi Core/Golden đã đủ và thời gian không ảnh hưởng các yêu cầu bắt buộc. Có thể spike môi trường MCP sớm ngắn nếu không chặn Core, hoàn thiện ở tuần 15 nếu qua gate.

| ID | Người | Việc | Sản phẩm và nghiệm thu |
|---|---|---|---|
| C15-1 | Cảnh | Load test và database/index, health/readiness, compose reproducibility | Workload, p50/p95, throughput, error rate, trước/sau cải tiến |
| C15-2 | Cảnh | Auth, BOLA, token rotation, rate-limit, CORS, PG race tests | 401/403/404, concurrent writer, rollback, replay; log không chứa secrets |
| C15-3 | Cảnh | API versioning v1→v2, migration/deprecation, release config | Kịch bản breaking change, consumer notice, compatibility test/rollback |
| D15-1 | Dũng | Benchmark Hybrid và baseline, mở rộng edge cases, phân tích kết quả | Script/seed, oracle audit, số nghiệm/score/shift/time; không claim tối ưu |
| D15-2 | Dũng | UI test desktop/mobile, Golden demo, Swagger, asset/license review | Browser checks và nếu có pilot feedback; bản demo dự phòng, no AI dependency |
| D15-3 | Dũng | Cùng Cảnh đo API, report phần Fitness/algorithm/architecture | Kết quả thực nghiệm, ghi workload, giới hạn và cách tái hiện |
| H15-1 | Hiếu | Nutrition/WeekPlan/Rescue security+failure tests, provider fallback | Test input, allergy unknown, stale, retry, malformed JSON, no key/timeout |
| H15-2 | Hiếu | MCP local PoC 3 tool qua REST (chỉ nếu Gate I đạt) | Client list/call thật, scope deny apply, Core offline, test token bảo mật |
| H15-3 | Hiếu | Một official Provider Adapter (chỉ nếu quyền/API budget được xác nhận) | Structured intent, validation và fallback; log chi phí tối giản, không tự charge |
| H15-4 | Hiếu | DX quickstart: auth, UC5, timeline/rescue nếu có, API consumer examples | Curl/Postman, README, hướng dẫn lỗi, integration workflow |
| G15-1 | Cả nhóm | Final test suite, test report, external review findings và xử lý blocker | Pass/fail thật, coverage nếu đo, rủi ro còn lại, code review |
| G15-2 | Cả nhóm | Final release/tag, slide 8–12, báo cáo và đóng góp | Clone/run/seed/test; security/performance/lifecycle/DX evidence, demo 1 luồng ổn định |

Phân vai báo cáo: Cảnh — Auth/Planner, kiến trúc triển khai, security/versioning; Dũng — Fitness, ERD, thuật toán, benchmark và giao diện; Hiếu — Nutrition, WeekPlan/Rescue orchestration, consumer/MCP nếu đạt. Cả ba phải giải thích được transaction và ranh giới giữa modules.

## 9. Tiến độ, effort và capacity

| Tuần | Mốc bắt buộc | Mốc nâng cao | Bằng chứng |
|---|---|---|---|
| 12 (lịch sử) | Brief, RM, ERD, OpenAPI, mock, backlog | Không phải backend thật | Giữ báo cáo, PR và slide cũ |
| 13 | Backend, DB, auth, CRUD chính, >=3 thao tác E2E + lỗi | WeekPlan slice sớm | Repo clone/run, DB, Swagger, Postman/test, slide 5–7, báo cáo 1–2 trang |
| 14 | UC1–5 hoàn chỉnh, pattern, test, runtime spec, môi trường tái hiện | Golden 37 ops nếu qua gate | Test report, demo success/error, slide 7–10 |
| 15 | Performance/security/lifecycle/DX/release | MCP/provider nếu qua gate | Workload, test, quickstart, tag, slide 8–12, đóng góp |

Effort là giờ công cả nhóm, ước lượng v0.4, không phải số giờ đã làm. Ba người × 20h/tuần × 3 tuần = 180h là ví dụ, không phải capacity thật. Quality 35–45h đã tính trong tổng, không cộng hai lần. Mốc Tuần 13–15 theo lịch học thực tế; chưa đặt ngày nộp mới khi chưa có lịch xác nhận.

| Workstream | Effort | Ưu tiên |
|---|---:|---|
| Core (B01–B08) | 82–116h | Bắt buộc |
| Quality (Q01–Q05) | 35–45h | Bắt buộc |
| Golden (G01–G05) | 30–50h | Có điều kiện |
| Extension (E01–E03) | 18–30h | Cắt trước |
| Integration (I01–I02) | 10–18h | Cắt nếu chưa qua gate |
| Core + Quality | 117–161h | Giữ |
| Core + Quality + Golden | 147–211h | Chỉ cam kết nếu capacity đủ |
| Toàn bộ | 175–259h | Không mặc định làm hết |

Gate 0: mỗi người khai báo giờ rảnh thật theo tuần; chia lại B/G/Q trước khi gán issue. Cảnh và Hiếu dễ bị nghẽn vì foundation và orchestration; Dũng hỗ trợ kiểm contract, test/benchmark và UI shell, không làm thay cả module. Sau slice đầu, cập nhật effort còn lại và bottleneck. Nếu capacity dưới 117h, báo nhóm/giảng viên để thương lượng phạm vi; nếu đủ Core nhưng thiếu Golden thì dừng extension/PoC và giữ demo UC5. Không dựa vào AI để hứa tốc độ gấp nhiều lần.

## 10. Backlog khởi tạo và dependency

Các ID phân công theo tuần ở mục 8 là task/issue ứng viên. Bảng này là epic effort từ v0.4 để theo dõi nguồn lực, không cộng thêm effort của các task con. B = baseline, G = Golden, E = extension, Q = quality, I = integration.

| ID | Phụ trách đề xuất | Giờ công | Phụ thuộc | Điều kiện nghiệm thu / bằng chứng | Tuần |
|---|---|---:|---|---|---|
| B01 | Cả nhóm, Cảnh điều phối | 6–8 | — | Duyệt scope/ADR; merge contract theo baseline, lint/bundle, branch/status; hỏi giảng viên về kiến trúc và thay đổi 202→201 | 13 |
| B02 | Cảnh | 12–16 | B01 | Compose Core+Postgres, migration/seed, health/readiness, error mapping, context lock/unit of work; restart còn dữ liệu | 13 |
| B03 | Cảnh | 10–14 | B02 | register/login/refresh/me; rotation/revoke/hash, ownership, 401/404, token scope policy, auth UI tối thiểu | 13 |
| B04 | Cảnh | 10–14 | B02/B03 | Task 5 ops, Event list/create/detail, FK owner; pagination, date range, ETag, soft delete/detach, context bump | 13 |
| B05 | Dũng | 12–18 | B02/B03 | 7 Fitness ops, exercise seed license, actual sets/volume; planned snapshot internal, start/skip, conditional add set, test 412/428 | 13–14 |
| B06 | Hiếu | 12–16 | B02/B03 | 6 Nutrition ops + meal detail/planned meal detail; food seed, actual snapshot/target, plannedMeal unique link | 13–14 |
| B07 | Hiếu + Cảnh + Dũng | 14–20 | B04/B05/B06 | WeekPlan real mock/awaiting-import, typed draft, accept/reject, Task+Event/workout/PlannedMeal, partial lifecycle, no duplicates, rollback | 13 slice, 14 full |
| B08 | Mỗi owner UI của module mình; Dũng shell | 6–10 | B03–B07 (parallel via mock) | Login, task, workout, meal, week plan E2E; UI có loading/error; Swagger fallback; refresh còn DB data | 13–14 |
| G01 | Cảnh + Dũng | 6–10 | B04/B05/B06 | GET timeline aggregate, fixed/flexible, range/timezone, conflict+missing context, bounded result; compare queries | 14 |
| G02 | Dũng + Hiếu | 6–10 | B05/B06 | Seed routine/template, one planned workout & meal; Short/Move/Skip explicit permission, no actual writes; test unknown allergy/cost | 14 |
| G03 | Dũng + Cảnh | 6–10 | G01/G02 | Pure algorithm hybrid bounded, test fixture, benchmark baseline, no_solution/missing modules; human explainable | 14 |
| G04 | Hiếu + Cảnh | 8–14 | B07/G03 | POST/GET/apply/reject proposal; typed immutable option, revision, expiry, idempotency, DB rollback/concurrency tests | 14 |
| G05 | Dũng | 4–6 | G01/G04 | Today→Rescue→preview→confirm→refresh, stale and no_solution UX, no AI required | 14 |
| E01 | Dũng + Hiếu | 6–10 | G02 | create/list/detail routine & meal template, planned workout endpoint; snapshots, validation | 14 có điều kiện |
| E02 | Cảnh + Hiếu | 8–14 | G01/B06 | preferences and Event edit/delete, PlannedMeal create/list/patch; scoped read and write version | 14 có điều kiện |
| E03 | Cảnh | 4–6 | E02 | repeat weekly ≤12 occurrences, local time, idempotency, edit one, DST test | có điều kiện |
| Q01 | Cả nhóm | 10–12 | B03–B07; G04 nếu có | automated tests across auth/domain/contract/concurrency/rollback, coverage gaps; no mocks claimed as DB proof | 13–15 |
| Q02 | Cảnh + Dũng | 8–10 | B02/B07; G04 nếu có | actual load test p50/p95, throughput/error rate by endpoint, workload config and improvement before/after | 15 |
| Q03 | Hiếu + Cảnh | 7–9 | B03/B07 | BOLA, scopes, input validation, rate limit, redact secrets, provider fallback, dependency review | 14–15 |
| Q04 | Cả nhóm | 5–7 | B01/B07 | lifecycle v1→v2 scenario, breaking diff, migration/deprecation, consumer compatibility test, DX quickstart | 15 |
| Q05 | Cả nhóm | 5–7 | Q01–Q04 | release tag proposal, README reproducible, seed reset, backup plan, report/slides, contribution evidence | 15 |
| I01 | Hiếu | 6–10 | G04 + scope gate | MCP local 3 tools → real REST, scoped test token, network timeout/failure, no apply; fallback independent REST client | có điều kiện |
| I02 | Hiếu | 4–8 | B07 + provider gate | One official provider adapter with verified access, structured output + mock/export fallback, no network in DB lock | có điều kiện |


```mermaid
flowchart TD
  B01-->B02-->B03
  B03-->B04 & B05 & B06
  B04 & B05 & B06 --> B07
  B03-->B08
  B04 & B05 & B06 --> G01
  B05 & B06 --> G02
  G01 & G02 --> G03
  B07 & G03 --> G04 --> G05
  G02 --> E01
  G01 --> E02 --> E03
  B07 --> Q01
  Q01 --> Q02 & Q03
  B07 --> Q04
  Q02 & Q03 & Q04 --> Q05
  G04 --> I01
  B07 --> I02
```

B08 UI phát triển song song qua contract/mock, hoàn tất khi các slice thật chạy. Các test Q bắt đầu cùng code, không chờ Q01 ở cuối. Issue phải nhỏ, ghi owner/reviewer, dependency, expected behavior, lệnh test, evidence. Không gộp toàn bộ module trong một PR lớn.

## 11. Kiểm thử, performance và lifecycle

| Nhóm test | Ca cần có | Kết quả mong đợi |
|---|---|---|
| Auth/Ownership | Token sai/hết hạn, refresh replay, cross-user read/write | 401/404 hoặc 403 thiếu scope; không rò dữ liệu |
| Planner | end<=start, Task ref khác owner, overlap/kề nhau, stale, xóa Task | Validate 422, kề nhau hợp lệ, manual conflict cảnh báo, detach Event |
| Fitness | Set hợp lệ, planned/ended, ETag thiếu/cũ, snapshot | 201; 428/412; reject state sai; volume đúng, planned không set |
| Nutrition | PlannedMeal→log, snapshot khi Food thay đổi, khẩu phần, allergy unknown | Planned không tính actual, unique log, lịch sử ổn định, fail closed |
| WeekPlan | mock/import/accept toàn phần và từng phần, reject, malformed JSON | Draft thật, lưu refs, no duplicates, không ghi sai state |
| Rescue | fixed/ongoing/deadline, thiếu module, no_solution, skip opt-in | Candidate hợp lệ; không bịa availability, không sửa actual |
| PG concurrency | Thêm Event sau draft; hai request khác key/cùng key; key mismatch; injected fault | 409/412; một commit; replay cũ; 422; rollback toàn bộ |
| Rescue expiry | Past start, proposal hết hạn, foreign owner | 409/404, không ghi nghiệp vụ |
| MCP/provider | scope apply, timeout, malformed JSON, không key, Core down | Từ chối đúng, không tự áp dụng, manual/mock fallback |
| Recurrence (E) | Tối đa 12, DST ambiguous/nonexistent, retry | Giới hạn, atomic, cùng local hour, không trùng |
| Contract | lint, bundle, mock, runtime diff, response validation | Schema/examples và code đồng nhất |
| UI | Loading/empty/error, stale, cancel, thiếu context, form opt-in | Người dùng thấy đúng trạng thái; refresh DB dữ liệu không mất |

### 11.1 Benchmark và performance

Reference v0.4: 17/17 unit tests; benchmark 61 scenario, ba chiến lược cùng tìm phương án 59/61; Hybrid goal penalty TB 0, changed blocks 1.80, shift 194.49 phút (Full Greedy 232.88; Selective 192.80, goal penalty 0.05). Oracle grid 5 phút trên 240 case: 190 có nghiệm, Hybrid tìm 187, 174 đạt score tốt nhất trong grid, 13 suboptimal, 3 misses; 253 options được checker kiểm tra. SQLite transaction spike 6/6; chưa chứng minh PostgreSQL lock. UX prototype JS syntax pass, browser timeout. Các số này là synthetic/reference, không phải API latency hoặc kết quả production.

Tuần 15 chạy load test trên môi trường xác định: ghi máy, OS, CPU/RAM, versions, dữ liệu seed, concurrency và duration. Đề xuất warmup rồi 1/5/10 concurrent users × 60s mỗi mức, điều chỉnh theo máy. Tách workload Core (Task/WeekPlan) và Golden nếu có (GET timeline, POST generate, POST apply dùng proposal riêng); không vô tình đo nhiều request tranh cùng resource. Báo p50/p95, throughput, error rate, 409/412 expected riêng, bottleneck (ví dụ N+1 hoặc query thiếu index), đo trước/sau với cùng workload. Không dùng thời gian engine local làm số liệu API.

### 11.2 Security, versioning, developer experience

JWT ngắn hạn, refresh rotation/revoke, password hash, scoped token, owner predicate, validation input, rate limit login/generate, log request ID/status/latency, redact secrets/health data/prompt; CORS allowlist. Test auth/authorization khác nhau và mọi đường ghi context. API v1 prefix, additive change có kiểm consumer; breaking change cần version mới hoặc duyệt trước release. Kịch bản Tuần 15: v1 Event dùng `startAt/endAt`, v2 `timeRange` object, duy trì adapter v1 trong thời gian deprecation, test consumer v1/v2, migration guide, thông báo và rollback. Không tuyên bố v2 đã phát hành nếu chỉ mô tả kịch bản. Quickstart login→UC5→timeline/rescue nếu có; curl/Postman, error examples, seed reset, README, health/readiness, release tag và monitoring plan.

## 12. Cấu trúc repo và quy trình làm việc

```text
UP/
├─ api/                  openapi.yaml, components, paths, schemas, examples, bundle, Swagger
├─ docs/                 prototype hiện tại, giữ làm tham khảo
├─ frontend/             đề xuất: shell, API client, auth/planner/fitness/nutrition/plans/rescue
├─ backend/              đề xuất: app, domains, orchestration, common, migrations, tests
├─ integrations/mcp/     chỉ khi PoC qua gate
├─ design/               brief, design, resource-model, erd, architecture, ADR, backlog
├─ reports/              T12–T15, evidence, benchmark/load/security
├─ plan.md, plan-roadmap.md, product-brief.md
└─ README.md
```

Cảnh giữ `api/components.yaml`, `api/paths/auth-planner.yaml`, CI và bundle; Dũng `api/paths/fitness.yaml`, schemas/examples Fitness, sơ đồ; Hiếu `api/paths/nutrition-plans.yaml`, schemas/examples Nutrition/Plans; file Rescue riêng chỉ tạo sau thống nhất để tránh conflict. Cảnh tích hợp root refs; thay đổi schema dùng chung review chéo. Các đường dẫn backend/frontend là đề xuất, đối chiếu tree thực tế trước khi tạo. Không xóa `docs/` hay thay GitHub Pages tự động.

Làm việc theo nhánh hiện tại đã thống nhất; kiểm `git status`, tránh ghi đè uncommitted changes. PR nhỏ, người khác duyệt; không merge/push tự động ngoài quy trình nhóm. Giữ bằng chứng lịch sử Week 12. Mỗi tính năng theo contract → migration/schema → service/router → tests → UI nhỏ → review → commit. Mỗi thành viên phải hiểu input/output, invariants, failure path, debug không AI. Definition of Done: hợp đồng và code khớp, test happy/error/owner, ghi dữ liệu thật nếu yêu cầu, documentation và link PR/commit hoặc test output.

## 13. Rủi ro và điều kiện dừng

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| Scope/capacity chưa chốt | Cao | Core+Quality trước, Golden có gate, 52 là target dài hơn; phân lại theo giờ thật |
| Spec delta chưa merge/202→201 breaking | Cao | Duyệt nhóm/giảng viên, merge modular, lint/bundle/mock và runtime diff |
| Stale/TOCTOU hoặc writer bỏ lock | Cao | PG integration test nhiều connection, context row + lock ordering, rollback |
| Heuristic bỏ lỡ nghiệm | Cao | Bounded search, oracle, no_solution trung thực; không tự relax hard constraints |
| Dữ liệu thiếu/cold start | Cao | Progressive Context, seed có nhãn, user xác nhận availability; template-first |
| Dinh dưỡng sai/thiếu dị ứng | Cao | Nguồn và đơn vị rõ, snapshot, unknown không an toàn mặc định |
| MCP/provider không tích hợp được | Trung bình–cao | Mock/manual/BYOAI; REST client dự phòng, không yêu cầu paid API |
| Chỉ một người hiểu module | Cao | Review chéo, giải thích và test từng slice, luyện bảo vệ toàn nhóm |
| Frontend AI-generated khó kiểm soát | Trung bình | Tái sử dụng có review, test nhỏ và Swagger fallback |
| Không có bằng chứng | Cao | Gắn issue/commit/test/log/response thật; phân biệt mock, prototype và backend |

### Gate và checklist nghiệm thu

- [ ] G0: nhóm xác nhận capacity, scope, kiến trúc với giảng viên; duyệt breaking changes; merge/lint/bundle/mock contract trước khi triển khai hàng loạt.
- [ ] G1 (T13): DB thật, migration/seed, core auth/CRUD, E2E >=3 request + lỗi, report/slide/commit evidence.
- [ ] G2 (T14): UC1–5 đủ, mock/export-import lưu thật, tests automated, API khớp runtime, README/demo tái hiện.
- [ ] G3 (Golden): đủ thời gian sau khi dành Quality, proposal từ >=2 domain, no_solution/missing context, PG atomicity/concurrency/retry, không tạo actual giả.
- [ ] G4 (T15): feature freeze, performance/security, lifecycle, DX, release/tag, đóng góp và hạn chế.
- [ ] G5 (MCP): qua G2/G3 và không ảnh hưởng G4; client thật, scope và timeout/failure. Nếu không đạt, hoãn.

## 14. Quyết định cần nhóm chốt trước triển khai

| Mã | Quyết định | Người chuẩn bị | Điều kiện |
|---|---|---|---|
| Q1 | 32 Core, 37 Golden nếu đủ capacity, 52 extension; giữ UC1–5 | Cả nhóm | Rubric/giảng viên và giờ thực tế |
| Q2 | FastAPI/PostgreSQL modular monolith, independent MCP | Cảnh | Giảng viên chấp nhận ranh giới dịch vụ; pin versions |
| Q3 | WeekPlan 201 vs giữ 202 thật, typed payload, required headers | Hiếu + Cảnh | Review API compatibility và examples, lint/mock |
| Q4 | Domain-owned schedule, revision/lock, snapshot, rounding | Cảnh + Dũng + Hiếu | ADR và test PG, kiểm dinh dưỡng |
| Q5 | Hybrid policies, max 3 affected, Golden seed vs nhập liệu thật | Dũng + nhóm | Review benchmark và phạm vi; không hứa nghiệm tối ưu |
| Q6 | Frontend JS, module owners, prototype reuse, hosting | Dũng + nhóm | Chốt thư mục/flow, browser test |
| Q7 | MCP local và một provider thật, quota/credential/chi phí | Hiếu | Actual API access và scoped client; không tự phát sinh phí |
| Q8 | Phân công, lịch review và release | Cả nhóm | Xác nhận effort/capacity, owner/reviewer từng issue |

**Trạng thái ngày 28/11/2026:** các tài liệu và reference tests v0.4 đã có, nhưng chưa merge contract, chưa có chứng cứ PostgreSQL integration/backend/MCP/provider thật, load test, khảo sát người dùng hay review độc lập bên ngoài. `external-review-brief.md` có trong gói v0.4 để đánh giá chéo. Kế hoạch này là bản đề xuất để nhóm chốt, không phải báo cáo đã hoàn thành các mốc. Không sửa repository trong lần soạn tài liệu này.
