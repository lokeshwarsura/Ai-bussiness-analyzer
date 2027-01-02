#!/usr/bin/env bash
# Starts the API and the worker, waits until the API answers, then opens the
# door. When one of the three stops, the container stops, so the host starts it again.
set -euo pipefail

export API_UPSTREAM="http://127.0.0.1:8000" AUTH_UPSTREAM="http://127.0.0.1:9" \
    ACCESS_LOG=/dev/stdout NGINX_LOCAL_RESOLVERS=127.0.0.1
# Sign-in is a hosted service here. The browser calls it directly.
changes=(-e '/# Local sign-in/,/# End of local sign-in/d')
# When the pages are on another host too, this one sends its visitors there.
export WEB_ORIGIN="${WEB_ORIGIN:-}"
[ -z "$WEB_ORIGIN" ] || changes+=(-e 's|# Pages|return 308 ${WEB_ORIGIN}$request_uri;|')
sed "${changes[@]}" /srv/ops/site.conf.template \
    | envsubst '$PORT $WEB_ORIGIN $API_UPSTREAM $AUTH_UPSTREAM $AUTH_ORIGIN $ACCESS_LOG $NGINX_LOCAL_RESOLVERS $REAL_IP_HEADER $TRUSTED_PROXIES $STRICT_TRANSPORT_SECURITY' \
    > /tmp/site.conf
nginx -t -q -c /srv/ops/nginx.conf

uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-server-header --no-access-log &
python -m app.worker &

for _ in $(seq 300); do
    if python - <<'PY'; then break; fi
import sys, urllib.request
try:
    urllib.request.urlopen("http://127.0.0.1:8000/api/v1/health", timeout=5)
except Exception:
    sys.exit(1)
PY
    kill -0 %1 %2  # stop here when one of them could not start
    sleep 1
done

nginx -c /srv/ops/nginx.conf -g 'daemon off;' &
wait -n
echo "One of the three programs stopped, so the container stops too." >&2
exit 1
