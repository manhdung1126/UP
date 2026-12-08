"""Send the 15 prepared demo requests, pausing for an explanation before each one."""

import argparse
import json
import os
import re
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / ".local-demo"
COLLECTION = ROOT / "reports/UP-week13.postman_collection.json"
EXPECTED = [201, 200, 200, 201, 422, 201, 200, 412, 401, 201, 200, 404, 200, 409, 200]
EXPLANATIONS = [
    "Tạo tài khoản A. Backend kiểm tra đầu vào và lưu mật khẩu dạng hash.",
    "Đăng nhập A để lấy access token. Các bước của A sẽ dùng token này.",
    "Đọc catalog từ database và lấy UUID bài tập thật, không tự đặt UUID.",
    "Tạo buổi tập. Database sinh ID; trạng thái in_progress, ETag phiên bản đầu.",
    "Thử reps=0. Backend phải trả 422 và không tạo hiệp tập.",
    "Gửi If-Match đúng, thêm 10 reps × 50 kg. Backend lưu set và tăng ETag của buổi tập.",
    "Đọc lại cùng ID: phải có đúng 1 set và tổng volume = 10 × 50 = 500 kg.",
    "Dùng lại ETag cũ. Backend trả 412 để chặn cập nhật trên phiên bản đã thay đổi.",
    "Bỏ token. Backend trả 401 vì request chưa được xác thực.",
    "Tạo B, một người dùng khác với A, để kiểm tra quyền sở hữu.",
    "Đăng nhập B. Có token hợp lệ vẫn phải kiểm tra quyền trên từng tài nguyên.",
    "B yêu cầu ID buổi tập của A. Backend trả 404, không tiết lộ tài nguyên của A.",
    "Quay lại A, dùng ETag mới nhất để kết thúc buổi tập: completed.",
    "Thử thêm set sau completed với ETag đúng. Backend phải trả 409 vì sai trạng thái.",
    "Đọc lần cuối: completed, 1 set, 500 kg. Các request lỗi không làm phát sinh hiệp tập.",
]
PRIVATE_KEYS = {"password", "accessToken", "refreshToken"}


def scrub(value):
    if isinstance(value, dict):
        return {
            key: "<ẩn>" if key in PRIVATE_KEYS else scrub(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [scrub(item) for item in value]
    return value


def private_write(path, data):
    STATE.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)


def send(method, url, headers, body=None):
    encoded = json.dumps(body).encode() if body is not None else None
    request = Request(url, data=encoded, headers=headers, method=method)
    started = time.monotonic()
    try:
        response = urlopen(request, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        data = json.load(response)
        return (
            response.status,
            {k.lower(): v for k, v in response.headers.items()},
            data,
            round((time.monotonic() - started) * 1000, 1),
        )


def expect(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify_saved():
    saved = json.loads((STATE / "last-demo.json").read_text())
    base = saved["baseUrl"]
    status, _, auth, _ = send(
        "POST",
        base + "/auth/login",
        {"Content-Type": "application/json"},
        {"email": saved["emailA"], "password": saved["demoPassword"]},
    )
    expect(status == 200, f"Login sau restart trả {status}")
    status, headers, data, _ = send(
        "GET",
        base + "/workout-sessions/" + saved["sessionId"],
        {"Authorization": "Bearer " + auth["accessToken"]},
    )
    expect(
        status == 200
        and data["status"] == "completed"
        and len(data["sets"]) == 1
        and data["totalVolumeKg"] == 500,
        "Dữ liệu sau restart không đúng.",
    )
    proof = {
        "checkedAt": datetime.now().astimezone().isoformat(),
        "sessionId": saved["sessionId"],
        "status": status,
        "etag": headers.get("etag"),
        "response": data,
    }
    private_write(STATE / "persistence-evidence.json", proof)
    print("PASS — login mới, đọc lại ĐÚNG sessionId sau restart:")
    print(json.dumps(data, ensure_ascii=False, indent=2))


def walkthrough(automatic=False):
    collection = json.loads(COLLECTION.read_text())
    now = datetime.now(UTC)
    run_id = now.strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:4]
    variables = {
        "baseUrl": "http://127.0.0.1:8000/api/v1",
        "emailA": f"soa-a-{run_id}@example.test",
        "emailB": f"soa-b-{run_id}@example.test",
        "demoPassword": "Demo-SOA-" + uuid4().hex[:8] + "!",
        "startedAt": now.isoformat(),
        "endedAt": (now + timedelta(minutes=30)).isoformat(),
    }

    def expand(value):
        return re.sub(r"\{\{([^{}]+)\}\}", lambda match: variables[match[1]], value)

    evidence = {
        "startedAt": now.isoformat(),
        "source": str(COLLECTION.relative_to(ROOT)),
        "mode": "live HTTP; real PostgreSQL",
        "requests": [],
    }
    print("UP — DEMO TUẦN 13 · API THẬT + POSTGRESQL THẬT")
    print("Mỗi lần Enter gửi một request. Gõ q để dừng, giữ nguyên dữ liệu đã ghi.")
    print("Đang dùng:", variables["baseUrl"])
    for index, item in enumerate(collection["item"]):
        request = item["request"]
        url = expand(request["url"])
        headers = {
            entry["key"]: expand(entry["value"])
            for entry in request.get("header", [])
            if not entry.get("disabled")
        }
        auth = request.get("auth", {})
        if auth.get("type") == "bearer":
            token = next(
                entry["value"] for entry in auth["bearer"] if entry["key"] == "token"
            )
            headers["Authorization"] = "Bearer " + expand(token)
        body = (
            json.loads(expand(request["body"]["raw"])) if request.get("body") else None
        )
        print("\n" + "─" * 68)
        print(item["name"])
        print("NÓI:", EXPLANATIONS[index])
        print(request["method"], url)
        owner = "B" if index in [11] else "A"
        safe_headers = {
            key: f"Bearer <token {owner} đã lưu>" if key == "Authorization" else value
            for key, value in headers.items()
        }
        if safe_headers:
            print("Headers:", json.dumps(safe_headers, ensure_ascii=False))
        if body is not None:
            print("Body:", json.dumps(scrub(body), ensure_ascii=False, indent=2))
        print("Kỳ vọng HTTP", EXPECTED[index])
        if (
            not automatic
            and input("Enter để GỬI request (q: dừng): ").strip().lower() == "q"
        ):
            print("Đã dừng. Có thể chạy lại để tạo một lần demo mới.")
            return
        status, response_headers, data, elapsed = send(
            request["method"], url, headers, body
        )
        print(
            f"KẾT QUẢ: HTTP {status} · {elapsed} ms · ETag: {response_headers.get('etag', '—')}"
        )
        print(json.dumps(scrub(data), ensure_ascii=False, indent=2))
        expect(
            status == EXPECTED[index],
            f"Bước {index + 1}: cần HTTP {EXPECTED[index]}, nhận {status}.",
        )
        if status >= 400:
            expect(
                "application/problem+json" in response_headers.get("content-type", "")
                and data.get("status") == status,
                "Response lỗi chưa đúng Problem Details.",
            )
        if index in [1, 10]:
            variables["tokenA" if index == 1 else "tokenB"] = data["accessToken"]
        elif index == 2:
            expect(bool(data["items"]), "Catalog seed đang rỗng.")
            variables["exerciseId"] = data["items"][0]["id"]
        elif index == 3:
            variables["sessionId"], variables["etagV1"] = (
                data["id"],
                response_headers.get("etag"),
            )
            expect(
                data["status"] == "in_progress" and bool(variables["etagV1"]),
                "Session/ETag đầu chưa đúng.",
            )
        elif index == 5:
            variables["etagV2"] = response_headers.get("etag")
            expect(
                bool(variables["etagV2"])
                and variables["etagV2"] != variables["etagV1"],
                "ETag chưa tăng.",
            )
        elif index == 12:
            variables["etagV3"] = response_headers.get("etag")
            expect(data["status"] == "completed", "Session chưa completed.")
        if index in [6, 14]:
            expect(
                len(data["sets"]) == 1 and data["totalVolumeKg"] == 500,
                "Cần đúng 1 set và volume 500.",
            )
        if index == 14:
            expect(data["status"] == "completed", "Trạng thái cuối chưa completed.")
        evidence["requests"].append(
            {
                "step": index + 1,
                "name": item["name"],
                "method": request["method"],
                "url": url,
                "requestHeaders": safe_headers,
                "requestBody": scrub(body),
                "status": status,
                "expectedStatus": EXPECTED[index],
                "etag": response_headers.get("etag"),
                "contentType": response_headers.get("content-type"),
                "elapsedMs": elapsed,
                "response": scrub(data),
                "passed": True,
            }
        )
        private_write(STATE / "demo-evidence.json", evidence)
        private_write(
            STATE / "demo-progress.json", {"nextStep": index + 2, **variables}
        )
        print("PASS")
    evidence["completedAt"] = datetime.now(UTC).isoformat()
    evidence["passed"] = len(evidence["requests"])
    private_write(STATE / "demo-evidence.json", evidence)
    private_write(
        STATE / "last-demo.json",
        {
            key: value
            for key, value in variables.items()
            if key not in ["tokenA", "tokenB"]
        },
    )
    print("\nHOÀN TẤT: 15/15 bước đúng kỳ vọng.")
    print("Mở http://127.0.0.1:8000/ rồi đăng nhập A để xem Tập luyện:")
    print("Email:", variables["emailA"])
    print("Mật khẩu tài khoản DEMO:", variables["demoPassword"])
    print("Session ID:", variables["sessionId"])
    print(
        "Thông tin đăng nhập được giữ riêng trong .local-demo/last-demo.json (không đưa lên Git)."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--auto", action="store_true", help="Gửi cả 15 bước để kiểm tra trước buổi demo"
    )
    parser.add_argument(
        "--verify-saved",
        action="store_true",
        help="Đăng nhập mới và đọc lại session của lần demo gần nhất",
    )
    args = parser.parse_args()
    try:
        verify_saved() if args.verify_saved else walkthrough(args.auto)
    except (Exception, KeyboardInterrupt) as error:
        print(
            f"\nDỪNG: {error}\nDữ liệu đã ghi vẫn được giữ; xem .local-demo/api.log nếu API lỗi.",
            file=sys.stderr,
        )
        sys.exit(1)
