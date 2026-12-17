#!/bin/bash
set -euo pipefail
umask 022

base=/opt/revmaput-common
service=medicina-common-api
build_user=medicina-api-build
domain=medicina.storozhq.ru

test "$(id -u)" -eq 0
test "$#" -eq 0
cd "$base"
exec 9>"$base/.deploy.lock"
flock -w 300 9

previous=$(readlink "$base/current")
case "$(realpath "$base/current")" in "$base"/releases/api.*) ;; *) exit 1 ;; esac

release=$(mktemp -d "$base/releases/api.XXXXXXXX")
next="$base/.current-${release##*/}"
archive=$(mktemp)
activated=false
published=false

cleanup() {
    status=$?
    rm -f -- "$next" "$archive"
    if [ "$published" = false ]; then
        if [ "$activated" = true ]; then
            ln -s "$previous" "$next"
            mv -Tf -- "$next" "$base/current"
            systemctl restart "$service"
            printf 'Previous API release restored.\n' >&2
        fi
        rm -rf -- "$release"
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

timeout 90 head -c 20971521 > "$archive"
test "$(stat -c %s "$archive")" -le 20971520
chown "$build_user:$build_user" "$release"
chmod 0755 "$release"

runuser -u "$build_user" -- python3 -c '
import shutil
import sys
import tarfile
from pathlib import Path, PurePosixPath

release = Path(sys.argv[1])
roots = {"app", "alembic", "ml"}
files = {".revision", "alembic.ini", "requirements-deploy.txt"}
total_size = 0
seen = set()
with tarfile.open(fileobj=sys.stdin.buffer, mode="r|gz") as archive:
    for member in archive:
        path = PurePosixPath(member.name)
        if not path.parts or path.is_absolute() or ".." in path.parts or path in seen:
            raise ValueError(f"Invalid archive path: {member.name!r}")
        if not (path.parts[0] in roots or path.as_posix() in files):
            raise ValueError(f"Unexpected archive path: {member.name!r}")
        seen.add(path)
        total_size += member.size
        if total_size > 64 * 1024 * 1024 or len(seen) > 4000:
            raise ValueError("API archive exceeds extraction limits")
        target = release.joinpath(*path.parts)
        if member.isdir():
            target.mkdir(parents=True, exist_ok=True)
        elif member.isfile():
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source, target.open("xb") as destination:
                shutil.copyfileobj(source, destination)
        else:
            raise ValueError(f"Unexpected archive member: {member.name!r}")
' "$release" < "$archive"

grep -Exq '[0-9a-f]{40}' "$release/.revision"
revision=$(cat "$release/.revision")
test "${#revision}" -eq 40
test -r "$release/app/main.py"
test -r "$release/alembic.ini"
test -r "$release/requirements-deploy.txt"
test -r "$release/ml/ml/router.py"

cd "$release"
runuser -u "$build_user" -- python3 -m venv "$release/.venv"
runuser -u "$build_user" -- "$release/.venv/bin/python" -m pip --disable-pip-version-check --no-cache-dir install \
    --quiet --only-binary=:all: -r requirements-deploy.txt
runuser -u "$build_user" -- "$release/.venv/bin/python" -m pip check
chown -hR root:root "$release"

systemd-run --quiet --wait --collect --pipe \
    -p User=medicina-api -p Group=medicina-api -p "WorkingDirectory=$release" \
    -p EnvironmentFile=/etc/medicina-api.env \
    -p 'Environment=PGSSLMODE=disable PYTHONDONTWRITEBYTECODE=1' \
    -p ProtectSystem=strict -p ProtectHome=true -p NoNewPrivileges=true -p PrivateTmp=true \
    "$release/.venv/bin/python" -m alembic upgrade head

ln -s "$release" "$next"
activated=true
mv -Tf -- "$next" "$base/current"
systemctl restart "$service"

probe_api() {
    curl -fsS --max-time 4 http://127.0.0.1:8383/health > /dev/null &&
    curl -fsS --max-time 4 --resolve "$domain:443:127.0.0.1" "https://$domain/api/screening/questions" > /dev/null &&
    curl -fsS --max-time 4 --resolve "$domain:443:127.0.0.1" "https://$domain/api/v1/ml/explain" \
        -H 'Content-Type: application/json' --data '{"level":"red_flag","total_score":0,"red_flag_codes":["В1"]}' |
        python3 -c 'import json,sys; data=json.load(sys.stdin); assert data["summary_human"] and data["meta"]["guardrail_passed"]' 2>/dev/null
}

for attempt in {1..12}; do
    if probe_api 2>/dev/null; then
        published=true
        break
    fi
    sleep 1
done
if [ "$published" != true ]; then
    printf 'API health checks failed for %s.\n' "$revision" >&2
    exit 1
fi

previous_dir=$(realpath "$previous")
find "$base/releases" -mindepth 1 -maxdepth 1 -type d -name 'api.*' -mtime +7 \
    ! -path "$release" ! -path "$previous_dir" -exec rm -rf -- {} +
printf 'Medicina API deployed %s.\n' "$revision"
