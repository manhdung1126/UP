#!/bin/zsh
cd -- "${0:A:h}/../.." || exit 1
if [[ -x .venv-up/bin/python && -f .local-demo/pgdata/PG_VERSION ]]; then
  PYTHONPATH="$PWD/backend" nice -n 10 .venv-up/bin/python -m demo.monitoring
  result=$?
else
  print 'Mở 01-start.command để chuẩn bị môi trường trước.'
  result=1
fi
if [[ -t 0 ]]; then
  read -r 'reply?Nhấn Enter để đóng…'
fi
exit "$result"
