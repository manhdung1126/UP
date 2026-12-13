# Test, security và performance report — 13/12/2026

Đối chiếu [yêu cầu T14](requirements/SOA-report-T14.pdf), [T15](requirements/SOA-report-T15.pdf) và [plan](../plan.md). Phạm vi: 32 API Course Core + G01 Timeline = **33 API**, candidate `1.3.0-timeline`. Nguồn phát triển từ `origin/main` `532103b`; các số đo được chạy trên working tree trước commit triển khai, không phải benchmark của commit baseline nguyên trạng. Manifest và CI ghi mốc nguồn riêng. Không gọi đây là hoàn thành Golden Rescue hay final release.

## Functional, integration và contract

Mac Intel Core i5-5350U theo cấu hình người dùng, 4 logical CPU, macOS 12.7.4 x86_64, Python 3.13.12, PostgreSQL local 17.7, một worker. Tests tuần tự, `nice=10`, DB riêng `up_core_test`; fixture TRUNCATE không chạm `up_week13_demo`.

| Nhóm pytest | Ca test | Nội dung |
| --- | ---: | --- |
| Confirmation | 32 | Import/accept/reject, full/partial, replay, stale, rollback/race |
| Core | 17 | Auth, Task/Event, Fitness, owner/ETag |
| Nutrition | 7 | Snapshot, targets, planned/actual |
| Plans | 7 | Draft, import context, ràng buộc thời gian |
| Security | 5 | Body/input limits, claims, cache/CORS, redact, rate limit |
| Lifecycle | 7 | Adapter consumer, rollback và bảo toàn local launcher |
| Migrations | 1 | Up/down/up, bảo toàn dữ liệu, guard refs/replay |
| Contract responses | 1 | Validate success response của đủ 33 operation |
| Timeline mới | 19 | Ba domain, A/B, DST, interval boundary, coverage, 500/501, query count, PG reader/writer |
| **Tổng hiện tại** | **96** | **Linux CI: 96 passed, 0 failed, 1 warning; 23,67 giây** |

Full-suite local trước fix timezone: **95 pass/0 fail/1 warning, 66,23s** ([log](evidence/week15/pytest.txt)). Sau khi bổ sung regression fallback, chạy chọn lọc toàn file Timeline: **19 pass/0 fail/1 warning, 8,68s** ([log](evidence/week15/pytest-timezone-fix.txt)); đây là lần chạy chồng lấp, không cộng thành 114 test độc lập. [Count theo file](evidence/week15/test-counts.json), [contract](evidence/week15/contract.txt). Full-suite Linux của bản fix `689f584` có **96 pass/0 fail/1 warning trong 23,67s**. 19 ca Timeline là phần thêm vào baseline 77; test response được mở rộng từ 32 lên 33 operation, không cộng thành 33 test riêng. Warning Starlette về httpx TestClient hiện chưa xử lý bằng nâng dependency trong gói này. Chưa đo line/branch coverage; không suy coverage từ số ca test.

Browser Chrome/Playwright: **17 nhóm kiểm, 155 response API quan sát**, desktop 1440 px và mobile 390 px. Có conflict/empty/late-response, Timeline ba domain, retry mất response, stale, logout, tiêu đề 200 ký tự không ngắt và các luồng Core. [Report](evidence/week15/ui/report.json), [desktop](evidence/week15/ui/02b-timeline-conflict-desktop.png), [mobile](evidence/week15/ui/07-mobile-planner.png). Bốn console error có chủ ý: Task stale 412, profile chưa tạo 404, abort accept sau commit, plan stale 412. Không có browser error ngoài allowlist. Count response của page không bao gồm mọi request từ APIRequestContext; không dùng 155 làm tổng mọi HTTP call của kịch bản.

Newman từ JSON Core được giữ lại: **12 request, 22 assertion, 0 failed**, có lỗi 409 mong đợi ([log](evidence/week15/newman-core.txt)). YAML request/definition mới parse được và không chứa JWT lưu sẵn; chưa tuyên bố đã chạy YAML runner riêng.

Native restart cả PostgreSQL + API: 5 resource URI đã lưu và 1 URI Timeline tính lại giữ cùng SHA-256, đăng nhập mới ([trước](evidence/week15/persistence-before.json), [sau](evidence/week15/persistence-after.json)). Không gọi đây là 6 bảng dữ liệu. Lượt Linux đầu đạt 95 pytest và Docker restart nhưng browser thất bại vì image slim thiếu alias `Asia/Saigon`. Đã pin `tzdata==2026.6`, thêm regression tắt system TZPATH và kiểm alias/DST; xem ADR-003. Docker/fresh checkout được CI chạy lại trên bản fix; **đã đạt**: 96 pytest, Docker restart và 17 nhóm browser ([CI backend](https://github.com/manhdung1126/UP/actions/runs/49094856308), [OpenAPI CI](https://github.com/manhdung1126/UP/actions/runs/49094856262), [summary](evidence/week15/cloud-ci.json)); source `689f584`. Metadata/source fingerprint trong [manifest](evidence/week15/verification.json). Bundle tái tạo bằng Redocly 1.34.5 trùng byte với file commit; Spectral 6.17.1 không có error. Ruff dùng cấu hình immutable call cho `fastapi.Query`; pip check không có dependency bị vỡ.

[Response HTTP thật đã loại token](evidence/week15/timeline-http.json) gồm Timeline timezone Asia/Saigon 200, thiếu auth 401 và khoảng >7 ngày 422.

## Security review

| Mặt kiểm | Bằng chứng thực thi | Giới hạn/khuyến nghị |
| --- | --- | --- |
| Authentication | Claims issuer/audience/expiry, refresh reuse/revocation; 401 | Token scoped cho MCP chưa có; không mở MCP |
| Authorization/BOLA | Private resource A/B, Timeline B không thấy lịch A | Không dùng userId client cho owner filter |
| Input | 256 KiB, JSON/schema, nonfinite, range/timezone, 500/501 | Không có pentest ngoài nhóm |
| Consistency | Lock order, version/context, replay, PG race/rollback | Timeline giữ context lock; cần đo contention trước tăng tải |
| Sensitive data | Test log không chứa secret/prompt; no-store; private state ngoài Git | Request logger cần INFO + handler khi vận hành; đừng upload state |
| Rate limit/CORS | Giới hạn tạo draft và auth, 429/Retry-After; không wildcard CORS | In-memory một worker; cần shared limiter trước nhiều replica |
| Dependency | pip-audit: 36 dependency đã pin, 0 known vulnerability tại lần chạy; `dependencies.json` | Audit là snapshot dữ liệu advisory tại thời điểm chạy, không chứng minh hệ thống không có lỗi |

Để demo bảo mật ngắn, dùng `backend/run_tests.py --local-demo backend/tests/test_core.py::test_cross_user_private_resources backend/tests/test_security.py -q`. Timeline A/B/range/reader-write ở `backend/tests/test_timeline.py`. Không cần key/provider thật; test không gửi prompt ra ngoài.

## Performance — ca ngắn và một cải tiến cụ thể

Vấn đề: lấy ORM entity toàn bộ để dựng Timeline tải cả WorkoutSession.planned_content/PlannedMeal.snapshot không dùng. Đổi sang SQL projection metadata; query có LIMIT và không N+1. Test ghi nhận 7 SELECT ở cả 0 và 30 Event, đồng thời kiểm không chọn snapshot/note. Thuật toán nhóm overlap O(n log n), output O(n) thay vì danh sách mọi cặp O(n²).

Hai ca HTTP loopback trước khi bổ sung dependency tzdata (service projection không đổi) nối tiếp: mỗi ca 5 giây, 1 lần, 1 client, 1 worker, nice 10, pacing 0,5 giây, warmup một request, **10 mẫu/ca**. Cùng fixture mỗi user: 10 Task, 40 Event, 1 planned workout có snapshot tổng hợp 128 KiB; catalog 24 Exercise/2 Food. Snapshot lớn là fixture nội bộ có chủ ý, không phải phân bố dữ liệu người dùng đã đo. DB benchmark riêng, mỗi lượt user mới; DB giữ các user fixture trước đó nên tổng số hàng toàn DB không cố định.

| Read implementation | p50 ms | p95 ms | Request/s gồm pacing | HTTP lỗi |
| --- | ---: | ---: | ---: | ---: |
| Toàn bộ ORM row | 30,70 | 140,49 | 1,99 | 0/10 |
| Chỉ metadata | 27,39 | 34,90 | 1,99 | 0/10 |

[JSON trước](evidence/week15/timeline-before.json), [sau](evidence/week15/timeline-after.json), [diff tái hiện tối ưu](evidence/week15/timeline-projection.diff). Quan sát p95 thấp hơn trong ca sau; 10 mẫu làm p95 nearest-rank chính là mẫu lớn nhất. Không quy mức chênh toàn bộ cho projection hoặc suy ra speedup ổn định: noise/caching/DB tăng hàng đều chưa kiểm soát đủ. Cải tiến chắc chắn từ code/test là bỏ các cột JSON không cần và giữ số query cố định. Đây là short smoke performance, chưa phải saturation/load test nhiều user hay SLO production.

```sh
# Khoảng 10 giây gồm setup, một case. Không tự chạy benchmark dài.
.venv-up/bin/python backend/benchmark.py --only timeline --seconds 5 \
  --output .local-demo/timeline-benchmark.json
```

Muốn tái hiện full-row baseline, dùng checkout/worktree thử riêng và reverse `timeline-projection.diff` với `git apply -R --unidiff-zero`; chạy cùng lệnh, pin môi trường/dataset và giữ kết quả tách biệt. Không áp reverse patch lên nhánh bàn giao đang dùng. Benchmark dài/nhiều user chuyển máy phù hợp, ước lượng thời gian trước khi chạy.

## Lifecycle, DX và các gate còn lại

[Lifecycle](lifecycle-T15.md) ghi Event v1→v2/timeRange, compatibility/deprecation notice và rollback; v2 chưa public. [Quickstart](../api/quickstart.md) có auth→confirm→read→Timeline, lỗi/cách retry và client độc lập gọi REST. `ADR-003` giải thích read model/service composition và trade-off lock.

Còn mở: nhóm/giảng viên duyệt scope/ADR; đóng góp từng người bằng commit/review thật; backup/restore ở máy bàn giao; SLO/pilot/kiểm tải lớn hơn; final tag. G02–G05, extension và MCP/provider chưa làm. [Nội dung 10 slide T15](slides/UP-T15-outline.txt) đã soạn; chưa xuất PPTX/PDF vì runtime thiếu `@oai/artifact-tool`, không thay slide Core cũ bằng file chưa kiểm chứng.
