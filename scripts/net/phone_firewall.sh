#!/usr/bin/env bash
# Firewall voor telefoondata (nftables). Geregeld in het OS, niet alleen in de app:
# over bnep* (Bluetooth-tethering) en over interfaces die als "telefoon" zijn aangemeld mag
# uitgaand ALLEEN verkeer naar de telefoon zelf (lokaal) en naar de allowlist (PDOK, poort 443).
# Al het andere (apt, pip, git, de kaart-updater, ...) wordt gedropt.
#
#   phone_firewall.sh apply            allowlist open (modus "alleen zoeken")
#   phone_firewall.sh close            alles dicht behalve lokaal (modus "uit" of limiet bereikt)
#   phone_firewall.sh add-iface wlan0  interface als telefoon-hotspot markeren (NM-dispatcher)
#   phone_firewall.sh del-iface wlan0
#   phone_firewall.sh status
#
# Installeren: zie scripts/net/README.md (sudoers-regel voor de dashboard-gebruiker).
set -euo pipefail

TABLE="bmw_phone"
# Hosts die via de telefoon bereikbaar mogen zijn. Controleer de actuele PDOK-hostnaam op
# https://www.pdok.nl/pdok-locatieserver en pas aan via /etc/default/bmw-phone-firewall.
ALLOW_HOSTS=("api.pdok.nl")
[[ -f /etc/default/bmw-phone-firewall ]] && source /etc/default/bmw-phone-firewall

ensure_table() {
    if ! nft list table inet "$TABLE" >/dev/null 2>&1; then
        nft -f - <<NFT
table inet $TABLE {
    set phone_ifs { type ifname; }
    set allow4 { type ipv4_addr; }
    set allow6 { type ipv6_addr; }
    chain out {
        type filter hook output priority 0; policy accept;
        oifname "bnep*" jump phone_rules
        oifname @phone_ifs jump phone_rules
    }
    chain phone_rules {
        ct state established,related accept
        ip daddr { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16 } accept
        ip6 daddr { fe80::/10, fd00::/8 } accept
        ip daddr @allow4 tcp dport 443 accept
        ip6 daddr @allow6 tcp dport 443 accept
        counter drop
    }
}
NFT
    fi
}

fill_allowlist() {
    nft flush set inet "$TABLE" allow4
    nft flush set inet "$TABLE" allow6
    for h in "${ALLOW_HOSTS[@]}"; do
        while read -r ip _; do
            [[ -z "$ip" ]] && continue
            if [[ "$ip" == *:* ]]; then nft add element inet "$TABLE" allow6 "{ $ip }" 2>/dev/null || true
            else nft add element inet "$TABLE" allow4 "{ $ip }" 2>/dev/null || true; fi
        done < <(getent ahosts "$h" | awk '$2=="STREAM"{print $1}' | sort -u)
    done
}

cmd="${1:-status}"
case "$cmd" in
    apply)
        ensure_table
        fill_allowlist ;;
    close)
        ensure_table
        nft flush set inet "$TABLE" allow4
        nft flush set inet "$TABLE" allow6 ;;
    add-iface)
        ensure_table
        nft add element inet "$TABLE" phone_ifs "{ \"${2:?interface}\" }" 2>/dev/null || true ;;
    del-iface)
        ensure_table
        nft delete element inet "$TABLE" phone_ifs "{ \"${2:?interface}\" }" 2>/dev/null || true ;;
    status)
        nft list table inet "$TABLE" 2>&1 || echo "(nog niet aangemaakt)" ;;
    *)
        echo "gebruik: $0 apply|close|add-iface IF|del-iface IF|status" >&2; exit 2 ;;
esac
