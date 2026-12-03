#!/bin/bash
set -Eeuo pipefail
umask 022

# Host entry points run from the project root; hooks receive this context.
export FRAMEWORK_DIR="${FRAMEWORK_DIR:-$PWD}"

# shellcheck source=lib/repository.sh
source "$FRAMEWORK_DIR/lib/repository.sh"

validate_repository_config

mkdir -p "$REPO_DIR/.state"
exec 9>"$REPO_DIR/.state/update.lock"
echo 'Waiting for repository update lock'
flock 9

gpg --batch --list-secret-keys "$GPG_KEY" >/dev/null
mkdir -p "$REPO_DIR/pool"

# Separate repositories and architecture builders can share a temporary directory.
WORKSPACE_ID=$(
    printf '%s\0' "$UID" "$REPO_DIR" "$PACKAGES_DIR" "$ARCHES" \
        | sha256sum | cut -d ' ' -f 1
)
WORK_DIR=$(mktemp -d -t "apt-publisher-$WORKSPACE_ID-XXXXXX")

cleanup_workspace() {
    local EXIT_STATUS=$?
    local PREVIOUS_WORK_DIR

    if (( EXIT_STATUS == 0 )); then
        rm -rf -- "$WORK_DIR"
    else
        # The repository lock is still held, so another cycle cannot be using
        # a workspace with this identity. Keep only the newest failed cycle.
        for PREVIOUS_WORK_DIR in "${WORK_DIR%/*}/apt-publisher-$WORKSPACE_ID-"*; do
            if [[ "$PREVIOUS_WORK_DIR" != "$WORK_DIR" \
                && -d "$PREVIOUS_WORK_DIR" && ! -L "$PREVIOUS_WORK_DIR" \
                && -O "$PREVIOUS_WORK_DIR" ]]; then
                rm -rf -- "$PREVIOUS_WORK_DIR"
            fi
        done
        echo "Failed update workspace retained: $WORK_DIR" >&2
    fi

    return "$EXIT_STATUS"
}

trap cleanup_workspace EXIT
STATUS=0

if ! python3 "$FRAMEWORK_DIR/lib/build-dependencies.py" order > "$WORK_DIR/adapter-order"; then
    STATUS=1
fi
mapfile -d '' -t ADAPTER_DIRECTORIES < "$WORK_DIR/adapter-order"
for ADAPTER_DIR in "${ADAPTER_DIRECTORIES[@]}"; do
    export ADAPTER_DIR

    if ! CONFIGURATION=$(bash "$FRAMEWORK_DIR/lib/config.sh"); then
        STATUS=1
        continue
    fi

    STREAM=${CONFIGURATION%%$'\n'*}

    export PUBLISHER_STREAM="$STREAM"
    mapfile -t CONFIGURATION_LINES <<< "$CONFIGURATION"
    export BINARY_PACKAGES="${CONFIGURATION_LINES[1]}"
    export BINARY_PACKAGES_AMD64="${CONFIGURATION_LINES[2]:-}"
    export BINARY_PACKAGES_ARM64="${CONFIGURATION_LINES[3]:-}"
    export WORKSPACE="$WORK_DIR/streams/$STREAM"

    # The directory selects repository membership; REPO_NAME is a display name.
    REPOSITORY_GROUP=${PACKAGES_DIR##*/}
    LOG_LABEL="$REPOSITORY_GROUP:$STREAM"

    # Prefix hook output too. pipefail preserves a failed stream's exit status.
    if bash "$FRAMEWORK_DIR/lib/update-package.sh" \
        2> >(sed -u "s/^/[$LOG_LABEL] /" >&2) \
        | sed -u "s/^/[$LOG_LABEL] /"; then
        echo "[$LOG_LABEL] Update complete"
    else
        echo "[$LOG_LABEL] Update failed; continuing with remaining streams" >&2
        STATUS=1
    fi
done

if ! bash "$FRAMEWORK_DIR/lib/publish.sh" "$WORK_DIR/publication"; then
    echo 'Repository publication failed; retry next cycle' >&2
    STATUS=1
fi

exit "$STATUS"
