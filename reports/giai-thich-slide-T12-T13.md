# Giải thích chi tiết slide SOA tuần 12 và tuần 13

[Slide tuần 12](slides/UP-slide-T12.pdf) · [Slide tuần 13 PDF](slides/UP-slide-T13.pdf) · [PowerPoint tuần 13](slides/UP-slide-T13.pptx) · [Yêu cầu của giảng viên](requirements/SOA-report-T13.pdf)

Mốc mã nguồn được đối chiếu trong bản giảng: `c590423` trên `main`, ngày 02/12/2026. Các nhận định về runtime, bằng chứng và phần còn thiếu bên dưới gắn với mốc này; commit tài liệu được ghi nhận riêng trong lịch sử Git.

Mình đi theo đúng thứ tự **8 slide tuần 12**, sau đó **7 slide tuần 13**. Mạch cần hiểu xuyên suốt là: **tuần 12 hoàn thành thiết kế và mock; tuần 13 chuyển các thiết kế đó thành backend có xử lý nghiệp vụ, lưu database và kiểm thử.**

## Tuần 12 slide 1 Giới thiệu UP và bài toán cần giải quyết

Nguồn: [Slide tuần 12 trang 1](slides/UP-slide-T12.pdf#page=1).

UP quản lý ba nhóm hoạt động cá nhân: công việc, tập luyện và ăn uống. Vấn đề slide nêu là các hoạt động này thường được quản lý rời rạc, trong khi chúng ảnh hưởng trực tiếp đến nhau.

Ví dụ minh họa: người dùng đã có lịch học hoặc làm việc vào buổi tối, nhưng kế hoạch tập luyện vẫn xếp một buổi tập dài vào đúng thời gian đó. Hoặc một ngày tập nặng nhưng kế hoạch ăn uống không được điều chỉnh tương ứng. Nhóm muốn tạo một nền tảng có dữ liệu chung để hỗ trợ lập kế hoạch phù hợp hơn.

Phần “kịch bản tuần do AI đề xuất” có nghĩa AI hỗ trợ đưa ra phương án. Người dùng vẫn phải xem xét và xác nhận trước khi phương án trở thành dữ liệu hoạt động.

Dòng cuối nói nhóm chọn **thiết kế hợp đồng API trước**. Ba công cụ có vai trò khác nhau:

| Công cụ | Vai trò |
|---|---|
| OpenAPI | Mô tả API có những đường dẫn, phương thức, dữ liệu vào và dữ liệu ra nào |
| Spectral | Kiểm tra tài liệu OpenAPI có tuân thủ các quy tắc đã đặt ra hay không |
| Prism | Dựng server mô phỏng để trả response theo hợp đồng |

Ví dụ, OpenAPI có thể quy định đăng nhập thành công trả token. Prism có thể trả một token mẫu để frontend thử tích hợp, dù phía sau chưa có quá trình kiểm tra mật khẩu hay truy vấn database.

Khi trình bày slide này, cần nói rõ **bài toán, mục tiêu và cách tiếp cận**. Chưa nên giới thiệu các chức năng như thể toàn bộ sản phẩm đã hoàn thành.


## Tuần 12 slide 2 MVP gồm năm use case

Nguồn: [Slide tuần 12 trang 2](slides/UP-slide-T12.pdf#page=2).

MVP là phạm vi chức năng cốt lõi mà nhóm ưu tiên hoàn thành. Năm use case trong slide tạo thành một chuỗi có liên hệ với nhau.

| Use case | Nội dung và ý nghĩa |
|---|---|
| UC1 — Tài khoản | Xác định người đang sử dụng hệ thống, đăng nhập và duy trì phiên |
| UC2 — Công việc và lịch | Quản lý việc cần làm và khoảng thời gian thực hiện |
| UC3 — Tập luyện | Ghi buổi tập, các hiệp đã thực hiện và xem lịch sử |
| UC4 — Dinh dưỡng | Ghi bữa ăn, tính kcal và các chất dinh dưỡng |
| UC5 — Kịch bản tuần | Đề xuất cách bố trí công việc, tập luyện và ăn uống trong tuần |

Ở **UC2**, cần phân biệt `Task` và `Event`.

- `Task` diễn tả việc cần hoàn thành, chẳng hạn “hoàn thành báo cáo SOA”.
- `Event` diễn tả một khoảng thời gian trên lịch, chẳng hạn “làm báo cáo từ 19:00 đến 20:30”.

Một công việc có thể có hạn hoàn thành nhưng chưa được xếp vào giờ cụ thể. Đây là lý do hai khái niệm cần được tách ra.

Ở **UC3**, `Exercise` là bài tập trong danh mục; `WorkoutSession` là một buổi tập; `WorkoutSet` là một hiệp thực tế trong buổi đó. “Bench press” là bài tập, còn “10 lần với 50 kg” là kết quả của một hiệp.

Ở **UC4**, `Food` là thông tin thực phẩm; `MealLog` là bữa ăn người dùng đã ghi nhận. Hệ thống phải tính theo khẩu phần thực tế, thay vì chỉ lưu tên món ăn.

**UC5 phụ thuộc vào dữ liệu của những use case trước.** Muốn đề xuất một tuần hợp lý, hệ thống cần biết công việc, lịch bận, mục tiêu tập luyện và thông tin dinh dưỡng.

BYOAI là cách người dùng mang công cụ AI của mình vào quy trình: hệ thống xuất prompt, người dùng lấy kết quả từ bên ngoài rồi nhập lại. Mock Provider cung cấp nội dung mẫu để kiểm thử mà không phụ thuộc dịch vụ AI.

Virtual Trainer và connector AI thuộc phần mở rộng. Các mục thu chi, học tập, camera đầy đủ và nhập CSV nằm ngoài MVP. Cách xác định phạm vi này giúp nhóm ưu tiên hoàn thành chức năng cốt lõi trước.


## Tuần 12 slide 3 Sáu quy ước chung của API

Nguồn: [Slide tuần 12 trang 3](slides/UP-slide-T12.pdf#page=3).

Slide này giải thích các nguyên tắc giúp API của ba thành viên có hành vi thống nhất.

**1. Lỗi có một cấu trúc chung**

API sử dụng `application/problem+json`. Các trường thường gặp gồm:

| Trường | Ý nghĩa |
|---|---|
| `type` | Loại vấn đề |
| `title` | Tên ngắn của lỗi |
| `status` | HTTP status |
| `detail` | Giải thích cụ thể |
| `instance` | Đường dẫn request gặp lỗi |
| `errors[]` | Chi tiết các trường nhập sai, nếu có |

Nhờ cấu trúc chung, frontend có thể xử lý lỗi theo một cách nhất quán. Ví dụ, đăng nhập sai và nhập số lần tập không hợp lệ đều có định dạng lỗi dễ đọc, dù nguyên nhân và status khác nhau.

**2. Danh sách có phân trang**

Client gửi `page`, `size`, `sort`; server trả `items`, `page`, `size`, `total`.

Ví dụ, `page=2&size=20` yêu cầu trang thứ hai, mỗi trang tối đa 20 phần tử. Giới hạn `size <= 100` giúp tránh một request lấy quá nhiều dữ liệu.

**3. Cập nhật có kiểm tra phiên bản**

`ETag` cho client biết phiên bản hiện tại của tài nguyên. Khi cập nhật, client gửi lại phiên bản đó trong `If-Match`.

Ví dụ:

1. Hai tab cùng đọc một buổi tập ở phiên bản `"1"`.
2. Tab A cập nhật thành công, tài nguyên chuyển thành `"2"`.
3. Tab B vẫn gửi `If-Match: "1"`.
4. Server trả `412` để ngăn tab B ghi đè dữ liệu mới của tab A.

Đến tuần 13, implementation còn phân biệt thiếu `If-Match` bằng `428`.

**4. Xác thực và quyền sở hữu**

JWT Bearer giúp backend xác định người gọi API. Tuy nhiên, đăng nhập thành công chưa có nghĩa được đọc mọi dữ liệu.

Backend còn phải kiểm tra tài nguyên thuộc về người dùng đó. Theo quy ước của dự án, truy cập dữ liệu người khác trả `404`, để tránh tiết lộ tài nguyên của người khác có tồn tại.

**5. Phiên bản API**

Tiền tố `/api/v1` thể hiện phiên bản hợp đồng. Khi thay đổi tên trường, kiểu dữ liệu hoặc hành vi mà client đang phụ thuộc, nhóm phải xem xét ảnh hưởng tương thích.

Đây là lý do các thay đổi như `202 → 201` ở tuần 13 cần được ghi nhận và review. Việc có `/api/v1` chưa chứng minh nhóm đã hoàn thành toàn bộ quy trình chuyển đổi phiên bản.

**6. Giới hạn tốc độ**

`429` báo client gửi quá nhiều request. Header `Retry-After` cho biết thời gian nên chờ trước khi thử lại.

Ở tuần 12, các nội dung này là quy ước thiết kế. Sang tuần 13, nhóm phải chứng minh những quy ước tương ứng đã được thực thi bằng code và test.


## Tuần 12 slide 4 Resource model khác cấu trúc bảng database

Nguồn: [Slide tuần 12 trang 4](slides/UP-slide-T12.pdf#page=4).

**Resource là cách API trình bày một khái niệm cho client.** Bảng database là cách hệ thống lưu dữ liệu bên trong. Hai cấu trúc có thể khác nhau.

Ví dụ thứ nhất là `WorkoutSession.sets[]`.

Client muốn mở một buổi tập và thấy ngay các hiệp trong buổi đó. API có thể trả một object chứa `sets[]`. Trong database, nhóm tách thành:

- Bảng `WorkoutSession` lưu thông tin chung của buổi tập.
- Bảng `WorkoutSet` lưu từng hiệp.
- Khóa ngoại `session_id` xác định hiệp thuộc buổi nào.

Backend truy vấn rồi ghép dữ liệu thành response thuận tiện cho client.

Ví dụ thứ hai là `NutritionTarget`.

Đây là kết quả tính từ `NutritionProfile`, gồm các mục tiêu như kcal và macro. Vì là dữ liệu được tính, nó không nhất thiết cần một bảng riêng.

Ví dụ thứ ba là `WeekPlan.items[]`.

Một bản kế hoạch có thể chứa các mục thuộc nhiều loại: công việc, buổi tập hoặc bữa ăn. API gom chúng vào một kế hoạch để người dùng xem và xác nhận.

Câu “chỉ `:accept` mới ghi bảng thật” trong slide cũ cần hiểu chính xác: **accept dự kiến tạo các bản ghi nghiệp vụ từ đề xuất**. Đến tuần 13, bản thân draft `WeekPlan` và `WeekPlanItem` đã được lưu trong database. Tuy nhiên, việc tạo draft chưa có nghĩa công việc, buổi tập hoặc bữa ăn đó đã được thực hiện.

Đặc biệt, nhận một kế hoạch tập luyện không được tự tạo `WorkoutSet` giả như người dùng đã tập. Tương tự, nhận kế hoạch ăn uống không được tự tạo `MealLog` như người dùng đã ăn.

Ví dụ cuối là `User`: database cần lưu `password_hash` để kiểm tra mật khẩu, nhưng `/users/me` chỉ trả những trường được phép công khai cho chính người dùng.


## Tuần 12 slide 5 ERD logic và quyền sở hữu dữ liệu

Nguồn: [Slide tuần 12 trang 5](slides/UP-slide-T12.pdf#page=5).

ERD mô tả các thực thể và quan hệ giữa chúng. Bản tuần 12 có **12 thực thể**, được chia thành các nhóm:

| Nhóm | Các thực thể |
|---|---|
| Người dùng | `User` |
| Công việc và lịch | `Task`, `Event` |
| Tập luyện | `Exercise`, `WorkoutSession`, `WorkoutSet` |
| Dinh dưỡng | `Food`, `MealLog`, `MealLogItem`, `NutritionProfile` |
| Kế hoạch tuần | `WeekPlan`, `WeekPlanItem` |

Các ký hiệu khóa cần hiểu:

- **PK:** khóa chính, xác định duy nhất một bản ghi.
- **FK:** khóa ngoại, tham chiếu đến bản ghi ở bảng khác.
- **UK:** giá trị hoặc tổ hợp giá trị phải duy nhất.

Các quan hệ chính trên sơ đồ:

- Một người dùng có thể có nhiều công việc, sự kiện, buổi tập, bữa ăn và kế hoạch tuần.
- Một buổi tập có nhiều hiệp.
- Mỗi hiệp tham chiếu một bài tập trong danh mục.
- Một nhật ký bữa ăn có các món hoặc khẩu phần.
- Mỗi mục ăn tham chiếu thực phẩm.
- Một kế hoạch tuần có nhiều mục kế hoạch.
- Một người dùng có tối đa một hồ sơ dinh dưỡng theo thiết kế này.

Điểm trung tâm là **dữ liệu cá nhân có chủ sở hữu**. Khi người dùng yêu cầu một bản ghi, backend cần kiểm tra cả ID bản ghi và ID người sở hữu.

Tuy nhiên, dòng chú thích cuối slide rất quan trọng: đây mới là **ERD logic đề xuất**, chưa phải bằng chứng các bảng đã được tạo trong PostgreSQL. Muốn chứng minh triển khai, tuần 13 phải có migration, database chạy được và dữ liệu ghi/đọc thực tế.


## Tuần 12 slide 6 Kiến trúc modular monolith và các đánh đổi

Nguồn: [Slide tuần 12 trang 6](slides/UP-slide-T12.pdf#page=6).

Kiến trúc trong slide gồm frontend, FastAPI, lớp truy cập dữ liệu và PostgreSQL.

**Modular monolith** nghĩa là backend được chia thành các module có trách nhiệm riêng, nhưng vẫn chạy trong cùng một ứng dụng và được triển khai cùng nhau.

Năm module dự kiến là:

| Module | Trách nhiệm |
|---|---|
| Identity | Tài khoản, đăng nhập và phiên |
| Planner | Công việc và sự kiện |
| Fitness | Bài tập, buổi tập và hiệp |
| Nutrition | Thực phẩm, hồ sơ và nhật ký ăn |
| Plans | Điều phối kế hoạch tuần |

Nhóm chọn cách này vì dễ cấu hình, chạy và xử lý transaction chung. Với ba thành viên, việc vận hành nhiều dịch vụ độc lập có thể làm tăng đáng kể công việc tích hợp.

Đánh đổi là các module chưa được triển khai hoặc mở rộng độc lập như những dịch vụ riêng biệt.

**FastAPI** tiếp nhận request và tổ chức các route. **SQLAlchemy** ánh xạ dữ liệu giữa code và database, đồng thời hỗ trợ truy vấn và transaction. **Alembic** quản lý thay đổi schema qua các phiên bản migration. **PostgreSQL** lưu dữ liệu bền vững.

Docker Compose được dự kiến dùng để khởi động ứng dụng và database với cấu hình thống nhất. `/healthz` kiểm tra ứng dụng còn phản hồi; `/ready` kiểm tra điều kiện sẵn sàng, trong bản tuần 13 có truy vấn database.

Phần AI được đặt ở lớp tích hợp để nghiệp vụ chính vẫn hoạt động khi không gọi được dịch vụ AI. Mock và BYOAI là những cách phục vụ kiểm thử, demo và nhập đề xuất.

Virtual Trainer chỉ là PoC mở rộng, giới hạn một hoặc hai bài. Không nên trình bày nó như một chức năng lõi đã hoàn thành.

Dòng HTTPS trong slide cũ là hướng thiết kế. Compose local tuần 13 đang cung cấp HTTP trên localhost; chưa có bằng chứng triển khai HTTPS hoàn chỉnh trong phần demo này.


## Tuần 12 slide 7 Luồng UC5 — AI đề xuất, người dùng quyết định

Nguồn: [Slide tuần 12 trang 7](slides/UP-slide-T12.pdf#page=7).

Luồng được thiết kế gồm năm bước.

**Bước 1 — Đăng nhập**

`POST /auth/login` trả `200` và token. Các request tiếp theo dùng token để xác định người dùng.

**Bước 2 — Yêu cầu tạo kế hoạch**

Slide cũ thiết kế `POST /week-plans` trả `202`, trạng thái `pending`.

Ý nghĩa của `202` trong thiết kế này là server nhận yêu cầu nhưng công việc tạo kế hoạch chưa hoàn tất. Client cần theo dõi kết quả sau đó.

**Bước 3 — Đọc kế hoạch**

Client gọi `GET /week-plans/{id}` để lấy trạng thái và nội dung hiện tại.

- `draft`: đã có bản nháp.
- `awaiting-input`: đang chờ người dùng đưa kết quả từ bên ngoài vào.

**Bước 4 — Import kết quả**

`:import` dự kiến nhận dữ liệu từ công cụ AI bên ngoài. Backend phải kiểm tra cấu trúc và các tham chiếu, thay vì tin mọi JSON do AI tạo.

Trong slide tuần 12, bước này vẫn là đề xuất chờ duyệt.

**Bước 5 — Accept**

`:accept` dự kiến biến những đề xuất được người dùng chọn thành các bản ghi nghiệp vụ.

Hai yêu cầu quan trọng đi kèm:

- **Transaction:** các thay đổi liên quan phải thành công hoặc thất bại cùng nhau.
- **Retry không tạo trùng:** nếu client gửi lại vì mất kết nối hoặc timeout, server không tạo thêm bản sao của cùng công việc hoặc lịch.

Các mã lỗi ở cuối slide thể hiện những tình huống cần thiết kế: chưa đăng nhập, sai quyền sở hữu, xung đột trạng thái, phiên bản cũ, input sai hoặc quá nhiều request.

Toàn bộ demo tuần 12 dùng mock. Đến tuần 13, luồng đã thay đổi: tạo WeekPlan trả `201`, còn import/accept/reject vẫn chưa có runtime. Vì vậy không dùng slide cũ để khẳng định UC5 đã hoàn tất.


## Tuần 12 slide 8 Bằng chứng đã có và kế hoạch tiếp theo

Nguồn: [Slide tuần 12 trang 8](slides/UP-slide-T12.pdf#page=8).

Slide này phân biệt kết quả đã kiểm chứng với kế hoạch.

Các kết quả tuần 12 gồm:

| Bằng chứng | Chứng minh được điều gì |
|---|---|
| Spectral: 0 lỗi | Spec vượt qua các quy tắc lint được cấu hình |
| Prism trả login 200, tạo plan 202, accept 200 | Có thể thử luồng gọi API theo hợp đồng |
| Ca lỗi 409 và 422 | Hợp đồng có mô tả response lỗi tương ứng |
| Swagger UI hiển thị 27 operation | Có tài liệu giao diện để xem và thử hợp đồng |

Những bằng chứng này chưa chứng minh được việc kiểm mật khẩu thật, ghi database, kiểm tra owner hoặc gọi AI thật.

Kế hoạch lúc đó là:

- Tuần 13 dựng backend, PostgreSQL, Identity và Planner.
- Tuần 14 hoàn thiện Fitness, Nutrition và WeekPlan.
- Tuần 15 tập trung versioning, tải, bảo mật và tài liệu.

Khi báo cáo tuần 13, cần nói kế hoạch đã được điều chỉnh: một phần Fitness và Nutrition đã được triển khai sớm để tạo luồng nghiệp vụ thực tế có thể demo.

Rủi ro lớn nhất được nêu là phạm vi công việc so với số thành viên và thời gian. Biện pháp xử lý là ưu tiên các use case cốt lõi, đồng thời giữ các phần mở rộng có điều kiện.


## Tuần 13 slide 1 Tổng kết kết quả tuần 12 và tiếp thu góp ý

Nguồn: [Slide tuần 13 trang 1](slides/UP-slide-T13.pptx#page=1).

Trang này dùng để nối báo cáo cũ với mốc triển khai hiện tại. Khi thuyết trình, chỉ cần tóm tắt bốn nhóm sản phẩm đã làm ở tuần 12:

1. Phạm vi và thiết kế.
2. Hợp đồng OpenAPI.
3. Lint và mock.
4. Phân công, PR và kế hoạch.

Cột “bằng chứng” cho biết mỗi kết quả có thể kiểm tra ở đâu. Đây là yêu cầu của thầy: một nội dung được báo cáo là hoàn thành cần có tài liệu, code, commit, PR hoặc kết quả thực thi tương ứng.

Góp ý của thầy do bạn cung cấp là nội dung tuần 12 ổn, cần đưa thêm ERD và các biểu đồ vào slide. Bản mới đã thể hiện:

- Trang 3: kiến trúc triển khai.
- Trang 4: ERD và giải thích resource model.
- Trang 5: luồng tuần tự cho demo API.

Điểm cần nhấn mạnh khi chuyển trang là:

> “Tuần 12 nhóm đã hoàn thành thiết kế và hợp đồng API. Sang tuần 13, nhóm triển khai backend để kiểm chứng các thiết kế đó bằng dữ liệu và nghiệp vụ thực tế.”

Không cần đọc lại toàn bộ tám slide cũ trong buổi báo cáo tuần 13; trang này đã cô đọng những kết quả cần nhắc lại.


## Tuần 13 slide 2 Các chức năng đã có trong backend

Nguồn: [Slide tuần 13 trang 2](slides/UP-slide-T13.pptx#page=2).

“Có trong runtime” nghĩa là đã có route và code xử lý trong ứng dụng FastAPI, có thể thực thi khi backend và PostgreSQL được cấu hình đúng.

Các chức năng trong slide không có cùng mức CRUD:

| Module | Phần đã triển khai |
|---|---|
| Identity | Register, login, refresh và đọc thông tin người dùng hiện tại |
| Planner | Task có CRUD; Event có tạo, danh sách và chi tiết |
| Fitness | Đọc danh mục bài tập; tạo, đọc, cập nhật buổi tập; thêm hiệp |
| Nutrition | Foods, profile, targets, ghi/đọc nhật ký ăn và đọc PlannedMeal |
| WeekPlan | Tạo và đọc draft hoặc prompt BYOAI đã lưu |

**Task CRUD** tương ứng với:

```text
POST   /tasks
GET    /tasks
GET    /tasks/{id}
PATCH  /tasks/{id}
DELETE /tasks/{id}
```

Task có đầy đủ nhóm thao tác cơ bản. Event hiện chưa có PATCH/DELETE, nên không gọi Event là CRUD hoàn chỉnh.

Ở Fitness, backend tự tính volume và kiểm tra trạng thái. Ở Nutrition, backend giữ snapshot thông tin thực phẩm trong nhật ký ăn. Đây là các xử lý nghiệp vụ vượt ra ngoài việc nhận JSON rồi lưu nguyên trạng.

Với WeekPlan, phần đã có là lưu bản nháp và đọc lại. Mock hiện tạo nội dung minh họa; BYOAI export lưu prompt và trạng thái chờ nhập. Chưa có import/accept/reject trong runtime.

Các con số cuối slide được hiểu như sau:

```text
32 operation trong hợp đồng
− 3 operation planned
= 29 operation đã triển khai
```

So với hợp đồng tuần 12, năm operation bổ sung là:

```text
GET  /events/{id}
GET  /meal-logs/{id}
GET  /planned-meals/{id}
POST /week-plans/{id}:import
POST /week-plans/{id}:reject
```

Ba GET đã triển khai; hai action mới và action accept có sẵn trong thiết kế cũ đều còn planned.

Không dùng `29/32` để kết luận MVP hoàn thành khoảng 91%, vì mức độ hoàn thành còn phụ thuộc luồng nghiệp vụ, xử lý lỗi và các chức năng quan trọng.

Thay đổi `202 → 201` của WeekPlan có lý do cụ thể: implementation hiện tạo và lưu kết quả đồng bộ ngay trong request. Khi tài nguyên đã được tạo, `201` phản ánh hành vi đó. ADR-001 ghi nhận thay đổi nhưng vẫn cần review.


## Tuần 13 slide 3 Một request đi qua backend như thế nào

Nguồn: [Slide tuần 13 trang 3](slides/UP-slide-T13.pptx#page=3).

Sơ đồ bên trái thể hiện đường đi của request:

```text
Frontend / Swagger / Postman
→ FastAPI và module tương ứng
→ Validation, nghiệp vụ, transaction
→ PostgreSQL
```

Ví dụ người dùng thêm một hiệp tập:

1. Client gửi request cùng bearer token.
2. Backend xác thực token và xác định người dùng.
3. Backend kiểm tra dữ liệu như `reps`, `weightKg`, `exerciseId`.
4. Backend tìm buổi tập thuộc người dùng đó.
5. Backend kiểm tra `If-Match` và trạng thái buổi tập.
6. Backend tạo hiệp, tăng phiên bản và cập nhật revision liên quan.
7. Transaction thành công thì commit; có lỗi thì rollback.

**Khóa context trước, khóa resource sau**

`PlanningContext` giữ revision của dữ liệu phục vụ lập kế hoạch theo người dùng. Các thao tác ghi ảnh hưởng đến lập lịch lấy khóa context trước, rồi mới khóa tài nguyên cần sửa.

Thứ tự chung giúp các đường ghi phối hợp với nhau. Đây là giao thức cần code và kiểm thử, không phải chỉ vẽ sơ đồ là đã chứng minh mọi tình huống đồng thời đều đúng.

Cần phân biệt:

- `version`: phiên bản của một tài nguyên cụ thể, dùng cho ETag.
- `revision`: phiên bản ngữ cảnh lập kế hoạch của người dùng.

**Migration và seed**

Migration tạo hoặc thay đổi schema theo phiên bản. Seed nạp dữ liệu mẫu vào các bảng đã có.

Bản hiện tại có 24 bài tập và hai thực phẩm minh họa. Seed được thiết kế chạy lại mà không nhân bản các mục đã tồn tại. Volume `up_data` giúp PostgreSQL giữ dữ liệu khi container được khởi động lại.

**JWT và refresh token**

Access token có hạn 15 phút. Refresh token có hạn bảy ngày và được dùng để xin token mới.

JWT được ký để backend kiểm tra tính hợp lệ của nội dung token. Chữ ký không có nghĩa mọi nội dung token được mã hóa bí mật.

Trong implementation hiện tại, backend còn kiểm tra người dùng và trạng thái thu hồi của token family trong database. Vì vậy không nên mô tả toàn bộ cơ chế này là không cần đọc database.

**Xác thực khác phân quyền**

- Xác thực: người gọi là ai?
- Phân quyền: người đó được thao tác với bản ghi này không?

Một token hợp lệ của B không cho phép B đọc buổi tập của A. Backend lọc đồng thời theo ID tài nguyên và `user_id`.

Mật khẩu được băm bằng scrypt có salt. Refresh token chỉ lưu hash trong database. File cấu hình chứa secret được loại khỏi Git và Docker build context.


## Tuần 13 slide 4 ERD đã được triển khai thành 15 bảng

Nguồn: [Slide tuần 13 trang 4](slides/UP-slide-T13.pptx#page=4).

Tuần 12 có 12 thực thể trong ERD logic. Tuần 13 bổ sung `RefreshToken`, `PlanningContext`, `PlannedMeal`, thành 15 bảng có migration.

| Nhóm | Bảng | Trách nhiệm |
|---|---|---|
| Identity | `User` | Thông tin tài khoản |
| Identity | `RefreshToken` | Hash token, thời hạn, family và trạng thái sử dụng/thu hồi |
| Identity | `PlanningContext` | Revision ngữ cảnh lập kế hoạch của người dùng |
| Planner | `Task` | Công việc, trạng thái, hạn và phiên bản |
| Planner | `Event` | Khoảng thời gian trên lịch, có thể liên kết Task |
| Fitness | `Exercise` | Danh mục bài tập |
| Fitness | `WorkoutSession` | Buổi tập và vòng đời của buổi tập |
| Fitness | `WorkoutSet` | Các hiệp đã thực hiện |
| Nutrition | `NutritionProfile` | Hồ sơ dùng để tính mục tiêu |
| Nutrition | `Food` | Dữ liệu thực phẩm |
| Nutrition | `PlannedMeal` | Bữa ăn dự kiến |
| Nutrition | `MealLog` | Bữa ăn đã ghi nhận |
| Nutrition | `MealLogItem` | Khẩu phần và snapshot từng món |
| Plans | `WeekPlan` | Thông tin chung của kế hoạch tuần |
| Plans | `WeekPlanItem` | Từng mục đề xuất trong kế hoạch |

Các quan hệ cần giải thích kỹ:

**WorkoutSession — WorkoutSet — Exercise**

Một session có nhiều set. Mỗi set thuộc một session và tham chiếu một exercise. Exercise có thể được sử dụng trong nhiều set của nhiều buổi tập.

Cách tách này tránh lặp toàn bộ thông tin bài tập trong mỗi hiệp.

**Task — Event**

Event có thể tham chiếu Task thông qua `task_id`. Quan hệ này có thể rỗng vì một sự kiện không nhất thiết xuất phát từ một công việc.

Implementation còn ràng buộc liên kết theo cùng người sở hữu, tránh gắn Event của người này với Task của người khác.

**PlannedMeal — MealLog**

PlannedMeal là dự kiến; MealLog là ghi nhận thực tế.

Một MealLog có thể được nhập thủ công nên không bắt buộc có `planned_meal_id`. Khi có liên kết, ràng buộc duy nhất giúp một PlannedMeal không bị ghi nhận thành nhiều MealLog.

**MealLogItem giữ snapshot**

Khi ghi bữa ăn, hệ thống giữ lại thông tin dinh dưỡng cần thiết tại thời điểm đó. Nếu sau này dữ liệu Food thay đổi, lịch sử bữa ăn không bị tính lại theo giá trị mới.

**NutritionProfile và NutritionTarget**

Profile có bảng lưu trữ. Target được tính từ Profile nên không có bảng `NutritionTarget` trong 15 bảng này.

Dòng resource model cuối slide nhắc rằng response API có thể ghép dữ liệu từ nhiều bảng hoặc chứa dữ liệu được tính.

Có đủ bảng và migration không đồng nghĩa mọi chức năng đã có public API. Ví dụ, tạo PlannedMeal hiện có service nội bộ; điều đó chưa chứng minh action accept của WeekPlan đã hoàn thành.


## Tuần 13 slide 5 Demo ghi và hoàn tất một buổi tập

Nguồn: [Slide tuần 13 trang 5](slides/UP-slide-T13.pptx#page=5).

Đây là phần chính theo yêu cầu của thầy. Cần chuyển sang Swagger hoặc Postman đang gọi backend thật.

Các đường dẫn dưới đây dùng tiền tố `/api/v1`. Trước luồng chính, đăng nhập lấy access token và đọc catalog để có `exerciseId` thật.

**Bước 1 — Tạo buổi tập**

```http
POST /api/v1/workout-sessions
Authorization: Bearer <accessToken>
Content-Type: application/json
```

Body minh họa:

```json
{
  "title": "Demo buổi tập",
  "startedAt": "2026-12-02T02:00:00Z"
}
```

Kỳ vọng `201`, trạng thái `in_progress`, có ID buổi tập và `ETag: "1"`.

Backend tạo bản ghi session trong PostgreSQL. Các bước sau phải dùng đúng ID này.

**Bước 2 — Thêm một hiệp**

```http
POST /api/v1/workout-sessions/{id}/sets
Authorization: Bearer <accessToken>
If-Match: "1"
Content-Type: application/json
```

Body minh họa, thay `exerciseId` bằng UUID đã đọc từ API:

```json
{
  "exerciseId": "<UUID bài tập>",
  "reps": 10,
  "weightKg": 50,
  "rpe": 7
}
```

Backend kiểm tra owner, phiên bản, trạng thái và bài tập tham chiếu. Thành công trả `201`, thêm một WorkoutSet và tăng phiên bản session lên `"2"`.

Response của thao tác này là hiệp vừa thêm; ETag phản ánh phiên bản session đã thay đổi. Muốn kiểm tra toàn bộ buổi tập và volume, thực hiện bước GET tiếp theo.

**Bước 3 — Đọc lại buổi tập**

```http
GET /api/v1/workout-sessions/{id}
Authorization: Bearer <accessToken>
```

Kỳ vọng có đúng một hiệp và:

```text
totalVolumeKg = 10 × 50 = 500
```

Công thức trong code cộng `reps × weightKg` của các hiệp. Đây là volume tạ; không phải lượng kcal tiêu hao.

Điểm cần chỉ trực tiếp trên màn hình là dữ liệu đã thêm ở request trước xuất hiện trong request GET sau. Backend tính giá trị từ các bản ghi, thay vì frontend tự gán con số 500.

**Bước 4 — Kết thúc buổi tập**

```http
PATCH /api/v1/workout-sessions/{id}
Authorization: Bearer <accessToken>
If-Match: "2"
Content-Type: application/json
```

```json
{
  "endedAt": "2026-12-02T03:00:00Z"
}
```

Kỳ vọng `200`, trạng thái `completed`, ETag chuyển thành `"3"`.

Backend kiểm tra thời điểm kết thúc không trước thời điểm bắt đầu. Bốn request chính cùng thao tác trên một session, đáp ứng yêu cầu có tối thiểu ba thao tác liên quan trong một luồng nghiệp vụ.

Các request trên là mẫu hướng dẫn; kết quả demo phải được quan sát trên backend đang chạy.


## Tuần 13 slide 6 Ca lỗi, quyền sở hữu và bằng chứng kiểm thử

Nguồn: [Slide tuần 13 trang 6](slides/UP-slide-T13.pptx#page=6).

Các mã lỗi trên slide kiểm tra những lớp điều kiện khác nhau:

| HTTP | Cách thử | Ý nghĩa |
|---|---|---|
| `401` | Đọc buổi tập mà không gửi token | Request chưa được xác thực |
| `404` | B dùng token của mình đọc buổi tập của A | Backend bảo vệ quyền sở hữu |
| `412` | Gửi `If-Match` đã cũ | Ngăn cập nhật trên phiên bản không còn đúng |
| `422` | Thêm hiệp với `reps = 0` | Input vi phạm quy tắc |
| `409` | Thêm hiệp khi buổi tập đã completed | Request xung đột trạng thái nghiệp vụ |

Cần phân biệt `422` và `409`.

- `reps = 0` là dữ liệu không hợp lệ.
- Một hiệp 10 lần, 50 kg có thể hợp lệ về dữ liệu, nhưng không được thêm khi buổi tập đã hoàn tất. Khi đó lỗi nằm ở trạng thái tài nguyên.

Thứ tự demo rất quan trọng. Ca `412` và `422` nên thực hiện trong lúc buổi tập còn diễn ra. Ca `409` sau khi completed phải dùng ETag mới nhất; nếu gửi ETag cũ, request có thể bị chặn ở bước kiểm phiên bản trước khi đến bước kiểm trạng thái.

Sau các request lỗi, GET lại để kiểm tra dữ liệu vẫn đúng: không có hiệp thừa và volume không tăng ngoài dự kiến.

**“30 tests pass” nghĩa là gì?**

Đây là số test đã có kết quả trong evidence, không phải số endpoint. Một test có thể thực hiện nhiều request và nhiều assertion.

Các test bao gồm:

- Quyền sở hữu dữ liệu.
- Refresh token bị dùng lại.
- ETag và request ghi đồng thời.
- Rollback khi có lỗi sau khi đã thực hiện INSERT.
- Dữ liệu tồn tại khi tạo lại ứng dụng.
- Migration.
- Snapshot và xử lý dinh dưỡng.

**“Contract: 0 khác biệt” có giới hạn**

Checker đã đối chiếu các trường được liệt kê như operation ID, cấu trúc body, trường bắt buộc, kiểu, nullability và một số parameter/response.

Kết quả này không chứng minh toàn bộ bounds, pattern, validator nghiệp vụ hoặc mọi tình huống lỗi đều đúng. Các phần đó cần kiểm thử runtime.

Bên cạnh đó có test response thành công của cả 29 operation đã triển khai. Điều này vẫn không đồng nghĩa mọi nhánh xử lý của 29 operation đã được bao phủ hoàn toàn.

CI backend và Spectral tại commit được ghi trên slide đã có kết quả pass. Khi báo cáo cần dẫn đúng evidence và commit; không gọi đó là một lần chạy mới trên máy trình chiếu nếu chưa thực hiện.


## Tuần 13 slide 7 Tiến độ, phần còn lại và trách nhiệm

Nguồn: [Slide tuần 13 trang 7](slides/UP-slide-T13.pptx#page=7).

Bảng phân công thể hiện trách nhiệm theo module:

| Thành viên | Phần phụ trách/review | Ưu tiên tiếp theo |
|---|---|---|
| Cảnh | Identity, Planner, transaction | Idempotency và hỗ trợ accept |
| Dũng | Fitness, frontend, ERD | Vòng đời planned và giao diện nghiệp vụ |
| Hiếu | Nutrition, WeekPlan | Import, accept, reject |

Phân công trả lời việc ai chịu trách nhiệm. Bằng chứng đóng góp trả lời việc ai đã thực hiện hoặc review những thay đổi nào. Hai nội dung này cần được báo cáo riêng và chính xác.

Git hiện ghi nhận code backend/frontend tuần 13 qua PR #9 và commit `83727c0` của Dũng. Slide ghi cần bổ sung minh chứng review hoặc commit riêng của Cảnh và Hiếu; không tự coi tên trong bảng phân công là bằng chứng hoàn thành.

Phần còn lại của UC5 gồm:

**Import:** nhận kết quả từ bên ngoài và kiểm tra cấu trúc, loại mục, thời gian, quyền sở hữu và các ID tham chiếu.

**Accept:** chuyển các mục được chấp nhận thành dữ liệu nghiệp vụ phù hợp. Buổi tập hoặc bữa ăn dự kiến phải tiếp tục được phân biệt với kết quả đã thực hiện.

**Reject:** ghi nhận việc từ chối đề xuất theo vòng đời được thống nhất.

**Transaction liên module:** nếu một thao tác accept tạo dữ liệu ở nhiều module rồi một phần thất bại, phải rollback toàn bộ phần liên quan.

**Idempotency:** gửi lại cùng một thao tác đã xử lý không tạo thêm dữ liệu trùng. Điều này cần được thiết kế và kiểm thử, đặc biệt khi client timeout sau khi server đã ghi thành công.

ADR-001 vẫn cần review các thay đổi như `201`, schema typed và lifecycle. Có code trong nhánh đã merge không tự chứng minh mọi quyết định thiết kế đã được nhóm hoặc giảng viên phê duyệt.

Khi kết thúc phần trình bày, nêu đủ bốn nội dung thầy yêu cầu: **đã làm được gì, chưa xong gì, cần hỗ trợ quyết định nào và tuần tới ai chịu trách nhiệm làm phần nào**. Phần demo trực tiếp ở trang 5–6 là bằng chứng trung tâm cho kết quả triển khai tuần 13.
