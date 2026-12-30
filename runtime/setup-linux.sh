#!/usr/bin/env bash
# Run inside a dedicated Debian/Ubuntu Linux environment, including Termux PRoot.
# No package installation occurs without a deliberate confirmation.
set -euo pipefail
mode="${1:-base}"
case "$mode" in base|visual) ;; *) echo "Usage: bash runtime/setup-linux.sh [base|visual]" >&2; exit 2;; esac
command -v apt-get >/dev/null || { echo "This setup supports Debian/Ubuntu; install dependencies manually for other distributions."; exit 1; }
[[ "$(id -u)" == 0 ]] || { echo "Use the dedicated Linux environment's package-manager account."; exit 1; }
echo "This installs packages from your configured distribution repositories. It does not install cloud runners."
echo "Use a dedicated environment without sensitive files; PRoot is not a sandbox."
read -r -p "Continue? [y/N] " response
[[ "$response" == y || "$response" == Y ]] || exit 0
apt-get update
apt-get install -y --no-install-recommends python3 python3-venv python3-pil bash ca-certificates
if [[ "$mode" == visual ]]; then
  apt-get install -y --no-install-recommends xvfb xauth xdotool ffmpeg libgl1-mesa-dri libgl1
fi
package_dir="$HOME/.qpeo-companion/packages"
mkdir -p "$package_dir/bin"
if [[ ! -x "$package_dir/venv/bin/python" ]]; then
  python3 -m venv --system-site-packages "$package_dir/venv"
fi
echo "Setup complete. Start: python3 runtime/companion.py"
