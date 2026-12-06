#!/bin/zsh
cd -- "$(dirname -- "$0")/../.." || exit 1
.venv-up/bin/python backend/demo/local.py browse
task_result=$?
read -r 'task_reply?Nhấn Enter để đóng cửa sổ…'
exit "$task_result"
