#!/usr/bin/env bash
# Runtime start only: no Azure creation, IAM change, credential upload or image pull.
set -euo pipefail
umask 077
: "${DESK_DEPLOYMENT_CONFIG:?provide a reviewed private configuration file path}"
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
python3 "$root/ops/preflight.py" --config "$DESK_DEPLOYMENT_CONFIG" --public-only
# The environment below carries public image/path/hostname values only.
eval "$(python3 - "$DESK_DEPLOYMENT_CONFIG" <<'PY'
import json,shlex,sys
cfg=json.load(open(sys.argv[1]))
mapping={'image':'DESK_IMAGE','postgres_image':'DESK_POSTGRES_IMAGE','redis_image':'DESK_REDIS_IMAGE','caddy_image':'DESK_CADDY_IMAGE','public_host':'DESK_PUBLIC_HOST','state_root':'DESK_STATE_ROOT','secrets_root':'DESK_SECRETS_ROOT'}
for key,name in mapping.items():print('export '+name+'='+shlex.quote(cfg[key]))
print('export DESK_DATA_PROFILE='+shlex.quote(cfg.get('data_profile','local')))
PY
)"
for image in "$DESK_IMAGE" "$DESK_POSTGRES_IMAGE" "$DESK_REDIS_IMAGE" "$DESK_CADDY_IMAGE"; do
  docker image inspect "$image" >/dev/null
done
# A failing exact-image eval gate prevents runtime rollout. It has no network,
# cloud secrets, host mounts or provider access.
docker run --rm --network none --read-only --tmpfs /tmp "$DESK_IMAGE" gate
export DESK_DOCKER_GID="$(stat -c '%g' /var/run/docker.sock)"
docker compose -p sugan-desk -f "$root/ops/compose.yaml" config --quiet
if test "$DESK_DATA_PROFILE" != managed-sample; then
  docker compose -p sugan-desk -f "$root/ops/compose.yaml" up -d --pull never postgres redis
  id="$(docker compose -p sugan-desk -f "$root/ops/compose.yaml" ps -q postgres)"
test -n "$id"
test "$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}}' "$id")" = sugan-desk
fi
docker run --rm --network host --read-only --tmpfs /tmp --entrypoint python \
  --mount "type=bind,source=$DESK_SECRETS_ROOT/admin.env,target=/run/admin.env,readonly" \
  --mount "type=bind,source=$DESK_SECRETS_ROOT/database-roles.json,target=/run/database-roles.json,readonly" \
  "$DESK_IMAGE" /opt/desk/ops/migrate.py --admin-file /run/admin.env --roles-file /run/database-roles.json
release_name="$(python3 - "$DESK_IMAGE" <<'PY'
import hashlib,sys
print('sugan-'+hashlib.sha256(sys.argv[1].encode()).hexdigest()[:16])
PY
)"
docker run --rm --network host --read-only --tmpfs /tmp --entrypoint python \
  --mount "type=bind,source=$DESK_SECRETS_ROOT/admin.env,target=/run/admin.env,readonly" \
  "$DESK_IMAGE" /opt/desk/ops/release.py bootstrap --admin-file /run/admin.env --name "$release_name"
if test "$DESK_DATA_PROFILE" != managed-sample; then
  docker run --rm --network host --read-only --tmpfs /tmp --entrypoint python \
    --mount "type=bind,source=$DESK_SECRETS_ROOT,target=/run/secrets,readonly" \
    "$DESK_IMAGE" /opt/desk/ops/runtime_bootstrap.py owner
fi
# Managed migration preserves the verified source memberships. Reboot must not
# bootstrap a user or need a superuser bypass of forced row security.
# Start authenticated readers and TLS first, then source-review discovered schemas.
docker compose -p sugan-desk -f "$root/ops/compose.yaml" up -d --pull never mcp1 mcp2 balancer gateway api1 api2 edge
ready=false
for attempt in $(seq 1 90); do
  if curl -fsS "https://$DESK_PUBLIC_HOST/health" >/dev/null; then ready=true; break; fi
  sleep 2
done
test "$ready" = true
if test ! -f "$DESK_SECRETS_ROOT/mcp-review.json"; then
  docker run --rm --network host --read-only --tmpfs /tmp --entrypoint python \
    --add-host "$DESK_PUBLIC_HOST:127.0.0.1" \
    --mount "type=bind,source=$DESK_SECRETS_ROOT,target=/run/secrets" \
    "$DESK_IMAGE" /opt/desk/ops/runtime_bootstrap.py pins
fi
docker run --rm --network none --read-only --entrypoint python \
  --mount "type=bind,source=$DESK_DEPLOYMENT_CONFIG,target=/run/deployment.json,readonly" \
  --mount "type=bind,source=$DESK_SECRETS_ROOT,target=/run/secrets,readonly" \
  "$DESK_IMAGE" /opt/desk/ops/preflight.py --config /run/deployment.json --secret-root /run/secrets
# Operator-reviewed memberships, gated release and deployed MCP schema pins are
# prerequisites. Runtime discovery and the model cannot grant themselves these.
docker compose -p sugan-desk -f "$root/ops/compose.yaml" up -d --pull never api1 api2 gateway mcp1 mcp2 balancer worker1 worker2 edge
printf '%s\n' 'Services started. Verify HTTPS/authenticated terminal smoke; do not infer deployment acceptance from process creation.'
