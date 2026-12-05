#!/usr/bin/env bash
# Egress firewall for MCP sandbox containers (Linux hosts running Docker).
#
# The backend runs stdio MCP servers in containers attached to the "mcp-sandbox" network
# (bridge interface "mcpsandbox0", created automatically on first use). Those servers often
# need the Internet (npx/uvx downloads, public APIs), but must never reach:
#   - the host itself (published ports of Postgres, Redis, MinIO, the API...);
#   - private networks (RFC 1918, carrier-grade NAT, loopback, link-local);
#   - the cloud metadata endpoint 169.254.169.254, which hands out server credentials.
#
# Usage (as root):  sudo ./egress-firewall.sh            # apply (idempotent)
#                   sudo ./egress-firewall.sh --remove   # remove the rules
#                   sudo ./egress-firewall.sh --status   # show the rules
#
# Rules are not persistent across reboots: run this from your provisioning (systemd unit,
# cloud-init...) after Docker starts. On Kubernetes, use a NetworkPolicy instead.

set -euo pipefail

BRIDGE="${MCP_SANDBOX_BRIDGE:-mcpsandbox0}"
COMMENT="mcp-sandbox-egress"
BLOCKED_RANGES=(
  "10.0.0.0/8"
  "172.16.0.0/12"
  "192.168.0.0/16"
  "100.64.0.0/10"
  "127.0.0.0/8"
  "169.254.0.0/16"
  "224.0.0.0/4"
  "0.0.0.0/8"
)

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run as root (sudo)." >&2
  exit 1
fi

# Deletes every rule carrying our comment from a chain, so the script can be re-run safely.
remove_rules() {
  local chain="$1"
  while iptables -S "$chain" 2>/dev/null | grep -q -- "--comment $COMMENT"; do
    local rule
    rule="$(iptables -S "$chain" | grep -- "--comment $COMMENT" | head -n1 | sed -e "s/^-A /-D /")"
    # shellcheck disable=SC2086
    iptables $rule
  done
}

case "${1:-apply}" in
  --remove)
    remove_rules INPUT
    remove_rules DOCKER-USER
    echo "MCP sandbox egress rules removed."
    exit 0
    ;;
  --status)
    iptables -S INPUT | grep -- "--comment $COMMENT" || echo "No INPUT rule."
    iptables -S DOCKER-USER | grep -- "--comment $COMMENT" || echo "No DOCKER-USER rule."
    exit 0
    ;;
  apply|"")
    ;;
  *)
    echo "Unknown option: $1" >&2
    exit 1
    ;;
esac

if ! iptables -S DOCKER-USER >/dev/null 2>&1; then
  echo "The DOCKER-USER chain does not exist: is Docker running?" >&2
  exit 1
fi

remove_rules INPUT
remove_rules DOCKER-USER

# Host: sandboxes may not open any connection to the host (published service ports included).
iptables -I INPUT -i "$BRIDGE" -m comment --comment "$COMMENT" -j DROP

# Forwarded traffic: keep replies of allowed connections, then drop private destinations.
for range in "${BLOCKED_RANGES[@]}"; do
  iptables -I DOCKER-USER -i "$BRIDGE" -d "$range" -m comment --comment "$COMMENT" -j DROP
done
iptables -I DOCKER-USER -i "$BRIDGE" -m conntrack --ctstate ESTABLISHED,RELATED \
  -m comment --comment "$COMMENT" -j RETURN

echo "MCP sandbox egress rules applied on bridge '$BRIDGE'."
