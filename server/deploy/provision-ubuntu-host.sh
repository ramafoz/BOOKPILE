#!/usr/bin/env bash
set -Eeuo pipefail

# Preserve the operator entry point. Never run the installer via a Python
# environment inherited from the checkout or the invoking account.
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
exec /usr/bin/python3 -I -B "$here/provision_host.py" "$@"
