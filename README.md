# UP

UP là API và web app quản lý cá nhân (công việc, tập luyện, dinh dưỡng, kịch bản tuần do AI đề xuất). Dự án nhóm môn Kiến trúc hướng dịch vụ (SOA). Hướng kỹ thuật: FastAPI, PostgreSQL, BYOAI (Bring Your Own AI), thiết kế hợp đồng OpenAPI trước.

Course Core hiện có **32 operation được triển khai**, gồm WeekPlan mock/BYOAI export-import, accept toàn bộ/từng phần và reject. Xem [báo cáo nghiệm thu Core](reports/report-core.md), [kịch bản demo](reports/demo-core.txt), [Postman WeekPlan](reports/UP-core.postman_collection.json) và [bản bàn giao](reports/release-core.md). Bản chạy hiện tại dùng FastAPI, PostgreSQL và frontend trong `frontend/`.

**Mốc G01 ngày 13/12/2026:** thêm `GET /api/v1/timeline` và lịch tổng hợp trong Công việc & lịch: **33 API tại mốc G01** (32 Core + 1 Timeline). Có nhóm trùng giờ, timezone/DST, coverage chưa đủ, giới hạn 7 ngày/500 khối; không tự điều chỉnh lịch. Xem [báo cáo tuần 15](reports/report-T15.md), [quickstart consumer](api/quickstart.md) và [kiểm chứng Quality](reports/quality-T15.md). Đây là snapshot lịch sử trước phần mở rộng bên dưới.

**Tiếp nối UX 13/12/2026:** candidate `1.4.0-ux` có **42 API**. Có sửa/xóa Event, hiệp và nhật ký bữa ăn; danh sách kế hoạch; khôi phục/gia hạn phiên; lịch ngày ở đầu trang và thao tác Task nhanh. Xem [phạm vi, cách dùng và kiểm chứng](reports/ux-foundation.md). Đây là mốc nền tảng trước phần mở rộng bên dưới.

**Bản tiếp nối Connected + Rescue:** candidate `1.6.0-rescue`, **62 API**. Có routine/bữa mẫu riêng (tạo/sửa/xóa/lên lịch), dùng lại kết quả, thực phẩm riêng, tổng ăn theo ngày, kế hoạch 7 ngày với form chỉnh từng mục, và Rescue có xem trước/xác nhận. [Cách dùng, giới hạn và kiểm chứng mới](reports/connected-rescue.md). Migration đến **0005**; các PR trước vẫn cần review trước khi merge/release.

**Hoàn thiện giao diện hằng ngày:** mở app lần đầu có hướng dẫn 5 bước với animation, mở lại qua **Hướng dẫn**. Hôm nay có thao tác nhanh; form ít trường hơn, tìm bài/món ngay nơi nhập, kế hoạch hiện tên và số lượng thay JSON. Nguồn chuyển vào **Thông tin ứng dụng**; dữ liệu minh họa vẫn có nhãn. Xem [bàn giao giao diện và kiểm chứng](reports/everyday-experience.md).

Phần code vận hành có thêm [backup/restore, logging và kiểm tra tải ngắn](backend/OPERATIONS.md). [Catalog tham khảo CoFID](backend/data/README.md) bổ sung 24 thực phẩm có đơn vị/cách chế biến rõ ràng; fixture cũ giữ nguyên để tương thích.

**Tích hợp AI local:** candidate `1.7.0-ai`, **70 API**, schema vẫn 0005. Kết nối ChatGPT riêng từ **Kế hoạch tuần**, nhập yêu cầu tiếng Việt, xem bản nháp rồi xác nhận. Đăng nhập UP và kết nối AI tách biệt; thao tác thủ công vẫn dùng được. Có MCP local ba tool chỉ đọc/tạo đề xuất. Xem [cách dùng, điều kiện tài khoản và kiểm chứng](backend/AI.md). Kiểm thử dùng provider giả lập giao thức; đăng nhập và inference tài khoản thật cần người dùng nghiệm thu riêng.

## Chạy Course Core với Docker Compose

Cần Docker Desktop đang chạy và Python 3 để tạo cấu hình local. Chạy từ thư mục gốc repository.

```sh
python3 - <<'PYENV' && docker compose up --build -d
from pathlib import Path
import os
import secrets

template = Path('.env.example').read_text()
config = template.replace('UP_DB_PASSWORD=\n', f'UP_DB_PASSWORD={secrets.token_hex(18)}\n')
config = config.replace('UP_JWT_SECRET=\n', f'UP_JWT_SECRET={secrets.token_hex(32)}\n')
os.umask(0o077)
try:
    with Path('.env').open('x') as target:
        target.write(config)
except FileExistsError:
    print('Dùng cấu hình .env hiện có.')
PYENV
```

Lần đầu, lệnh tạo `.env` với mật khẩu database và khóa JWT ngẫu nhiên. Các lần chạy sau dùng lại cấu hình đó.

- Web app tại <http://127.0.0.1:8000/>.
- Swagger của API thật tại <http://127.0.0.1:8000/docs>.
- Health/readiness tại `/healthz` và `/ready`.
- Đăng ký tài khoản rồi đăng nhập. Seed chỉ tạo thư viện bài tập/thực phẩm mẫu. Access token giữ trong memory của tab; refresh cookie HttpOnly khôi phục phiên sau reload. Nếu phiên hết hạn, đăng nhập lại cùng tài khoản để tiếp tục form còn trong tab.

Compose chạy migration đến `head` và seed trước khi mở API. Kiểm tra `/ready` trả `{"status":"ready"}` rồi đăng nhập. PostgreSQL dùng volume `up_data` của project `up-week13`; cổng DB mặc định là localhost 55432. `docker compose stop` giữ dữ liệu. `docker compose logs api` giúp kiểm tra lỗi khởi động. `.env` được Git và Docker build context loại trừ.

Trong Công việc & lịch, chọn ngày ở **Hôm nay và lịch trong ngày** để xem Event, buổi tập và bữa dự kiến cùng nhau. Cảnh báo trùng giờ không tự sửa lịch; khoảng trống chưa chứng minh là giờ rảnh.

Trong Kế hoạch tuần, chế độ mặc định tạo bản nháp đủ 7 ngày từ routine/bữa mẫu bạn chọn; có thể chỉnh từng mục bằng form. Mock một ngày và BYOAI export/import vẫn có trong lựa chọn. Chọn **Thêm tất cả vào lịch** hoặc **Thêm các mục đã chọn** để tạo lịch dự kiến. Với bữa dự kiến đã nhận, chọn **Xem Bữa ăn**, nhập thời điểm và các món thực tế rồi bấm **Lưu bữa ăn** để ghi nhật ký có liên kết.

## Mở trên điện thoại qua Wi-Fi

Điện thoại cần vào Wi-Fi cùng mạng với máy tính (máy tính có thể cắm dây LAN).
App chạy trên máy tính; điện thoại
mở bằng Safari/Chrome, dùng cùng dữ liệu và AI đã cấu hình trên máy chủ.

1. Trong `.env`, thêm hoặc sửa `UP_API_HOST=0.0.0.0`.
2. Từ thư mục repository chạy `docker compose up -d --build --no-deps api`.
3. Trên Windows chạy `ipconfig`, lấy **IPv4 Address** của Wi-Fi hoặc Ethernet đang kết nối
   (ví dụ `192.168.1.10`).
4. Trên điện thoại mở `http://192.168.1.10:8000`, thay địa chỉ bằng IPv4 vừa lấy
   và đăng nhập tài khoản UP. Nếu đổi `UP_API_PORT`, dùng cổng tương ứng.

Giữ máy tính và Docker Desktop chạy khi sử dụng. Nếu không kết nối được, kiểm tra
Windows Firewall có cho phép TCP cổng 8000 trên mạng **Private** và Wi-Fi không
cách ly các thiết bị. Cổng PostgreSQL vẫn chỉ mở tại localhost. Cấu hình này dành
cho Wi-Fi riêng, dùng HTTP; để quay lại chỉ truy cập trên máy tính, đặt
`UP_API_HOST=127.0.0.1` rồi chạy lại lệnh Compose ở trên.

Dùng từ 4G/5G hoặc Wi-Fi khác cần triển khai backend và PostgreSQL lên máy chủ
có HTTPS. Push code lên GitHub chỉ lưu mã nguồn; GitHub Pages không chạy được
backend FastAPI/PostgreSQL của app này. API key vẫn đặt ở máy chủ.

Điện thoại mở **Hôm nay → Theo ca**. Vuốt ngang để xem các ngày, chạm ô trống
để thêm sự kiện hoặc chạm tiêu đề ngày để xem theo giờ. Ca 1 từ 07:00–09:50,
ca 2 từ 10:00–12:30, ca 3 từ 13:20–16:10 và ca 4 từ 16:20–19:00. Các mục
ngoài ca vẫn hiện theo giờ thực tế.

Trong **Kế hoạch tuần**, thử nhập “Học SOA thứ 3 ca 1. Tập gym 3 buổi lúc 18h”.
Chạm mục có dấu ✦ để xem, sửa hoặc bỏ chọn. Chỉ khi xác nhận thì các mục đã chọn
mới vào lịch. Nút **Mở lịch theo ca** đưa bạn đến tuần vừa thêm.

Để xếp lịch quanh giờ học hoặc ca làm, chọn tuần rồi bấm **Thêm ảnh hoặc nhập giờ bận**.
Chọn ảnh có đủ thứ và giờ, che thông tin riêng tư trước khi bấm **Gửi ảnh cho
Gemini để đọc lịch**. Bạn có thể thêm ảnh khác, sửa giờ hoặc nhập tay khi Gemini
bận. Bấm **Dùng giờ bận** rồi chọn **2 buổi chạy** hoặc nhập “Thêm 2 buổi chạy
sáng, mỗi buổi 30 phút”. Bấm **Xếp lịch cho tôi** để tạo bản nháp.
UP tránh giờ học, giờ làm và giờ nghỉ khi xếp các việc bạn yêu cầu. Đặt tên
và loại lịch cho từng khoảng. Các khoảng này được duyệt cùng bản nháp rồi mới
trở thành sự kiện khi bạn xác nhận. Các thiết lập nâng cao nằm trong **Tùy chọn thêm**.
Ở tab **Đã lưu**, bấm **Xóa** trên kế hoạch cần bỏ. Xóa kế hoạch đã lưu giữ
nguyên các hoạt động đã xác nhận trong lịch.
Để dọn lịch thực tế, chọn **Xóa lịch tuần**, chọn tuần rồi **Xem các mục sẽ xóa**.
Xác nhận để xóa sự kiện bắt đầu trong tuần, buổi tập/bữa ăn còn dự kiến. Lịch sử
đã tập, đã ăn và kế hoạch đã lưu được giữ lại.

## Chạy native trên Mac Intel

Trong Finder mở `backend/demo`, nhấp đúp `01-start.command`, đợi `SẴN SÀNG`. Swagger để bấm thử API tại `http://127.0.0.1:8000/docs`. `03-database.command` mở giao diện bảng PostgreSQL tại `http://127.0.0.1:8081/`: chọn `workout_sessions` và `workout_sets`, đối chiếu ID với API. `04-stop.command` dừng dịch vụ và giữ dữ liệu.

`02-demo.command` là walkthrough tùy chọn: mỗi Enter gửi một request HTTP thật và hiện lời giải thích. Sau bước 15, dùng tài khoản A được in trong Terminal để đăng nhập giao diện, mở Tập luyện và xem lại buổi tập 500 kg.

Xem [hướng dẫn native và walkthrough Fitness](backend/demo/README.md). Bộ local dùng database riêng `up_week13_demo`, một API worker, cấu hình và dữ liệu giữ trong `.local-demo/` được Git bỏ qua.

## Kiểm thử Course Core

```sh
python3.13 -m venv .venv-up
.venv-up/bin/pip install -r backend/requirements.lock
export PYTHONPATH=backend
.venv-up/bin/python backend/check_contract.py
```

Bộ kiểm thử dùng database riêng có tên kết thúc bằng `_test`. Với Compose, tạo database test một lần rồi chạy pytest.

```sh
docker compose exec db createdb -U up up_week13_test
set -a
. ./.env
set +a
export UP_TEST_DATABASE_URL="postgresql+psycopg://up:${UP_DB_PASSWORD}@127.0.0.1:${UP_DB_PORT:-55432}/up_week13_test"
.venv-up/bin/pytest backend/tests -q
```

Fixture xóa dữ liệu trong database `_test` trước mỗi test. Không dùng URL database demo hoặc database có dữ liệu cá nhân cho kiểm thử. Bộ test kiểm response của cả 62 API, migration, ownership, ETag, ghi đồng thời, replay, rollback và dữ liệu dinh dưỡng.

### Kiểm thử khi chạy native

Sau khi khởi động bộ demo, chạy tuần tự:

```sh
.venv-up/bin/python backend/run_tests.py --local-demo
PYTHONPATH=backend .venv-up/bin/python backend/check_contract.py
npm exec --yes --package=newman@6.2.1 -- newman run reports/UP-core.postman_collection.json
```

`run_tests.py --local-demo` tạo database riêng `up_core_test`; không chạy test trên `up_week13_demo`. Dependency được pin trong `backend/requirements.lock`; launcher kiểm phiên bản trước khi chạy. Nếu context đã đổi, tạo draft mới; nếu ETag cũ, tải lại plan. Key retry do UI giữ trong memory cho cùng thao tác.

## Cấu trúc repo

```
backend/    FastAPI, Alembic, kiểm thử PostgreSQL, launcher/demo
frontend/   HTML, CSS, JavaScript gọi API thật
api/        OpenAPI (openapi.yaml, paths/, schemas/, components.yaml), Swagger UI
design/     brief, resource model, ERD, kiến trúc, sơ đồ UC5, backlog
reports/    báo cáo tiến độ, bằng chứng (reports/evidence/)
docs/       prototype dữ liệu mẫu trên GitHub Pages
```

## Kiến trúc và phạm vi

`backend/app/identity.py`, `planner.py`, `fitness.py`, `nutrition.py`, `plans.py` là các module nghiệp vụ. `common.py` cung cấp transaction theo request, khóa planning context, ETag và Problem Details. Các module dùng cùng transaction; dependency DB commit sau khi xử lý/serialize thành công và rollback khi có lỗi. Khóa context theo user được lấy trước khóa tài nguyên để các writer cùng một user được tuần tự hóa.

PostgreSQL lưu dữ liệu thật. Mock tạo draft WeekPlan có nhãn minh họa cho thứ Hai; người dùng có thể nhận toàn bộ hoặc từng phần qua luồng xác nhận Core. BYOAI export dùng numeric goals, public catalog và time windows, bỏ tên/email/free-text để giảm dữ liệu xuất. Import/accept/reject đã có trong Core. Timeline đọc lịch qua interface của ba domain dưới context lock; chỉ chọn cột metadata, không tải snapshot/log/set. `reusable.py` quản lý mẫu riêng và snapshot; `rescue.py` phối hợp snapshot → thuật toán thuần `repair.py` → proposal → apply atomic. Tìm kiếm chạy sau khi nhả context lock, sau đó kiểm revision trước khi lưu.

Food seed hiện lấy giá trị từ fixture OpenAPI Tuần 12 và ghi rõ nguồn minh họa; `allergenDataKnown=false`. Exercise seed dùng 24 bản ghi ban đầu từ danh mục đã có trong `docs/data`, UUID ổn định và giấy phép được giữ tại `docs/DATA-SOURCES.md`. Hệ số hoạt động, goal ±300 kcal và quy tắc macro là policy demo cần nhóm review. Giới hạn 1200 kcal trong code là policy tham khảo.

Giới hạn tốc độ 30 request/phút cho login/register/tạo draft/tạo Rescue dùng bộ nhớ của một process. Compose chạy một worker. Trước khi chạy nhiều replica cần thay bằng kho rate-limit dùng chung. Chất lượng bảo mật/hiệu năng toàn hệ thống tiếp tục được kiểm tra theo Tuần 15.

Xem [ADR-002](design/ADR-002-weekplan-confirmation.md) và [sơ đồ Core](design/core-architecture.mmd). Migration 0002 thêm refs/replay, 0003 thêm lịch sử sửa/xóa, 0004 thêm thư viện/snapshot, 0005 thêm RescueProposal. Downgrade có dữ liệu liên quan sẽ bị chặn. Giữ schema và code tương thích hoặc khôi phục backup đã kiểm chứng; không chạy code cũ bỏ qua soft-delete/snapshot.

## Nhóm và phân công

| Thành viên | Sở hữu | Sản phẩm Tuần 12 |
| --- | --- | --- |
| Cảnh | identity, planner, khung OpenAPI, chuẩn chung, CI Spectral | `api/components.yaml`, `api/paths/auth-planner.yaml`, `.spectral.yaml`, `design/brief.md`, bằng chứng Prism |
| Dũng | fitness, frontend, Swagger UI | `api/paths/fitness.yaml`, `design/resource-model.*`, `design/erd.*`, `design/design.md`, `api/index.html` |
| Hiếu | nutrition, week-plans, BYOAI | `api/paths/nutrition-plans.yaml`, `design/architecture.svg`, `design/uc5-sequence.svg`, `reports/report-T12.md` |

Mọi thay đổi vào `main` qua Pull Request, người khác duyệt. Kế hoạch đầy đủ: [plan.md](plan.md). Lộ trình dài hạn: [plan-roadmap.md](plan-roadmap.md). Backlog: [design/backlog.md](design/backlog.md).

## Xem hợp đồng API

Swagger UI cục bộ: xem [api/README.md](api/README.md). Báo cáo Tuần 12: [reports/report-T12.md](reports/report-T12.md).

## Chạy kiểm tra và mock

Hợp đồng OpenAPI nằm ở [api/openapi.yaml](api/openapi.yaml), chia file: `api/paths/` (mỗi người một file), `api/schemas/`, `api/components.yaml`. Kế hoạch và phân công: [plan.md](plan.md).

```sh
# Kiểm tra spec
npx @stoplight/spectral-cli@6.17.1 lint api/openapi.yaml

# Chạy mock server tại http://127.0.0.1:4010 (không có tiền tố /api/v1)
npx @stoplight/prism-cli@5.16.0 mock api/openapi.yaml -p 4010
```

Thử mock: `curl -X POST http://127.0.0.1:4010/auth/login -H 'Content-Type: application/json' -d '{"email":"canh@example.com","password":"mat-khau-dai-12-ky-tu"}'`. Thêm `-H 'Prefer: code=422'` để ép Prism trả ca lỗi.

Bằng chứng mock chạy: [Prism khởi động, liệt kê toàn bộ operation gồm `POST /auth/login`, `POST /week-plans`, `POST /week-plans/{id}:accept`](reports/evidence/prism-mock-start.png).
Kết quả chạy 3 operation demo và ca lỗi 409/422 trên spec của Hiếu: [prism-mock-run.md](reports/evidence/prism-mock-run.md).

## Prototype frontend (`docs/`)

Bản prototype dùng dữ liệu mẫu nằm trong [docs](docs/). Xem [hướng dẫn chạy và kiểm tra](docs/README.md) cùng [nguồn và giấy phép dữ liệu](docs/DATA-SOURCES.md). GitHub Pages: **Settings → Pages → Deploy from a branch**, chọn **main** và **/docs**.

## Tài liệu và bằng chứng lịch sử

- [Slide tuần 12](reports/slides/UP-slide-T12.pdf).
- [Slide tuần 13 PDF](reports/slides/UP-slide-T13.pdf) và [PowerPoint chỉnh sửa](reports/slides/UP-slide-T13.pptx), gồm 7 trang.
- [Giải thích chi tiết đủ 15 slide tuần 12 và tuần 13](reports/giai-thich-slide-T12-T13.md).
- [Lời thuyết trình 7 trang tuần 13](reports/thuyet-trinh-T13.txt) và [đối chiếu hai tuần](reports/slides/UP-T12-T13-comparison.txt).
- [Kịch bản demo](reports/demo-T13.txt) và [Postman collection 15 request](reports/UP-week13.postman_collection.json).
- [Báo cáo tiến độ tuần 13](reports/report-T13.md) và [yêu cầu của giảng viên](reports/requirements/SOA-report-T13.pdf).

Slide và bản giảng phân biệt kết quả thiết kế/mock tuần 12 với backend/database tuần 13. Collection đã chạy trực tiếp trên Mac với PostgreSQL 17.7: 15 request và 26 assertion đạt. [Bộ demo từng bước](backend/demo/README.md) có nút khởi động, nhấn Enter gửi từng request, xem database và dừng dịch vụ; dùng được trên Mac Intel không có Docker.

[Báo cáo Core ngày 06/12](reports/report-core.md) ghi bằng chứng cho checklist C00–C05 và Q01–Q04, gồm [Backend/Docker CI](https://github.com/manhdung1126/UP/actions/runs/47666198122), [OpenAPI CI](https://github.com/manhdung1126/UP/actions/runs/47666198196) và [slide Core](reports/slides/UP-core.pdf). Xem thêm [ADR-001 Tuần 13](design/ADR-001-week13.md) và [bằng chứng demo native Tuần 13](reports/evidence/week13/mac-demo/summary.json).

### Hàng chờ AI trên bản web

Kế hoạch tuần dùng Gemini → Groq → OpenRouter. Đặt `UP_OPENROUTER_API_KEY`
trong `.env`, mặc định model là `openrouter/free`. Chạy lại API bằng Compose sau
khi sửa cấu hình. Key chỉ nằm trên máy chủ.

Khi AI bận, UP lưu yêu cầu vào PostgreSQL và tự thử tối đa 6 lần. Bạn có thể
đóng/tải lại trang rồi mở lại Kế hoạch tuần để xem tiến độ hoặc hủy yêu cầu.
Khi có kết quả, UP mở lịch AI để bạn duyệt. Hết lượt tự động vẫn giữ yêu cầu
và có nút **Thử lại với AI**. Luồng này không tạo lịch từ mẫu.
