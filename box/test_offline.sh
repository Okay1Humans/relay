#!/bin/zsh
# Unpack the box and run it with the internet blocked by macOS. Usage: box/test_offline.sh
set -e
box=(${0:a:h}/out/*.tar.gz)
dir=$(mktemp -d /tmp/rbox.XXXX)
trap '[[ -n $pid ]] && kill $pid 2>/dev/null; sleep 1; [[ -f $dir/relay-box/data/PG_VERSION ]] && $dir/relay-box/installed/lib/python3.12/site-packages/pgserver/pginstall/bin/pg_ctl -D $dir/relay-box/data stop -m fast >/dev/null 2>&1; rm -rf $dir' EXIT
tar xzf $box[1] -C $dir
rules='(version 1)(allow default)(deny network-outbound)(allow network-outbound (remote ip "localhost:*"))(allow network-outbound (remote unix-socket))'
if sandbox-exec -p $rules curl -sS -m 5 https://pypi.org >/dev/null 2>&1; then echo "The internet is not blocked, so this test proves nothing."; exit 1; fi
echo "internet blocked"
start() {
  sandbox-exec -p $rules python3.12 $dir/relay-box/start.py --port 5388 & pid=$!
  for i in {1..90}; do curl -s localhost:5388/api/health | grep -q true && return; sleep 1; done
  echo "did not start"; exit 1
}
start
curl -s "localhost:5388/api/flights" | python3 -c 'import json,sys; o=json.load(sys.stdin)["overview"]; print(o); assert o["flights"] == 371'
curl -s localhost:5388/ | grep -q 'id="root"' && echo "web page works"
curl -s -XPOST localhost:5388/api/organizers -H 'content-type: application/json' -d '{"name":"Field team"}' | grep -q relay_ && echo "saved something"
kill $pid; wait $pid 2>/dev/null || true
printf 'x' >> $dir/relay-box/packs/starter/pack.json
sandbox-exec -p $rules python3.12 $dir/relay-box/start.py --port 5388 2>&1 | grep -q damaged && echo "damage noticed"
tar xzf $box[1] -C $dir
start
RELAY_DATA_DIR=$dir/relay-box/data $dir/relay-box/installed/bin/python - <<'PY'
import psycopg
from relay import db
with psycopg.connect(db.database_url()) as conn:
    assert conn.execute("SELECT name FROM organizers").fetchall() == [("Field team",)]
print("data survived a reinstall")
PY
