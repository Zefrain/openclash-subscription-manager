#!/bin/sh
set -eu
umask 077

fail() { printf '%s\n' "$*" >&2; exit 1; }
[ "$#" -le 1 ] || fail "Usage: sh install.sh [config.yaml]"
[ "$(id -u)" -eq 0 ] && [ -r /etc/openwrt_release ] || fail "Run as root on OpenWrt."

root=/etc/openclash
if [ -e "$root/gpt-pool" ] || [ "$(uci -q get openclash.config.enable || true)" = 1 ]; then
    fail "Found an existing deployment or enabled OpenClash. See the migration instructions."
fi

case "$(uname -m)" in
    x86_64) core_arch=linux-amd64-compatible ;;
    aarch64) core_arch=linux-arm64 ;;
    *) fail "Automatic installation supports x86_64 and aarch64 OpenWrt." ;;
esac

work=$(mktemp -d /tmp/openclash-manager.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM
package_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ ! -f "$package_dir/install_managed.py" ]; then
    wget -O "$work/source.tar.gz" https://codeload.github.com/Zefrain/openclash-subscription-manager/tar.gz/refs/heads/main
    tar -xzf "$work/source.tar.gz" -C "$work"
    package_dir="$work/openclash-subscription-manager-main/openwrt"
fi

if command -v apk >/dev/null 2>&1; then
    manager=apk
    extension=apk
    apk update
    apk add curl ca-bundle python3 ruby ruby-yaml
elif command -v opkg >/dev/null 2>&1; then
    manager=opkg
    extension=ipk
    opkg update
    opkg install curl ca-bundle python3 ruby ruby-yaml
else
    fail "OpenWrt must provide opkg or apk."
fi

fetch() { curl -q -fLSs --connect-timeout 10 --max-time 180 --retry 2 -o "$2" "$1"; }

if [ ! -x /etc/init.d/openclash ]; then
    fetch https://api.github.com/repos/vernesong/OpenClash/releases/latest "$work/release.json"
    asset=$(jsonfilter -i "$work/release.json" -e '@.assets[*].browser_download_url' |
        awk -v ext=".$extension" 'index($0, "https://github.com/vernesong/OpenClash/releases/download/") == 1 &&
            substr($0, length($0) - length(ext) + 1) == ext {print; count++} END {if (count != 1) exit 1}')
    fetch "$asset" "$work/openclash.$extension"
    if [ "$manager" = apk ]; then
        mkdir "$work/apk-cache"
        apk --cache-dir "$work/apk-cache" --cache-predownload add dnsmasq-full
        apk add --allow-untrusted "$work/openclash.apk" luci luci-compat kmod-nft-tproxy
    else
        if opkg list-installed dnsmasq | grep -q '^dnsmasq - '; then
            # Cache both variants before the package swap can interrupt local DNS.
            (cd "$work" && opkg download dnsmasq)
            mkdir "$work/opkg-cache"
            opkg --cache "$work/opkg-cache" --download-only install dnsmasq-full
            cp -p /etc/config/dhcp "$work/dhcp"
            opkg remove dnsmasq
            if ! opkg --cache "$work/opkg-cache" install dnsmasq-full; then
                cp -p "$work/dhcp" /etc/config/dhcp
                opkg install "$work"/dnsmasq_*.ipk
                fail "Could not install dnsmasq-full. The base DNS package was restored."
            fi
            if ! cmp -s "$work/dhcp" /etc/config/dhcp; then
                cp -p "$work/dhcp" /etc/config/dhcp
                /etc/init.d/dnsmasq restart
            fi
        fi
        opkg install "$work/openclash.ipk" luci luci-compat kmod-nft-tproxy
    fi
fi

if [ ! -x "$root/core/clash_meta" ]; then
    fetch "https://raw.githubusercontent.com/vernesong/OpenClash/core/master/meta/clash-$core_arch.tar.gz" "$work/core.tar.gz"
    tar -xzOf "$work/core.tar.gz" clash > "$work/clash_meta"
    chmod 755 "$work/clash_meta"
    "$work/clash_meta" -v
    mkdir -p "$root/core"
    mv "$work/clash_meta" "$root/core/clash_meta"
fi

geo=https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/release
ensure_data() {
    if [ ! -s "$root/$2" ]; then
        fetch "$geo/$1" "$work/$2"
        mv "$work/$2" "$root/$2"
    fi
}
ensure_data geoip.dat GeoIP.dat
ensure_data geosite.dat GeoSite.dat
ensure_data country.mmdb Country.mmdb

python3 -B "$package_dir/install_managed.py" "$@"
