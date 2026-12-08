#!/bin/bash
# Kept for old notes: the build now lives in build.sh (pinned sources, CI-ready).
exec "$(dirname "$0")/build.sh" "$@"
