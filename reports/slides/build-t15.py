"""Build the concise 11-slide Week 15 Defense deck (UP-slide-T15.pptx)."""

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports/slides/UP-slide-T15.pptx"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)

BG = "FFFFFF"
INK = "132A23"
GREEN = "167956"
GREEN_DARK = "0F593F"
GREEN_SOFT = "E8F4EE"
GREEN_MID = "CBE6D8"
SLATE = "4B5E57"
MUTED = "6E7F79"
BORDER = "D5E0DB"
SURFACE = "F6F9F7"
AMBER_BG = "FEF6E7"
AMBER_INK = "8A5300"
RED_SOFT = "FDECEC"
RED_INK = "9B2226"
FONT = "DejaVu Sans"


def rgb(hex_str):
    return RGBColor.from_string(hex_str)


def add_rect(s, x, y, w, h, fill=SURFACE, border=None, border_pt=1.0, rounded=False):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = s.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(fill)
    if border:
        shape.line.color.rgb = rgb(border)
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()
    if rounded and len(shape.adjustments) > 0:
        shape.adjustments[0] = 0.08
    return shape


def add_line(s, x1, y1, x2, y2, color=BORDER, width=1.5):
    conn = s.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2)
    )
    conn.line.color.rgb = rgb(color)
    conn.line.width = Pt(width)
    return conn


def add_text(
    s,
    x,
    y,
    w,
    h,
    content,
    size=16,
    color=INK,
    bold=False,
    align=PP_ALIGN.LEFT,
    space_after=6,
    valign=MSO_ANCHOR.TOP,
):
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = tf.margin_right = 0
    tf.margin_top = tf.margin_bottom = 0
    for i, line in enumerate(content.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.alignment = align
        p.font.name = FONT
        p.font.size = Pt(size)
        p.font.color.rgb = rgb(color)
        p.font.bold = bold
        p.space_after = Pt(space_after)
    return box


def add_bullets(s, x, y, w, h, items, size=13, color=SLATE, space_after=9):
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = 0
    tf.margin_top = tf.margin_bottom = 0
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.text = "- " + item
        p.font.name = FONT
        p.font.size = Pt(size)
        p.font.color.rgb = rgb(color)
    return box


def add_table(s, x, y, w, h, headers, rows, col_widths=None, font_size=12.5):
    tbl_shape = s.shapes.add_table(
        len(rows) + 1, len(headers), Inches(x), Inches(y), Inches(w), Inches(h)
    )
    tbl = tbl_shape.table
    if col_widths:
        for idx, cw in enumerate(col_widths):
            tbl.columns[idx].width = Inches(cw)
    for c_idx, head in enumerate(headers):
        cell = tbl.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = rgb(INK)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.text = head
        p.font.name = FONT
        p.font.size = Pt(font_size)
        p.font.bold = True
        p.font.color.rgb = rgb("FFFFFF")
    for r_idx, row in enumerate(rows):
        bg = "FFFFFF" if r_idx % 2 == 0 else SURFACE
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx + 1, c_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = rgb(bg)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.text = str(val)
            p.font.name = FONT
            p.font.size = Pt(font_size)
            p.font.bold = c_idx == 0
            p.font.color.rgb = rgb(INK if c_idx == 0 else SLATE)
    return tbl_shape


def new_slide(title, eyebrow, is_cover=False):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb(BG)
    add_rect(s, 0, 0, 13.333, 0.08, fill=GREEN)
    if not is_cover:
        add_text(s, 0.65, 0.30, 11.0, 0.32, eyebrow.upper(), 11.5, GREEN, True, space_after=0)
        add_text(s, 0.65, 0.64, 12.0, 0.68, title, 25, INK, True, space_after=0)
        add_line(s, 0.65, 1.38, 12.68, 1.38, BORDER, 1.2)
    add_line(s, 0.65, 6.95, 12.68, 6.95, BORDER, 0.8)
    add_text(
        s,
        0.65,
        7.03,
        10.5,
        0.30,
        "UP | Báo cáo Tuần 15 | 16/12/2026",
        10.5,
        MUTED,
        space_after=0,
    )
    add_text(
        s,
        11.6,
        7.03,
        1.08,
        0.30,
        f"{len(prs.slides):02d} / 11",
        10.5,
        GREEN,
        True,
        PP_ALIGN.RIGHT,
        space_after=0,
    )
    return s


def kpi_card(s, x, y, w, h, value, label, sub="", accent=GREEN):
    add_rect(s, x, y, w, h, fill=SURFACE, border=BORDER, rounded=True)
    add_rect(s, x, y, 0.08, h, fill=accent)
    add_text(s, x + 0.24, y + 0.18, w - 0.36, 0.55, value, 28, accent, True, space_after=0)
    add_text(s, x + 0.24, y + 0.76, w - 0.36, 0.32, label, 13, INK, True, space_after=0)
    if sub:
        add_text(s, x + 0.24, y + 1.08, w - 0.36, 0.36, sub, 11.2, SLATE, space_after=0)


def bar_row(s, x, y, label, pct, value_text, max_bar_w=3.2, fill=GREEN, value_w=1.2):
    add_text(s, x, y, 2.05, 0.30, label, 12, INK, True, space_after=0)
    bx = x + 2.10
    add_rect(s, bx, y + 0.05, max_bar_w, 0.22, fill="E6ECE9")
    bw = max(0.08, max_bar_w * min(pct, 100.0) / 100.0)
    add_rect(s, bx, y + 0.05, bw, 0.22, fill=fill)
    add_text(s, bx + max_bar_w + 0.14, y, value_w, 0.30, value_text, 12, INK, True, space_after=0)


# ---------------------------------------------------------------------------
# SLIDE 1: COVER
# ---------------------------------------------------------------------------
s = new_slide("", "", is_cover=True)
add_rect(s, 0.65, 0.65, 4.85, 0.36, fill=GREEN_SOFT, rounded=True)
add_text(s, 0.82, 0.71, 4.55, 0.26, "KIẾN TRÚC HƯỚNG DỊCH VỤ | BẢO VỆ TUẦN 15", 11, GREEN_DARK, True, space_after=0)
add_text(s, 0.65, 1.32, 11.9, 1.50, "Dự án UP: Kiểm thử, Hiệu năng\nvà Quản lý vòng đời API", 42, INK, True, space_after=4)
add_text(
    s,
    0.65,
    3.02,
    11.5,
    0.66,
    "FastAPI | PostgreSQL 17.7 | OpenAPI 3.0.3 | Docker Compose",
    16,
    SLATE,
    space_after=0,
)
kpi_card(s, 0.65, 4.05, 2.82, 1.55, "80 API", "Khớp 100% OpenAPI", "Spectral 0 lỗi")
kpi_card(s, 3.72, 4.05, 2.82, 1.55, "263 / 263", "89% branch coverage", "+17 test frontend")
kpi_card(s, 6.79, 4.05, 2.82, 1.55, "27,8 ms", "p95 ở 3 client", "44,65 req/s, 0% lỗi")
kpi_card(s, 9.86, 4.05, 2.82, 1.55, "v1 -> v2", "Vòng đời & Backup", "Adapter biên, 23 bảng")
add_text(
    s,
    0.65,
    6.08,
    12.0,
    0.42,
    "Nhóm: Bùi Đình Cảnh, Dũng, Hiếu   |   github.com/manhdung1126/UP   |   16/12/2026",
    13.5,
    MUTED,
    bold=True,
)


# ---------------------------------------------------------------------------
# SLIDE 2: MVP vs FINAL RESULT
# ---------------------------------------------------------------------------
s = new_slide("So sánh mục tiêu MVP (Tuần 12) và kết quả cuối (Tuần 15)", "01 / PHẠM VI")
add_table(
    s,
    0.65,
    1.68,
    12.03,
    4.85,
    ["Hạng mục", "Mục tiêu MVP (Tuần 12)", "Kết quả cuối (16/12/2026)"],
    [
        ["Hợp đồng API", "27-32 API, RFC 7807, JWT, ETag, Spectral", "80 API (/api/v1), 0 lỗi Spectral, khớp runtime 100%"],
        ["5 use case chính", "Auth, Planner, Fitness, Nutrition, WeekPlan", "Đủ 5 luồng trên PostgreSQL 17.7, ETag, Idempotency"],
        ["Lịch tổng hợp", "Ngoài MVP", "Timeline 3 domain, DST, SQL projection, gom trùng O(n log n)"],
        ["Mẫu & Rescue", "Dự kiến mở rộng sau", "Routine, MealTemplate, 24 món CoFID, RescueProposal"],
        ["AI & Tích hợp", "BYOAI xuất/nhập JSON", "Giữ BYOAI, thêm AI Queue (0006), 3 provider fallback, MCP"],
        ["Web & Camera AI", "Giao diện cơ bản gọi API thật", "Web desktop/mobile 390px, lịch Today, MediaPipe 24 bài tập"],
        ["Chất lượng & Ops", "Test, bảo mật, đo tải, vòng đời", "263 test (89% cov), load 1/3 client, v1->v2, recovery.py"],
    ],
    col_widths=[2.30, 4.25, 5.48],
    font_size=12.5,
)


# ---------------------------------------------------------------------------
# SLIDE 3: ARCHITECTURE & CONSISTENCY
# ---------------------------------------------------------------------------
s = new_slide("Kiến trúc hệ thống và 4 cơ chế giữ nhất quán", "02 / KIẾN TRÚC")
add_line(s, 6.66, 2.25, 6.66, 2.62, GREEN, 2)
add_line(s, 6.66, 3.30, 6.66, 3.55, GREEN, 2)
add_line(s, 1.45, 3.55, 11.88, 3.55, GREEN, 2)
for cx in [1.45, 3.19, 4.93, 6.66, 8.40, 10.14, 11.88]:
    add_line(s, cx, 3.55, cx, 3.78, GREEN, 1.6)
    add_line(s, cx, 4.46, cx, 4.70, GREEN, 1.6)
add_line(s, 1.45, 4.70, 11.88, 4.70, GREEN, 2)
add_line(s, 6.66, 4.70, 6.66, 4.92, GREEN, 2)

add_rect(s, 2.35, 1.60, 8.63, 0.65, fill=SURFACE, border=BORDER, rounded=True)
add_text(s, 2.5, 1.76, 8.33, 0.36, "Web App (Desktop / Mobile)   |   Swagger UI (/docs)   |   MCP (3 tool)", 14, INK, True, PP_ALIGN.CENTER)

add_rect(s, 2.35, 2.62, 8.63, 0.68, fill=GREEN_SOFT, border=GREEN, border_pt=1.5, rounded=True)
add_text(s, 2.5, 2.78, 8.33, 0.36, "FastAPI /api/v1 (80 API | RFC 7807 | JWT | Rate Limit)", 14.5, GREEN_DARK, True, PP_ALIGN.CENTER)

for i, name in enumerate(["Identity", "Planner", "Fitness", "Nutrition", "Timeline", "Rescue", "AI Queue"]):
    dx = 0.65 + i * 1.74
    add_rect(s, dx, 3.78, 1.60, 0.68, fill="FFFFFF", border=GREEN_MID, border_pt=1.3, rounded=True)
    add_text(s, dx + 0.05, 3.96, 1.50, 0.34, name, 13, INK, True, PP_ALIGN.CENTER)

add_rect(s, 0.65, 4.92, 12.03, 0.66, fill=INK, rounded=True)
add_text(s, 0.85, 5.09, 11.63, 0.34, "PostgreSQL 17.7  |  Alembic 0007 (22 bảng + alembic_version)  |  Unit of Work", 13.5, "FFFFFF", True, PP_ALIGN.CENTER)

guards = [
    ("1. PlanningContext Lock", "Khóa theo user trước khi ghi; nhả khóa khi gọi AI."),
    ("2. ETag + If-Match", "Trả 412/428 khi dữ liệu cũ, chặn ghi đè."),
    ("3. Idempotency-Key", "Retry trả kết quả cũ, không tạo trùng."),
    ("4. Planned != Actual", "Lịch dự kiến tách biệt nhật ký tập/ăn."),
]
for i, (g_title, g_desc) in enumerate(guards):
    gx = 0.65 + i * 3.05
    add_rect(s, gx, 5.80, 2.88, 0.96, fill=SURFACE, border=BORDER, rounded=True)
    add_text(s, gx + 0.14, 5.90, 2.60, 0.28, g_title, 12, GREEN_DARK, True, space_after=0)
    add_text(s, gx + 0.14, 6.20, 2.60, 0.50, g_desc, 11, SLATE, space_after=0)


# ---------------------------------------------------------------------------
# SLIDE 4: AUTOMATED TESTING & COVERAGE
# ---------------------------------------------------------------------------
s = new_slide("Kiểm thử tự động (100% pass) và Branch Coverage (89%)", "03 / KIỂM THỬ")

add_table(
    s,
    0.65,
    1.62,
    6.15,
    3.55,
    ["Bộ kiểm thử", "Kết quả", "Chi tiết"],
    [
        ["Backend Pytest", "263 / 263 pass", "89,95s, DB _test riêng"],
        ["Branch Coverage", "89% (ngưỡng 80%)", "4.524 stmts, 1.190 branches"],
        ["check_contract.py", "80 / 80 khớp", "0 khác biệt runtime/spec"],
        ["Spectral Lint", "0 lỗi / 0 cảnh báo", "Redocly 1.34.5 bundle khớp"],
        ["Frontend tests", "17 / 17 pass", "Timezone, overlap, CSV"],
        ["Security + Lifecycle", "18 / 18 pass", "3,21s, BOLA & adapter v2"],
    ],
    col_widths=[2.25, 1.70, 2.20],
    font_size=11.8,
)

add_rect(s, 0.65, 5.42, 6.15, 1.28, fill=AMBER_BG, border="F1D29B", rounded=True)
add_text(s, 0.85, 5.54, 5.75, 0.30, "Phần chưa phủ hết:", 12.5, AMBER_INK, True)
add_bullets(
    s,
    0.85,
    5.86,
    5.75,
    0.80,
    [
        "asgi.py (0%, 4 dòng), request_schedule.py (44%), main.py (71%).",
        "AI trong CI dùng mock; chưa pilot người dùng thật.",
    ],
    size=11.2,
    space_after=4,
)

add_rect(s, 7.05, 1.62, 5.63, 5.08, fill=SURFACE, border=BORDER, rounded=True)
add_text(s, 7.28, 1.78, 5.2, 0.34, "Branch coverage theo module", 14, INK, True)
cov_rows = [
    ("demo_membership", 99, "99%", GREEN),
    ("reusable.py", 99, "99%", GREEN),
    ("ai_fallback.py", 98, "98%", GREEN),
    ("repair.py", 97, "97%", GREEN),
    ("identity.py", 95, "95%", GREEN),
    ("plans / ai_queue", 94, "94%", GREEN),
    ("nutrition / common", 93, "93%", GREEN),
    ("planner / seed", 92, "92%", GREEN),
    ("ai.py / rescue.py", 90, "90-91%", GREEN),
    ("TỔNG BACKEND/APP", 89, "89%", GREEN_DARK),
    ("main.py", 71, "71%", "C98A1B"),
    ("request_schedule", 44, "44%", "C98A1B"),
]
for i, (mname, pct, lbl, clr) in enumerate(cov_rows):
    bar_row(s, 7.28, 2.22 + i * 0.36, mname, pct, lbl, max_bar_w=2.15, fill=clr)


# ---------------------------------------------------------------------------
# SLIDE 5: SECURITY REVIEW
# ---------------------------------------------------------------------------
s = new_slide("Rà soát bảo mật: phân quyền chéo, đầu vào và rủi ro", "04 / BẢO MẬT")

add_table(
    s,
    0.65,
    1.62,
    7.75,
    5.08,
    ["Hạng mục", "Cơ chế & Bằng chứng"],
    [
        ["Authentication", "JWT kiểm iss/aud/exp; refresh hash + family revoke; cookie HttpOnly, SameSite=strict; MCP token scoped (403 route quản trị)."],
        ["Authorization (BOLA)", "Lọc theo user_id từ token; user B truy cập tài nguyên/Timeline của A trả 404 (chống dò ID)."],
        ["Input validation", "Chặn body > 256 KiB, JSON lỗi, trường lạ, NaN; fail-closed dữ liệu dị ứng chưa kiểm chứng."],
        ["Log & Dữ liệu nhạy cảm", "JSON log ẩn token/mật khẩu/prompt; Cache-Control: private, no-store, no-transform; backup quyền 0600."],
        ["Rate limit & CORS", "30 req/phút/IP/path (429 + Retry-After); không CORS wildcard; giới hạn UP_TRUSTED_PROXY_IPS."],
        ["Dependencies", "Pin requirements.lock; pip-audit 13/12 đạt 0 lỗ hổng (quét định kỳ sau khi thêm pycryptodomex)."],
    ],
    col_widths=[2.15, 5.60],
    font_size=11.8,
)

add_rect(s, 8.65, 1.62, 4.03, 2.22, fill=GREEN_SOFT, border=GREEN, border_pt=1.3, rounded=True)
add_text(s, 8.85, 1.76, 3.65, 0.32, "Demo bảo mật trực tiếp (~3s)", 13.5, GREEN_DARK, True)
add_text(
    s,
    8.85,
    2.14,
    3.65,
    0.92,
    "pytest backend/tests/test_core.py::\ntest_cross_user_private_resources\nbackend/tests/test_security.py -v",
    10.8,
    INK,
    True,
    space_after=4,
)
add_text(s, 8.85, 3.16, 3.65, 0.50, "18/18 passed (gồm lifecycle): BOLA 404, 401/403, 413 và log redaction.", 11.2, SLATE)

add_rect(s, 8.65, 4.08, 4.03, 2.62, fill=RED_SOFT, border="E9B8B8", rounded=True)
add_text(s, 8.85, 4.22, 3.65, 0.32, "Rủi ro & Khuyến nghị", 13.5, RED_INK, True)
add_bullets(
    s,
    8.85,
    4.62,
    3.65,
    1.95,
    [
        "Rate limit in-memory -> đổi sang Redis trước khi chạy nhiều worker.",
        "Chưa pentest độc lập ngoài nhóm.",
        "Mã hóa file backup ở tầng lưu trữ khi deploy.",
    ],
    size=11.8,
    space_after=9,
)


# ---------------------------------------------------------------------------
# SLIDE 6: ONE SPECIFIC PERFORMANCE ISSUE & OPTIMIZATION
# ---------------------------------------------------------------------------
s = new_slide("Vấn đề hiệu năng đã xử lý và kết quả tối ưu", "05 / TỐI ƯU HIỆU NĂNG")

add_rect(s, 0.65, 1.62, 5.80, 2.20, fill=RED_SOFT, border="E9B8B8", rounded=True)
add_text(s, 0.85, 1.76, 5.4, 0.32, "Vấn đề phát hiện", 14.5, RED_INK, True)
add_bullets(
    s,
    0.85,
    2.18,
    5.4,
    1.50,
    [
        "GET /api/v1/timeline đọc nguyên ORM entity, kéo theo cột JSON lớn (planned_content, snapshot).",
        "N+1 query ở danh sách bữa ăn; seed() chạy dư 1 SELECT lẻ (5 câu).",
    ],
    size=12.5,
    space_after=10,
)

add_rect(s, 6.88, 1.62, 5.80, 2.20, fill=GREEN_SOFT, border=GREEN, border_pt=1.3, rounded=True)
add_text(s, 7.08, 1.76, 5.4, 0.32, "Giải pháp triển khai", 14.5, GREEN_DARK, True)
add_bullets(
    s,
    7.08,
    2.18,
    5.4,
    1.50,
    [
        "SQL projection chỉ lấy cột metadata + LIMIT 500 -> cố định 7 SELECT (0 & 30 Event).",
        "Gom trùng giờ O(n log n); sửa N+1 meal list; gộp batch seed() còn 4 SELECT.",
    ],
    size=12.5,
    space_after=10,
)

add_rect(s, 0.65, 4.10, 12.03, 2.55, fill=SURFACE, border=BORDER, rounded=True)
add_text(s, 0.88, 4.26, 11.6, 0.34, "Đối chứng Timeline trước / sau tối ưu (snapshot 128 KiB, 1 client, 10 mẫu)", 13.8, INK, True)
bar_row(s, 0.88, 4.82, "p95 Trước (ORM full)", 100, "140,49 ms", max_bar_w=5.0, fill="C94A4A", value_w=3.8)
bar_row(s, 0.88, 5.34, "p95 Sau (Projection)", 24.8, "34,90 ms", max_bar_w=5.0, fill=GREEN, value_w=3.8)
bar_row(s, 0.88, 5.86, "p50 Trước -> Sau", 21.8, "30,70 -> 27,39 ms (0% lỗi)", max_bar_w=5.0, fill=GREEN_DARK, value_w=3.8)


# ---------------------------------------------------------------------------
# SLIDE 7: MULTI-CLIENT PERFORMANCE EVIDENCE
# ---------------------------------------------------------------------------
s = new_slide("Kết quả đo tải đa người dùng (load_check.py)", "06 / ĐO TẢI")

add_rect(s, 0.65, 1.58, 12.03, 0.62, fill=SURFACE, border=BORDER, rounded=True)
add_text(
    s,
    0.85,
    1.72,
    11.65,
    0.34,
    "Docker Linux | 1 worker | 5s/ca | pacing 0,2s | Budget p95 <= 1.500 ms | 4 API: GET tasks, timeline, nutrition-summary, POST tasks",
    11.8,
    SLATE,
    bold=True,
)

add_table(
    s,
    0.65,
    2.40,
    12.03,
    1.55,
    ["Concurrent clients", "Samples", "p50 (ms)", "p95 (ms)", "Throughput (req/s)", "Error rate", "Kết quả"],
    [
        ["1 client", "84", "8,11", "15,98", "16,44", "0,0% (0/84)", "PASS"],
        ["3 clients", "228", "13,88", "27,83", "44,65", "0,0% (0/228)", "PASS"],
    ],
    col_widths=[2.2, 1.2, 1.75, 1.75, 2.05, 1.78, 1.3],
    font_size=12.5,
)

add_rect(s, 0.65, 4.22, 7.35, 2.48, fill=SURFACE, border=BORDER, rounded=True)
add_text(s, 0.85, 4.36, 6.9, 0.32, "p95 từng endpoint ở 3 clients (57 mẫu/API)", 13.5, INK, True)
bar_row(s, 0.85, 4.82, "POST /tasks (201)", 48.5, "14,96 ms", max_bar_w=3.3, fill=GREEN)
bar_row(s, 0.85, 5.24, "GET /nutrition-summary", 77.2, "23,79 ms", max_bar_w=3.3, fill=GREEN)
bar_row(s, 0.85, 5.66, "GET /timeline (200)", 91.2, "28,10 ms", max_bar_w=3.3, fill=GREEN_DARK)
bar_row(s, 0.85, 6.08, "GET /tasks (200)", 100.0, "30,82 ms", max_bar_w=3.3, fill=INK)

add_rect(s, 8.22, 4.22, 4.46, 2.48, fill=AMBER_BG, border="F1D29B", rounded=True)
add_text(s, 8.42, 4.36, 4.08, 0.32, "Kết luận", 13.5, AMBER_INK, True)
add_bullets(
    s,
    8.42,
    4.78,
    4.08,
    1.80,
    [
        "p95 cao nhất 30,82 ms, 0 lỗi HTTP.",
        "Đạt mức kiểm tải phát triển, chưa đại diện SLO production.",
        "Bằng chứng: evidence/week15-final/load-check.json.",
    ],
    size=11.8,
    space_after=9,
)


# ---------------------------------------------------------------------------
# SLIDE 8: API LIFECYCLE (v1 -> v2)
# ---------------------------------------------------------------------------
s = new_slide("Quản lý vòng đời API: kịch bản chuyển đổi v1 -> v2", "07 / VÒNG ĐỜI API")

add_rect(s, 0.65, 1.60, 4.30, 2.55, fill=SURFACE, border=BORDER, rounded=True)
add_text(s, 0.85, 1.74, 3.9, 0.32, "Chiến lược Versioning", 14, INK, True)
add_bullets(
    s,
    0.85,
    2.16,
    3.9,
    1.85,
    [
        "URI versioning: /api/v1.",
        "Thay đổi cộng thêm giữ trong v1 (32 -> 80 API).",
        "Breaking change bắt buộc sang /api/v2.",
    ],
    size=12.5,
    space_after=10,
)

add_rect(s, 5.20, 1.60, 7.48, 2.55, fill=GREEN_SOFT, border=GREEN, border_pt=1.3, rounded=True)
add_text(s, 5.42, 1.70, 7.05, 0.30, "Kịch bản Event v1 -> v2 (compatibility.py + test_lifecycle.py)", 13.2, GREEN_DARK, True)

add_rect(s, 5.42, 2.08, 3.35, 1.44, fill="FFFFFF", border=BORDER, rounded=True)
add_text(s, 5.56, 2.16, 3.08, 0.24, "v1 (/api/v1/events)", 11.2, SLATE, True)
add_text(
    s,
    5.56,
    2.42,
    3.08,
    1.02,
    '{\n  "title": "Học SOA",\n  "startAt": "2026-12-14T02:00Z",\n  "endAt": "2026-12-14T03:00Z"\n}',
    9.8,
    INK,
    space_after=1,
)

add_text(s, 8.80, 2.60, 0.35, 0.36, "->", 18, GREEN, True, PP_ALIGN.CENTER)

add_rect(s, 9.18, 2.08, 3.28, 1.44, fill="FFFFFF", border=GREEN, rounded=True)
add_text(s, 9.32, 2.16, 3.00, 0.24, "v2 (qua Adapter biên)", 11.2, GREEN_DARK, True)
add_text(
    s,
    9.32,
    2.42,
    3.00,
    1.02,
    '{\n  "title": "Học SOA",\n  "timeRange": {\n    "startAt": "...", "endAt": "..."\n  }\n}',
    9.8,
    INK,
    space_after=1,
)

add_text(s, 5.42, 3.64, 7.05, 0.40, "Không đổi DB | Giữ ETag v1 | Tắt adapter để rollback | /api/v2 trả 404.", 11.5, GREEN_DARK, True)

add_text(s, 0.65, 4.38, 12.0, 0.32, "Kế hoạch Migration & Deprecation khi phát hành /api/v2", 14, INK, True)
phases = [
    ("1. Thông báo trước", "OpenAPI diff, ví dụ trước/sau, hướng dẫn sửa client và lịch hỗ trợ."),
    ("2. Chạy song song (>= 90 ngày)", "Gắn header Deprecation, Sunset (RFC 8594) và Link tài liệu nâng cấp."),
    ("3. Ngừng v1 an toàn", "Theo dõi traffic /api/v1 qua log JSON; hết hạn trả 410 Gone."),
]
for i, (ptitle, pbody) in enumerate(phases):
    px = 0.65 + i * 4.08
    add_rect(s, px, 4.80, 3.86, 1.88, fill=SURFACE, border=BORDER, rounded=True)
    add_rect(s, px, 4.80, 3.86, 0.07, fill=GREEN)
    add_text(s, px + 0.18, 5.00, 3.50, 0.32, ptitle, 13, GREEN_DARK, True)
    add_text(s, px + 0.18, 5.40, 3.50, 1.15, pbody, 12, SLATE, space_after=4)


# ---------------------------------------------------------------------------
# SLIDE 9: RELEASE, OPERATIONS, MONITORING & RECOVERY
# ---------------------------------------------------------------------------
s = new_slide("Release, giám sát và sao lưu khôi phục", "08 / VẬN HÀNH")

ops_cards = [
    (
        "1. Release & Migration (0001 -> 0007)",
        [
            "PR review + CI xanh (contract, pytest/cov, load, browser, Spectral).",
            "Migration 0002-0005 có guard chặn downgrade mất dữ liệu.",
            "Tag release từ commit xanh trên main.",
        ],
    ),
    (
        "2. Health & JSON Logging",
        [
            "/healthz kiểm tiến trình; /ready kiểm DB và schema.",
            "Log JSON ghi route template, status, latency, X-Request-ID.",
            "Theo dõi lỗi /ready, 5xx, 429, p95 và dung lượng đĩa.",
        ],
    ),
    (
        "3. HTTPS Proxy & Bảo vệ ETag",
        [
            "Khai báo đúng UP_TRUSTED_PROXY_IPS (không dùng *).",
            "Cache-Control: no-transform giữ strong ETag \"1\" (tránh 412).",
            "Cookie bật Secure, HttpOnly, SameSite=strict.",
        ],
    ),
    (
        "4. Backup & Xử lý sự cố (recovery.py)",
        [
            "Binary COPY 23 bảng trong 1 snapshot (.zip + .sha256, mode 0600).",
            "Rehearse kiểm hash trên DB _test; restore tự thu hồi session cũ.",
            "Sự cố: tra X-Request-ID -> kiểm /ready -> rollback, không xóa volume.",
        ],
    ),
]
positions = [(0.65, 1.62), (6.80, 1.62), (0.65, 4.26), (6.80, 4.26)]
for (cx, cy), (ctitle, citems) in zip(positions, ops_cards):
    add_rect(s, cx, cy, 5.88, 2.42, fill=SURFACE, border=BORDER, rounded=True)
    add_rect(s, cx, cy, 0.08, 2.42, fill=GREEN)
    add_text(s, cx + 0.24, cy + 0.16, 5.45, 0.34, ctitle, 13.8, INK, True)
    add_bullets(s, cx + 0.24, cy + 0.58, 5.45, 1.75, citems, size=11.8, space_after=8)


# ---------------------------------------------------------------------------
# SLIDE 10: API AS A PRODUCT & DEVELOPER EXPERIENCE
# ---------------------------------------------------------------------------
s = new_slide("API as a Product và trải nghiệm lập trình viên (DX)", "09 / SẢN PHẨM & DX")

add_rect(s, 0.65, 1.62, 6.05, 5.08, fill=SURFACE, border=BORDER, rounded=True)
add_text(s, 0.88, 1.78, 5.6, 0.34, "Giá trị, Use Cases và Hướng phát triển", 14, INK, True)
add_bullets(
    s,
    0.88,
    2.22,
    5.6,
    4.35,
    [
        "Giá trị: một API chung cho công việc, tập luyện, dinh dưỡng; AI chỉ tạo bản nháp, người dùng xác nhận mới ghi lịch.",
        "Use case 1: Web/Mobile app quản lý lịch ngày và buổi tập.",
        "Use case 2: Trợ lý AI tích hợp BYOAI hoặc 3 tool MCP.",
        "Use case 3: Nhập lịch bận (CSV/ảnh) và điều chỉnh lịch Rescue.",
        "Mở rộng: Redis rate limit, OAuth2/scoped key, đồng bộ ICS/Google Calendar, mô hình freemium (demo_membership).",
    ],
    size=12.2,
    space_after=11,
)

add_rect(s, 6.95, 1.62, 5.73, 2.45, fill=GREEN_SOFT, border=GREEN, border_pt=1.3, rounded=True)
add_text(s, 7.18, 1.76, 5.3, 0.32, "Tài liệu & Công cụ tích hợp", 14, GREEN_DARK, True)
add_bullets(
    s,
    7.18,
    2.18,
    5.3,
    1.80,
    [
        "api/openapi.yaml + Swagger UI (/docs) dùng offline.",
        "api/quickstart.md: auth JWT, curl Timeline, bảng lỗi RFC 7807.",
        "check_deployment.py: chạy tự động trọn luồng consumer.",
    ],
    size=12,
    space_after=9,
)

add_rect(s, 6.95, 4.30, 5.73, 2.40, fill=SURFACE, border=BORDER, rounded=True)
add_text(s, 7.18, 4.44, 5.3, 0.32, "Chỉ số đánh giá thành công", 14, INK, True)
add_bullets(
    s,
    7.18,
    4.86,
    5.3,
    1.75,
    [
        "Thời gian từ đăng ký đến xác nhận kế hoạch đầu tiên.",
        "100% retry cùng Idempotency-Key không tạo trùng; 5xx < 0,1%.",
        "p95 đọc lịch < 200 ms (hiện 28,1 ms ở 3 clients).",
        "Tỷ lệ bản nháp AI được duyệt không cần sửa toàn bộ.",
    ],
    size=11.8,
    space_after=7,
)


# ---------------------------------------------------------------------------
# SLIDE 11: SUMMARY, CONTRIBUTIONS, LIMITS & LESSONS
# ---------------------------------------------------------------------------
s = new_slide("Đóng góp cá nhân, hạn chế và bài học", "10 / TỔNG KẾT")

add_table(
    s,
    0.65,
    1.60,
    12.03,
    2.45,
    ["Thành viên", "Git Author", "Commits", "Phần việc phụ trách"],
    [
        ["Bùi Đình Cảnh", "fernandes, Bùi Đình Cảnh", "34", "Auth/JWT, Planner, OpenAPI/Spectral CI, bảo mật, v1->v2, recovery, load_check"],
        ["Dũng", "manhdung1126, Gnudxxx", "31", "Fitness API, ERD, tối ưu Timeline, frontend/Swagger, Rescue, Camera AI, E2E"],
        ["Hiếu", "Benn326", "9", "Nutrition, WeekPlans/BYOAI, AI provider/MCP, AI Queue (0006), membership (0007)"],
    ],
    col_widths=[2.0, 2.55, 1.05, 6.43],
    font_size=11.8,
)

add_rect(s, 0.65, 4.32, 5.85, 2.38, fill=AMBER_BG, border="F1D29B", rounded=True)
add_text(s, 0.85, 4.48, 5.45, 0.32, "Hạn chế còn lại", 14, AMBER_INK, True)
add_bullets(
    s,
    0.85,
    4.90,
    5.45,
    1.70,
    [
        "Rate limit in-memory (1 worker); bài đo tải mới ở mức phát triển.",
        "Chưa pilot người dùng thật; CI dùng mock AI.",
        "Cần merge vào main (CI xanh) và gắn tag release cuối.",
    ],
    size=12,
    space_after=9,
)

add_rect(s, 6.83, 4.32, 5.85, 2.38, fill=GREEN_SOFT, border=GREEN_MID, rounded=True)
add_text(s, 7.03, 4.48, 5.45, 0.32, "Bài học rút ra", 14, GREEN_DARK, True)
add_bullets(
    s,
    7.03,
    4.90,
    5.45,
    1.70,
    [
        "Spectral + check_contract trên CI bắt lỗi schema rất sớm.",
        "Test sớm trên Docker Linux tránh lỗi môi trường (tzdata).",
        "Context lock + tách lịch dự kiến/thực tế giữ an toàn khi retry.",
    ],
    size=12,
    space_after=9,
)

prs.save(OUT)
print(f"Wrote {OUT} ({len(prs.slides)} slides)")
