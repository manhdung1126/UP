# UP Báo cáo hoàn thiện checklist bắt buộc

Bản ghi kiểm chứng ngày **06/12/2026** cho **1.2.0-core**. Môi trường đo local dùng Mac Intel, macOS 12.7.4, Python 3.13.12, PostgreSQL 17.7 và một API worker.

Bản bàn giao ghi kết quả kỹ thuật của **C00–C05, Q01–Q04**, gồm tám slide PowerPoint/PDF. Tại mốc này, Course Core có **32/32 API runtime**, gồm WeekPlan import, accept toàn bộ/từng phần và reject. UI cho phép xem trước và xác nhận; retry không tạo trùng; dữ liệu kế hoạch được giữ sau restart. Ngoài kiểm thử trên Mac, GitHub Actions đã cài dependency từ lock trên runner Linux mới, chạy PostgreSQL tests và build/kiểm Docker Compose thực. Bản bàn giao và các bước review/phát hành ở [release-core.md](release-core.md); phê duyệt của nhóm/giảng viên vẫn cần người có thẩm quyền thực hiện.

## Kết quả theo checklist

| Gói | Kết quả |
| --- | --- |
| C00 | Rà bộ launcher/demo/collection; giữ dữ liệu và cấu hình local; loại .DS_Store khỏi Git và .local-demo/.venv-up khỏi Docker context. Bản bàn giao nằm trên nhánh `codex/core-delivery`. Reviewer và đóng góp cá nhân cần bằng chứng xác nhận thực tế. |
| C01 | Planner/Fitness/Nutrition cung cấp interface đọc context và tạo tài nguyên nghiệp vụ; WeekPlan phối hợp trên cùng session và context lock. |
| C02 | Migration 0002 thêm IdempotencyRecord và createdResources trên item. Replay đúng body + If-Match trả lại kết quả cũ; key khác fingerprint bị chặn. Migration chặn downgrade làm mất dữ liệu đã confirm. |
| C03 | Import typed JSON vào awaiting-input; kiểm schema, giới hạn, tham chiếu, owner, thời gian, context và ràng buộc. Lỗi không để lại draft dở. |
| C04 | Accept full/partial tạo đúng Task/Event, planned workout/meal, lưu refs/version/revision/replay cùng transaction. Reject giữ phần đã nhận. Fault sau replay INSERT rollback toàn bộ; hai confirm được kiểm trên PostgreSQL. |
| C05 | UI import/preview/chọn/confirm/reject, link tài nguyên, planned workout start/complete, loading/error/stale và retry mất phản hồi. Có collection và kịch bản demo Core riêng. |
| Q01 | Regression PostgreSQL, response validation đủ 32 operation, contract checker, Spectral/Redocly/Prism và browser desktop/mobile. |
| Q02 | Kiểm ownership A/B, JWT claims/replay, input/mass assignment, body streaming limit, cache/CORS và redaction. Nâng PyJWT/pytest, khóa dependency và quét lại advisory. |
| Q03 | Ba ca HTTP chạy tuần tự, mỗi ca 5 giây, một client và một worker, ưu tiên thấp; số liệu và giới hạn riêng bên dưới. |
| Q04 kỹ thuật | ADR-002, sơ đồ Core, compatibility/rollback scenario v1→v2, quickstart, demo, báo cáo, release candidate và tám slide PPTX/PDF đã có. Docker Compose được build từ source trên runner Linux, confirm/replay và restart/persistence pass. Duyệt nhóm/giảng viên và phát hành tag là gate riêng bên dưới. |

## Kiến trúc và hành vi mới

Core tiếp tục là FastAPI modular monolith dùng một Unit of Work PostgreSQL. Planner sở hữu Task/Event, Fitness sở hữu WorkoutSession/Set, Nutrition sở hữu PlannedMeal/MealLog. Orchestrator gọi service của domain thay vì tự ghi model các module khác. Migration 0002 nâng mô hình triển khai từ 15 lên **16 bảng**. Xem [ADR-002](../design/ADR-002-weekplan-confirmation.md) và [sơ đồ Core](../design/core-architecture.mmd); hình Tuần 13 giữ nguyên để đối chiếu lịch sử.

Import chỉ lưu draft. Accept khóa context trước plan, kiểm version/revision và tổ hợp được chọn rồi tạo tài nguyên dự kiến. Không tạo WorkoutSet hoặc MealLog giả. Partial accept cập nhật revision của chính plan để nhận tiếp; writer bên ngoài làm draft stale. Reject đóng phần chưa nhận và giữ refs từ phần đã nhận. Exact retry qua authentication/ownership trả replay trước stale check; record giữ tối thiểu 24 giờ và chưa có purge tự động.

Kiểm thử trên Mac phát hiện khác biệt offset thời gian sau khi đọc lại từ PostgreSQL. Kết nối ứng dụng nay đặt UTC rõ ràng và export chuẩn hóa UTC; ngày/tuần vẫn kiểm theo timezone IANA của user. Dữ liệu giữ cùng JSON qua restart.

Body JSON tối đa 256 KiB, kể cả streamed body; import/selected IDs tối đa 200 item, workout tối đa 50 exercise và meal tối đa 30 portion. If-Match thiếu/cũ trả 428/412; key thiếu/sai định dạng trả 400; key đổi fingerprint trả 422; stale context/state trả 409. Bản nháp mock vẫn là fixture minh họa thứ Hai, không được báo là tối ưu đủ mục tiêu cả tuần.

## Kết quả kiểm chứng

| Kiểm tra | Kết quả và evidence |
| --- | --- |
| pytest PostgreSQL | **67 pass**, 1 warning TestClient/httpx, 53.59 giây. [pytest.txt](evidence/core/pytest.txt) |
| Migration và bảo toàn dữ liệu | Chạy riêng test migration sau khi bổ sung guard: **1 pass**, 2.09 giây. Up/down/up, schema diff, giữ Task khi qua 0002, từ chối downgrade có replay. Đây là cùng test được chạy lại, không cộng thành 68 test. [migrations.txt](evidence/core/migrations.txt) |
| Contract runtime | **32 contract / 32 runtime / 0 planned / 0 difference** trong phạm vi checker. [contract.txt](evidence/core/contract.txt) |
| Spectral | Không có kết quả mức error. [spectral.txt](evidence/core/spectral.txt) |
| Redocly | Bundle thành công; lint không có error, còn hai warning metadata license/localhost. [redocly-lint.txt](evidence/core/redocly-lint.txt) |
| Prism | **21/21** ca Fitness mock pass; tách khỏi bằng chứng PostgreSQL. [prism.txt](evidence/core/prism.txt) |
| Newman Core | **12 request / 22 assertion / 0 failure**. [newman-core.txt](evidence/core/newman-core.txt) |
| Newman Fitness | **15 request / 26 assertion / 0 failure** trên runtime hiện tại. [newman-fitness.txt](evidence/core/newman-fitness.txt) |
| Browser | **12 nhóm kiểm tra, 104 API request**, desktop 1440px và mobile 390px. Có lost-response retry cùng key, partial/reject, stale 412, planned workout, reload/login lại. [UI report](evidence/core/ui/report.json), [desktop](evidence/core/ui/06b-weekplan-accepted-desktop.png), [mobile](evidence/core/ui/07-mobile-weekplan.png) |
| Restart database và API | Login mới, GET lại **8 URI tài nguyên**, JSON hash không đổi. Demo Fitness có sẵn và toàn bộ baseline counts được giữ. [persistence.json](evidence/core/persistence.json) |
| Runner Linux mới và Docker Compose | **67 pass**, 1 warning, 26.49 giây trên CI; build image từ source, migrate/seed, đăng ký/login, accept/replay qua HTTP. Stop/start cả API và PostgreSQL: **5 URI cùng JSON hash** sau login mới. [Backend CI](https://github.com/manhdung1126/UP/actions/runs/47666198122), [evidence](evidence/core/cloud-ci.json) |
| OpenAPI CI | Spectral và bundle regeneration/diff pass. [Lint OpenAPI](https://github.com/manhdung1126/UP/actions/runs/47666198196) |
| Slide bàn giao | Tám trang editable PPTX; render chính file PPTX bằng LibreOffice trên runner Linux, xuất PDF và kiểm layout từng trang. [PowerPoint](slides/UP-core.pptx), [PDF](slides/UP-core.pdf), [render/QA](evidence/core/slides-render.json) |
| Dependency audit | Từ 34 advisory entries ở 3 package (có alias/trùng, không phải 34 CVE riêng) xuống **0 advisory được báo** cho môi trường đã quét. [before summary](evidence/core/dependencies-before.json), [current audit](evidence/core/dependencies.json), [pip check](evidence/core/pip-check.txt) |
| Cú pháp và diff | Ruff phạm vi E9/F/I, node --check frontend/browser scripts, zsh -n launchers và git diff --check đạt. [Python lint](evidence/core/lint-python.txt) |

Một test selection từng nhận 401 trong lượt chạy trung gian với dependency cũ; chạy riêng nhóm đó sau nâng dependency và toàn bộ lượt cuối đều pass. Các lượt lỗi trung gian không được cộng vào kết quả pass cuối. Warning TestClient/httpx là deprecation từ thư viện, chưa ảnh hưởng assertion.

Checker không phải chứng minh schema equivalence đầy đủ: numeric/string bounds, pattern và validator nghiệp vụ còn cần runtime tests. Các ca input, ownership, state, concurrency và rollback ở pytest bổ sung bằng chứng này. Browser có console error dự kiến từ empty profile 404, request accept cố ý bị abort và stale 412; harness kiểm không có error ngoài những ca đó.

## Dependency đã cập nhật

PyJWT được pin **2.15.1**, pytest **9.0.3**; pip của venv và build/CI được pin **26.2**. Lock file giữ cả dependency bắc cầu, launcher kiểm phiên bản trước khi chạy. Tham khảo chính thức: [PyJWT changelog](https://pyjwt.readthedocs.io/en/stable/changelog.html), [pytest 9.0.3](https://pytest.org/en/stable/announce/release-9.0.3.html), [pip 26.2](https://pypi.org/project/pip/26.2/). Kết quả audit là snapshot ngày chạy, không phải bảo đảm không có lỗ hổng về sau.

## Đo HTTP ngắn trên Mac

Protocol: 5 giây/case, một lần, concurrency 1, một worker, nice hiệu dụng 19 (launcher và script đều hạ ưu tiên), pacing 0.5 giây/request, database riêng up_benchmark_test. User mới có 10 Task, catalog 24 Exercise/2 Food. Mỗi ca có 10 mẫu sau warmup. [JSON](evidence/core/benchmark.json), [output](evidence/core/benchmark.txt), [script](../backend/benchmark.py).

| Endpoint | p50 ms | p95 ms | Request/giây gồm pacing | Lỗi |
| --- | ---: | ---: | ---: | ---: |
| GET tasks | 18.68 | 141.19 | 1.96 | 0% |
| GET week-plan | 22.00 | 509.85 | 1.95 | 0% |
| POST week-plan | 49.30 | 245.91 | 1.99 | 0% |

Đây là phép đo HTTP loopback ngắn, có pacing và số mẫu nhỏ; không suy ra tải bão hòa, năng lực production hay p95 ổn định. Không trộn với protocol 60 giây/mức tải trong plan và không tuyên bố cải thiện trước/sau khi chưa làm tối ưu tương ứng.

## Bàn giao và giới hạn còn lại

Mở app tại **http://127.0.0.1:8000/** và Swagger tại **http://127.0.0.1:8000/docs**. Hướng dẫn ở [demo-core.txt](demo-core.txt), [collection Core](UP-core.postman_collection.json), [release-core.md](release-core.md) và README.

Timeline/Rescue, routine/template/preferences/recurrence, MCP và provider thật còn ngoài checklist bắt buộc này. Cấu hình hiện tại là một worker với rate limit trong process; chưa có scoped token cho MCP hay distributed rate limit. Food/catalog và policy dinh dưỡng giữ phạm vi demo.

Nội dung thuyết trình nằm trong [UP-core-outline.txt](slides/UP-core-outline.txt); có [PowerPoint chỉnh sửa](slides/UP-core.pptx) và [PDF dễ mở](slides/UP-core.pdf). Slide được tạo bằng python-pptx và render từ PPTX bằng LibreOffice trên runner Linux. Source tái tạo là [build-core.py](slides/build-core.py), dùng python-pptx 1.0.2 trong môi trường riêng. PDF được render thành ảnh để kiểm đủ tám trang; đây không phải bằng chứng render của Microsoft PowerPoint.

Bằng chứng Docker sử dụng GitHub Actions trên Linux. Backend/OpenAPI CI kiểm commit `c3744d5`; các commit slide/tài liệu sau đó không đổi runtime. Đây là kiểm tra fresh checkout/deploy trên runner, chưa phải nghiệm thu máy đích của giảng viên hoặc chứng nhận ARM64. ADR/phê duyệt nhóm/giảng viên, external review và minh chứng đóng góp từng người vẫn cần xác nhận thực tế. Chưa publish tag hoặc merge vào nhánh chính. Backup/restore trên môi trường triển khai thật cũng cần được kiểm tại nơi triển khai trước release.

## Bổ sung kiểm tra PR #12 trước merge — 08/12/2026

Các số liệu 67 test ở trên thuộc bản ghi ngày 06/12. Sau mốc đó, bốn commit tới `a45387c` sửa xóa Task bằng ETag đang hiển thị, snapshot nhất quán cho WorkoutSession/WeekPlan, giới hạn học qua ngày địa phương/DST và UI ghi bữa thực tế từ bữa dự kiến. [Backend CI của a45387c](https://github.com/manhdung1126/UP/actions/runs/48033150741) đạt **77 test**, một warning, 23.71 giây; Docker giữ năm tài nguyên cùng JSON hash sau restart. Đây là bộ test đã mở rộng, không cộng 67 và 77 thành số ca độc lập.

Review tái hiện một lỗi của bộ browser check: checkout mới không có `.local-demo`, nên ghi state sau các assertion bị `ENOENT` và không xuất report. Đã sửa bằng cách tạo thư mục cha trước khi ghi. Chạy lại trên database riêng `up_pr12_review_20261208_test`, cổng 18012, một worker, ưu tiên thấp: **15 nhóm / 139 API request / exit 0**. Thư mục private mới có quyền 0700, file tài khoản test 0600; thông tin đăng nhập không nằm trong evidence. API tạm đã dừng; demo ban đầu được giữ nguyên.

Backend CI bổ sung chạy browser sau Docker restart với Playwright nằm ngoài checkout; kiểm thư mục state ban đầu chưa tồn tại, xuất report và quyền file 0600. Chỉ screenshot/report đã lọc thông tin được upload, không upload tài khoản test. Kết quả của commit sửa lỗi xem ở [Checks của PR #12](https://github.com/manhdung1126/UP/pull/12/checks); [verification.json](evidence/week14/pr12/verification.json) và [browser.json](evidence/week14/pr12/browser.json) giữ bằng chứng local. Kịch bản demo đã đồng bộ tên nút với UI hiện tại.

Bổ sung này phục vụ review/merge kỹ thuật. Hồ sơ báo cáo T14 1–2 trang, phân công thực tế và diễn tập trình bày trước lớp vẫn cần chốt theo yêu cầu giảng viên; không tự ghi nhận phê duyệt hoặc đóng góp thay thành viên.
