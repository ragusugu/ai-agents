#!/usr/bin/env bash
# Future authorized Linux-host setup only. Never run on the user's Windows host.
set -euo pipefail
test "$(id -u)" = 0
test "$(uname -s)" = Linux
: "${DESK_STATE_ROOT:?provide reviewed /srv/sugan-desk state root}"
case "$DESK_STATE_ROOT" in /srv/sugan-desk/*) ;; *) exit 2;; esac
test "$(realpath -m -- "$DESK_STATE_ROOT")" = "$DESK_STATE_ROOT"
test -S /var/run/docker.sock
command -v iptables >/dev/null
for name in api1 api2 worker1 worker2; do
  path="$DESK_STATE_ROOT/$name"
  test ! -L "$path"
  install -d -m 0700 -o 10001 -g 10001 -- "$path"
done
install -d -m 0700 -o 10002 -g 10002 -- "$DESK_STATE_ROOT/gateway"
# Only the gateway UID10002 can reach the scoped Foundry managed identity.
# Reader/API/worker processes UID10001 cannot; generated code has no network.
iptables -C OUTPUT -m owner --uid-owner 10001 -d 169.254.169.254 -j REJECT 2>/dev/null || \
  iptables -A OUTPUT -m owner --uid-owner 10001 -d 169.254.169.254 -j REJECT
iptables -C OUTPUT -m owner --uid-owner 10002 -d 169.254.169.254 -j REJECT 2>/dev/null || \
  iptables -A OUTPUT -m owner --uid-owner 10002 -d 169.254.169.254 -j REJECT
iptables -C OUTPUT -p tcp -d 127.0.0.1 --dport 8890 -m owner --uid-owner 10002 -j ACCEPT 2>/dev/null || \
  iptables -A OUTPUT -p tcp -d 127.0.0.1 --dport 8890 -m owner --uid-owner 10002 -j ACCEPT
iptables -C OUTPUT -p tcp -d 127.0.0.1 --dport 8890 -m owner --uid-owner 0 -j ACCEPT 2>/dev/null || \
  iptables -A OUTPUT -p tcp -d 127.0.0.1 --dport 8890 -m owner --uid-owner 0 -j ACCEPT
iptables -C OUTPUT -p tcp -d 127.0.0.1 --dport 8890 -j REJECT 2>/dev/null || \
  iptables -A OUTPUT -p tcp -d 127.0.0.1 --dport 8890 -j REJECT
printf '%s\n' 'Scoped runtime directories and application IMDS restriction prepared. Supply validated role files and preserve this firewall rule across reboot before starting services.'
