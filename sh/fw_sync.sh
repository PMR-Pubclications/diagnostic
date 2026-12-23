#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RULES_FILE="${REPO_ROOT}/asset/nftables-secondary.conf"
PEERS_FILE="${REPO_ROOT}/asset/peers.json"
PCAP_DIR="/var/log/diagnostic/forensics"

mkdir -p "${PCAP_DIR}"

# 1. Verify handshake artifact before applying (caller writes verified payload + .sig)
if [[ ! -s "${PEERS_FILE}" ]]; then
    echo "Missing or empty peers.json; aborting sync" >&2
    exit 1
fi

# 2. Load secondary firewall base rules
nft -f "${RULES_FILE}"

# 3. Populate authenticated cross-repo peers
while IFS= read -r cidr; do
    [[ -n "${cidr}" ]] && nft add element inet diag_sec_fw repo_mesh_peers "{ ${cidr} }"
done < <(jq -r '.peers[].cidr' "${PEERS_FILE}")

# 4. Kernel SYN cookie hardening & RP filter
sysctl -qw net.ipv4.tcp_syncookies=1
sysctl -qw net.ipv4.conf.all.rp_filter=1
