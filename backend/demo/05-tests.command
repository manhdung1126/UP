#!/bin/zsh
cd -- "$(dirname -- "$0")/../.." || exit 1

print -r -- 'UP — Demo kiểm thử tự động Tuần 14'
print -r -- '1. Nhận kế hoạch và gửi lại không tạo trùng.'
print -r -- '2. Nhận một phần rồi từ chối vẫn giữ phần đã nhận.'
print -r -- '3. Chặn truy cập dữ liệu giữa các người dùng.'
print -r -- 'Chạy tuần tự trên database test riêng up_core_test.'
print -r -- 'Cần khởi động 01-start.command trước.'
print

if [[ ! -x .venv-up/bin/python ]]; then
  print -r -- 'Chưa có môi trường Python. Hãy chạy 01-start.command trước.'
  read -r 'task_reply?Nhấn Enter để đóng cửa sổ…'
  exit 1
fi

.venv-up/bin/python backend/run_tests.py --local-demo -v \
  backend/tests/test_confirmation.py::test_accept_creates_only_planned_resources_and_exact_replay \
  backend/tests/test_confirmation.py::test_partial_accept_then_reject_preserves_resources_and_replay \
  backend/tests/test_core.py::test_cross_user_private_resources
task_result=$?

print
if [[ "$task_result" -eq 0 ]]; then
  print -r -- 'KẾT QUẢ: Cả 3 test đều đạt.'
else
  print -r -- "KIỂM THỬ CHƯA ĐẠT — mã thoát: $task_result. Xem thông báo phía trên."
fi
read -r 'task_reply?Nhấn Enter để đóng cửa sổ…'
exit "$task_result"
