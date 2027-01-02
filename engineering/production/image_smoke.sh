#!/usr/bin/env bash
# CI-only on a disposable, clean Docker host. Never build from a developer context.
set -euo pipefail
[[ "$GITHUB_ACTIONS" == true && "$RUNNER_ENVIRONMENT" == github-hosted ]]
tmp=$(mktemp -d)
git archive HEAD backend | tar -x -C "$tmp"
# A missing allowlisted module must block the build.
git ls-files backend/app backend/alembic | grep -E '\.(py|json)$' | sed 's|^backend/|!|' | sort > "$tmp/expected"
grep -E '^!(app|alembic)/' backend/.dockerignore | sort > "$tmp/included"
diff -u "$tmp/expected" "$tmp/included"
marker="excluded-$(openssl rand -hex 18)"
for f in .env app/.env app/credentials.py app/local.db tests/marker.txt; do
  printf '%s' "$marker" > "$tmp/backend/$f"
done
docker build --pull -t probare-ci "$tmp/backend"
docker history --no-trunc probare-ci > "$tmp/history"
docker save probare-ci -o "$tmp/image.tar"
# Check the complete saved history and layers, including compressed OCI blobs.
python - "$tmp" "$marker" <<'PY'
import gzip, pathlib, sys, tarfile
root = pathlib.Path(sys.argv[1])
needle = sys.argv[2].encode()
def check(stream):
    last = b""
    while block := stream.read(1024 * 1024):
        if needle in last + block:
            sys.exit("Image exclusion failed")
        last = block[-len(needle):]
with open(root / "history", "rb") as history:
    check(history)
with tarfile.open(root / "image.tar") as archive:
    for member in archive:
        if member.isfile():
            stream = archive.extractfile(member)
            magic = stream.read(4)
            stream.seek(0)
            if magic == bytes.fromhex("28b52ffd"):
                sys.exit("Unsupported zstd layer")
            check(gzip.GzipFile(fileobj=stream) if magic.startswith(bytes.fromhex("1f8b")) else stream)
PY
docker run --rm --network none probare-ci python -c 'import os,magic; assert os.getuid()==10001 and magic.from_buffer(b"abc") and not os.path.exists("tests")'
docker network create --internal phase2a
docker run -d --name pg --network phase2a -e POSTGRES_PASSWORD=fixture postgres:16.16-bookworm
docker run -d --name cache --network phase2a redis:7.4.11-bookworm
for i in {1..30}; do docker exec pg pg_isready -U postgres && break || sleep 1; done
sql() { docker exec pg psql -v ON_ERROR_STOP=1 -U postgres "$@"; }
sql -c "CREATE ROLE migrate LOGIN PASSWORD 'fixture'" -c "CREATE ROLE runtime LOGIN PASSWORD 'fixture'"
cat > "$tmp/env" <<'ENV'
APPLICATION_ENV=production
AUTH_PROVIDER=clerk
CLERK_ISSUER_URL=https://issuer.invalid
CLERK_AUTHORIZED_PARTIES=["https://client.invalid"]
FRONTEND_APP_URL=https://client.invalid
CORS_ORIGINS=["https://client.invalid"]
AI_PROVIDER=gemini
AI_API_KEY=fixture
MS_GRAPH_PROVIDER=graph
MICROSOFT_CLIENT_ID=11111111-1111-4111-8111-111111111111
MICROSOFT_TENANT_ID=22222222-2222-4222-8222-222222222222
MICROSOFT_CLIENT_SECRET=fixture
STORAGE_PROVIDER=supabase
SUPABASE_URL=https://bucket.invalid
SUPABASE_SERVICE_ROLE_KEY=fixture
REDIS_URL=redis://cache:6379/0
WEB_CONCURRENCY=1
ENV
for db in fresh prior; do
  sql -c "CREATE DATABASE $db OWNER migrate"
  url="postgresql+asyncpg://migrate:fixture@pg/$db"
  if [[ "$db" == prior ]]; then
    docker run --rm --network phase2a --env-file "$tmp/env" -e DATABASE_URL="$url" probare-ci alembic upgrade l2a3b4c5d6e7
  fi
  docker run --rm --network phase2a --env-file "$tmp/env" -e MIGRATION_DATABASE_URL="$url" probare-ci python -m app.release
done
sql -d prior -c "GRANT SELECT ON alembic_version TO runtime"
docker run -d --name api --network phase2a --env-file "$tmp/env" -e DATABASE_URL=postgresql+asyncpg://runtime:fixture@pg/prior probare-ci
for i in {1..40}; do
  if docker exec api python -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8000/health/live",timeout=2)' 2>/dev/null; then
    docker exec api python -c 'import httpx; r=httpx.get("http://127.0.0.1:8000/health/ready"); assert r.status_code==503 and r.json()["checks"]=={"database":"ok","redis":"ok","storage":"degraded"}'
    exit 0
  fi
  sleep 1
done
exit 1
