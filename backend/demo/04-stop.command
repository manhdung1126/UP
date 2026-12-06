#!/bin/zsh
cd -- "$(dirname -- "$0")/../.." || exit 1
.venv-up/bin/python backend/demo/local.py stop
read -r 'task_reply?Nhấn Enter để đóng cửa sổ…'
