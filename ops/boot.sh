#!/bin/bash
# Root-only owned VM runtime; refresh required secrets from Key Vault first.
set -euo pipefail
umask 077
test "$(id -u)" = 0
root=/srv/sugan-desk/app
export DESK_STATE_ROOT=/srv/sugan-desk/state
bash "$root/ops/prepare-host.sh"
config=/srv/sugan-desk/deployment-images.json
image=$(jq -er .image "$config")
sandbox=$(jq -er .sandbox_image "$config")
caddy=$(jq -er .caddy_image "$config")
export DESK_BOOTSTRAP_CLIENT_ID=6951aa86-b93f-4eca-aba4-8177058b99f9
prepare=runtime_prepare.py
export DESK_DEPLOYMENT_CONFIG=/srv/sugan-desk/deployment.json
if test -f /srv/sugan-desk/deployment-profile.json; then
  test "$(jq -er .profile /srv/sugan-desk/deployment-profile.json)" = managed-sample
  prepare=managed_prepare.py
  export DESK_DEPLOYMENT_CONFIG=/srv/sugan-desk/deployment-managed.json
fi
docker run --rm --network host --read-only --tmpfs /tmp --entrypoint python \
  -e DESK_BOOTSTRAP_CLIENT_ID \
  --mount type=bind,source=/srv/sugan-desk,target=/srv/sugan-desk \
  "$image" "/opt/desk/ops/$prepare" --image "$image" --sandbox-image "$sandbox" --caddy-image "$caddy"
bash "$root/ops/start.sh"
