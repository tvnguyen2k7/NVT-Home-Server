#!/bin/bash
# Enable the official stable Netdata repository on TX3. No package installation.
set -euo pipefail
export LC_ALL=C
umask 022
key=/usr/share/keyrings/nvt-netdata.gpg
src=/etc/apt/sources.list.d/nvt-netdata.sources
die(){ echo "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || die "Use sudo bash enable_netdata.sh"
. /etc/os-release
[[ ${VERSION_CODENAME:-} == trixie && $(dpkg --print-architecture) == arm64 ]] || die "Requires Debian trixie arm64"
if [[ ${1:-} == --rollback ]]; then
    rm -f "$src" "$key"
    apt-get update
    echo "Removed NVT Netdata source. Packages unchanged."
    exit
fi
[[ $# == 0 ]] || die "Unknown argument"
for tool in curl gpg; do
    command -v "$tool" >/dev/null || die "Missing $tool. Run sudo apt install curl gpg ca-certificates"
done
check_package(){
    apt-cache policy netdata
    apt-get -s --no-remove --no-install-recommends install netdata >/dev/null
}
if [[ -e $src || -e $key ]]; then
    [[ -f $src && -f $key ]] || die "Incomplete NVT repository. Check files."
    apt-get update -o APT::Update::Error-Mode=any
    check_package
    echo "NVT NETDATA OK"
    exit
fi
if grep -qs 'repository.netdata.cloud' /etc/apt/sources.list /etc/apt/sources.list.d/*.{list,sources}; then
    die "Existing Netdata source detected. Check apt-cache policy netdata"
fi
tmp=$(mktemp -d)
undo=0
cleanup(){
    if [[ $undo == 1 ]]; then rm -f "$src" "$key"; fi
    rm -rf "$tmp"
}
trap cleanup EXIT
export GNUPGHOME="$tmp"
curl --proto '=https' --proto-redir '=https' -fsSL --max-time 60 https://repository.netdata.cloud/netdatabot.gpg.key -o "$tmp/key.asc"
fingerprint=$(gpg --batch --show-keys --with-colons "$tmp/key.asc" | awk -F: '$1=="pub"{p=1} $1=="fpr" && p {print $10;p=0}')
[[ $fingerprint == 6E155DC153906B73765A74A99DD4A74CECFA8F4F ]] || die "Unexpected Netdata key"
gpg --batch --dearmor -o "$tmp/key.gpg" "$tmp/key.asc"
cat > "$tmp/netdata.sources" <<END
Types: deb
URIs: https://repository.netdata.cloud/repos/stable/debian/
Suites: trixie/
Signed-By: $key
By-Hash: Yes
Enabled: yes
END
undo=1
install -m 0644 "$tmp/key.gpg" "$key"
install -m 0644 "$tmp/netdata.sources" "$src"
apt-get update -o APT::Update::Error-Mode=any -o Dir::Etc::sourcelist="$src" -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=0
check_package
undo=0
echo "NVT NETDATA OK"
