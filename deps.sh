#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
OCA_REV='9fbf485f7ab7961fd06250965990523e05e00ecd'
OCA_DIR='vendor/oca-helpdesk'
if [[ ! -d "$OCA_DIR/.git" ]]; then
    git init "$OCA_DIR"
fi
git -C "$OCA_DIR" rev-parse --show-prefix >/dev/null
if [[ -n "$(git -C "$OCA_DIR" status --porcelain)" ]]; then
    printf '%s\n' 'OCA checkout has local edits. Preserve them before changing revision.' >&2
    exit 1
fi
if ! git -C "$OCA_DIR" cat-file -e "$OCA_REV" 2>/dev/null; then
    git -C "$OCA_DIR" fetch --depth 1 https://github.com/OCA/helpdesk.git "$OCA_REV"
fi
git -C "$OCA_DIR" checkout --detach "$OCA_REV"
git -C "$OCA_DIR" rev-parse HEAD
