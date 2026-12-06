from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports/slides/UP-core.pptx"
prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
INK, GREEN, GRAY, PALE = "173F35", "20845E", "52615C", "EAF3ED"


def text(s, x, y, w, h, content, size=22, color=INK, bold=False):
    shape = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = shape.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = 0
    tf.margin_top = tf.margin_bottom = 0
    for i, line in enumerate(content.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.font.name = "Arial"
        p.font.size = Pt(size)
        p.font.color.rgb = RGBColor.from_string(color)
        p.font.bold = bold
        p.space_after = Pt(10)
    return shape


def box(s, x, y, w, h, label, fill=PALE, size=22):
    shape = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor.from_string(fill)
    shape.line.fill.background()
    text(s, x + .18, y + .20, w - .36, h - .25, label, size=size, bold=True)


def line(s, x1, y1, x2, y2):
    shape = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,
                                  Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    shape.line.color.rgb = RGBColor.from_string(GREEN)
    shape.line.width = Pt(2)


def slide(title, eyebrow):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = RGBColor(255, 255, 255)
    text(s, .65, .35, 12, .3, eyebrow.upper(), 16, GREEN, True)
    text(s, .65, .92, 12, 1.1, title, 36, INK, True)
    text(s, .65, 7.05, 11.5, .3, "UP · Course Core 1.2.0 · 06/12/2026", 16, GRAY)
    text(s, 12, 7.05, .6, .3, f"{len(prs.slides):02}", 16, GRAY)
    return s


s = slide("", "SOA GROUP PROJECT / BẢN BÀN GIAO")
text(s, .65, 1.35, 10.9, 1.95, "WeekPlan từ đề xuất\ntới lịch được xác nhận", 50, bold=True)
text(s, .7, 3.65, 4, 1.15, "32 API", 64, GREEN, True)
text(s, 5.15, 3.9, 7.25, 1.15, "Công việc · Tập luyện · Dinh dưỡng\nFastAPI + PostgreSQL thật", 24)
text(s, .7, 5.65, 11.8, .85,
     "Đủ luồng Core: import → xem trước → nhận toàn bộ/từng phần → reject.\nCó kiểm thử, bằng chứng lưu dữ liệu và tài liệu chạy lại.", 22, GRAY)

s = slide("Hoàn thiện phần còn thiếu của Tuần 13", "01 / THAY ĐỔI")
text(s, .7, 2.35, 5.5, .5, "Điểm xuất phát", 26, bold=True)
text(s, .7, 3.1, 5.5, 2.5,
     "29 API runtime.\nWeekPlan tạo và đọc draft.\nCó xuất prompt cho BYOAI.", 24, GRAY)
text(s, 6.85, 2.35, 5.7, .5, "Core hiện tại", 26, GREEN, True)
text(s, 6.85, 3.1, 5.7, 2.7,
     "32 API runtime.\nThêm import, accept và reject.\nUI chọn mục và mở lại\ntài nguyên đã lưu.", 24)
text(s, .7, 6.1, 11.9, .55,
     "Mock là fixture minh họa thứ Hai; chưa phải bộ tối ưu kế hoạch cả tuần.", 20, GRAY)

s = slide("Domain giữ luật; Orchestrator phối hợp", "02 / KIẾN TRÚC")
# Connectors precede nodes, so no edges cross text or opaque shapes.
line(s, 6.66, 2.7, 6.66, 3.22)
line(s, 6.66, 4.12, 6.66, 4.35)
line(s, 2.05, 4.35, 11.3, 4.35)
for x in [2.05, 5.13, 8.21, 11.3]:
    line(s, x, 4.35, x, 4.55)
line(s, 2.05, 5.43, 11.3, 5.43)
for x in [2.05, 5.13, 8.21, 11.3]:
    line(s, x, 5.25, x, 5.7)
box(s, 3.4, 2.05, 6.53, .66, "Web / Swagger → REST API v1", size=22)
box(s, 3.4, 3.22, 6.53, .9, "WeekPlan Orchestrator", fill="D6EBDC", size=24)
for x, label in [(0.7, "Identity"), (3.78, "Planner"), (6.86, "Fitness"), (9.94, "Nutrition")]:
    box(s, x, 4.55, 2.7, .72, label, size=22)
box(s, .7, 5.7, 11.94, .7, "PostgreSQL · 16 bảng · shared session / Unit of Work", size=22)
text(s, .7, 6.52, 11.9, .35,
     "Modular monolith · Service interface giữa domain · UTC + timezone của user", 18, GRAY)

s = slide("Xác nhận tạo dữ liệu dự kiến có tham chiếu", "03 / LIFECYCLE")
text(s, .7, 2.15, 12, .65, "BYOAI export → awaiting-input → import JSON → draft", 25, GREEN, True)
rows = [
    ("Accept một phần", "Chỉ tạo mục đã chọn; có thể nhận tiếp phần còn lại."),
    ("Accept toàn bộ", "Task mới → Task + Event; Task cũ → Event liên kết."),
    ("Workout / meal", "Lưu planned; không tự sinh set tập hay nhật ký ăn thực tế."),
    ("Reject", "Đóng phần chưa nhận; giữ tài nguyên đã được tạo trước đó."),
]
for i, (label, detail) in enumerate(rows):
    y = 3.14 + i * .79
    text(s, .7, y, 3.2, .55, label, 24, bold=True)
    text(s, 4.08, y, 8.48, .68, detail, 21, GRAY)
text(s, .7, 6.55, 12, .35, "createdResources cho phép mở và kiểm từng tài nguyên sau xác nhận.", 18, GREEN)

s = slide("Bốn lớp bảo vệ khi xác nhận", "04 / TÍNH NHẤT QUÁN")
rows = [
    ("01", "ETag + If-Match", "Phát hiện phiên bản đã đổi;\nngăn ghi đè dữ liệu."),
    ("02", "Context revision", "Phát hiện dữ liệu nguồn đổi\nsau thời điểm tạo draft."),
    ("03", "Idempotency-Key", "Retry trả kết quả cũ;\nkhông tạo trùng tài nguyên."),
    ("04", "Transaction ACID", "Dữ liệu, refs và replay\ncùng commit với version/revision."),
]
for i, (num, label, detail) in enumerate(rows):
    y = 2.25 + i * 1.02
    text(s, .7, y, .65, .6, num, 26, GREEN, True)
    text(s, 1.65, y, 4.2, .6, label, 25, bold=True)
    text(s, 6.1, y, 6.5, .85, detail, 22, GRAY)
text(s, .7, 6.58, 12, .35, "Khóa context trước resource; không gọi AI/network khi đang giữ lock.", 18, GREEN)

s = slide("Kiểm chứng bằng nhiều lớp độc lập", "05 / BẰNG CHỨNG")
checks = [
    ("67", "pytest PostgreSQL pass", "Ownership, race, rollback, migration và lifecycle."),
    ("32/32", "Contract runtime", "Không có difference trong phạm vi checker."),
    ("12 nhóm", "Browser desktop + mobile", "104 API request · mobile 390px.\nCó retry khi mất phản hồi."),
    ("8 URI", "Dữ liệu qua restart local", "Fresh login; cùng JSON hash; giữ demo có sẵn."),
]
for i, (number, title, detail) in enumerate(checks):
    x, y = (.7 if i % 2 == 0 else 6.9), (2.15 if i < 2 else 4.2)
    text(s, x, y, 5.6, .7, number, 38, GREEN, True)
    text(s, x, y + .77, 5.6, .45, title, 24, bold=True)
    text(s, x, y + 1.32, 5.65, .7, detail, 19, GRAY)
text(s, .7, 6.59, 12, .35,
     "Newman: Core 12/22 + Fitness 15/26 · Prism: 21 mock riêng · Dependency audit: 0 reported", 16, GRAY)

s = slide("Đo ngắn trên Mac Intel: không có lỗi", "06 / HIỆU NĂNG LOCAL")
text(s, .7, 2.03, 12, .6,
     "1 client · 1 worker · 5 giây/case · 1 lần · 10 mẫu/case · ưu tiên thấp", 22, GRAY)
for x, w, label in [(0.7, 6.9, "Endpoint"), (8, 2.1, "p50 (ms)"), (10.65, 2, "p95 (ms)")]:
    text(s, x, 2.95, w, .5, label, 22, GREEN, True)
for i, row in enumerate([
    ("GET tasks", "18.68", "141.19"),
    ("GET week-plan", "22.00", "509.85"),
    ("POST week-plan", "49.30", "245.91"),
]):
    y = 3.75 + i * .7
    for x, w, value in zip([.7, 8, 10.65], [6.9, 2.1, 2], row):
        text(s, x, y, w, .6, value, 24)
text(s, .7, 6.08, 12, .7,
     "Khoảng 2 request/giây, gồm pacing 0.5 giây. Mẫu ngắn và có pacing;\nkhông suy ra tải bão hòa, năng lực production hoặc cải thiện trước/sau.", 20, GRAY)

s = slide("Bản giao có tài liệu và cách kiểm tra lại", "07 / HANDOFF")
text(s, .7, 2.17, 11.9, .5, "Chạy demo", 26, GREEN, True)
text(s, .7, 2.87, 11.9, .65,
     "backend/demo/01-start.command → localhost:8000 · Swagger: /docs", 22)
text(s, .7, 3.79, 11.9, .5, "Tái hiện và review", 26, GREEN, True)
text(s, .7, 4.47, 11.9, 1.4,
     "Lock dependency · migration có guard · test dùng DB riêng.\nDocker CI: build từ source, confirm/replay và kiểm dữ liệu qua restart.\nADR-002, báo cáo, collection và evidence nằm trong repository.", 22)
text(s, .7, 6.15, 11.9, .65,
     "Nhóm/giảng viên duyệt trước release/tag. Timeline/Rescue, MCP/provider\nvà các extension tiếp tục nằm ngoài phạm vi Course Core.", 19, GRAY)

for s in prs.slides:
    for sh in s.shapes:
        assert sh.left >= 0 and sh.top >= 0
        assert sh.left + sh.width <= prs.slide_width + 10
        assert sh.top + sh.height <= prs.slide_height + 10
prs.core_properties.title = "UP Course Core — Báo cáo bàn giao"
prs.core_properties.subject = "32 REST APIs, WeekPlan confirmation and validation evidence"
prs.core_properties.author = "UP project"
OUT.parent.mkdir(parents=True, exist_ok=True)
prs.save(OUT)
print(f"Saved {OUT.name}: {len(prs.slides)} editable slides")
