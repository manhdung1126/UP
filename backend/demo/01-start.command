#!/bin/zsh
cd -- "$(dirname -- "$0")/../.." || exit 1
if [[ -x .venv-up/bin/python ]]; then
  task_python="$PWD/.venv-up/bin/python"
else
  task_python="$(command -v python3)"
fi
"$task_python" backend/demo/local.py start || exit 1
open -a "Google Chrome" http://127.0.0.1:8000/
open -a "Google Chrome" http://127.0.0.1:8000/docs
