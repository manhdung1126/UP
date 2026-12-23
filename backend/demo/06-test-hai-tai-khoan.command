#!/bin/zsh
cd -- "$(dirname -- "$0")/../.." || exit 1

print -r -- 'UP · Tuần 15 · Kiểm tra phân quyền giữa hai tài khoản'
print -r -- 'A tạo buổi tập. Khi B yêu cầu đọc hoặc sửa buổi tập của A, API phải trả 404.'
print -r -- 'Ca kiểm thử dùng database riêng up_core_test.'
print

if [[ -x .venv-up/bin/python ]]; then
  .venv-up/bin/python backend/run_tests.py --local-demo -v \
    backend/tests/test_core.py::test_cross_user_private_resources
  test_result=$?
else
  print -r -- 'Nhấp đúp 01-start.command để chuẩn bị môi trường demo, sau đó mở lại file này.'
  test_result=1
fi

print
if (( test_result == 0 )); then
  print -r -- 'ĐẠT · API trả 404 cho yêu cầu truy cập chéo và danh sách buổi tập của B rỗng.'
else
  print -r -- 'Chưa chạy thành công. Xem thông báo phía trên. Nếu PostgreSQL chưa chạy, nhấp đúp 01-start.command rồi thử lại.'
fi
if [[ -t 0 ]]; then
  read -r 'reply?Nhấn Enter để kết thúc…'
fi
exit "$test_result"
