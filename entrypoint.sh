#!/bin/bash
set -Eeuo pipefail

# Host entry points run from the project root; hooks receive this context.
export FRAMEWORK_DIR="${FRAMEWORK_DIR:-$PWD}"

# shellcheck source=lib/repository.sh
source "$FRAMEWORK_DIR/lib/repository.sh"

validate_repository_config

# Private dependency builds need the host worker before the first cycle starts.
for ADAPTER_DIR in "$PACKAGES_DIR"/*; do
    if [[ -f "$ADAPTER_DIR/build-dependencies" && -z "${BUILD_QUEUE_DIR:-}" ]]; then
        echo 'Start rebuilds on the host with bash rebuild.sh amd64 --loop or bash rebuild.sh arm64 --loop.' >&2
        exit 1
    fi
done
: "${CHECK_INTERVAL:?CHECK_INTERVAL must be set and non-empty}"

case "$CHECK_INTERVAL" in
    ''|*[!0-9]*)
        echo 'CHECK_INTERVAL must be integer seconds' >&2
        exit 1
        ;;
esac

# Normalize leading zeros before Bash arithmetic.
CHECK_INTERVAL=$((10#$CHECK_INTERVAL))
if (( CHECK_INTERVAL < 3600 )); then
    echo 'CHECK_INTERVAL must be at least 3600 seconds' >&2
    exit 1
fi

# shellcheck source=lib/gnupg.sh
source "$FRAMEWORK_DIR/lib/gnupg.sh"
prepare_gnupg_socket_directory
gpgconf --launch gpg-agent

while :; do
    if bash "$FRAMEWORK_DIR/update.sh"; then
        echo 'Update cycle complete'
    else
        echo 'Update cycle failed; retry next interval' >&2
    fi

    sleep "$CHECK_INTERVAL" &
    wait $!
done
