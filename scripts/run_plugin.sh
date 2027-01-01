#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET_PROJECT="${1:-}"
cd "$REPO_ROOT/intellij"

chmod +x gradlew
echo "Cleaning, building, and launching IntelliJ sandbox IDE with Copilot Mirror plugin..."
if [[ -n "$TARGET_PROJECT" ]]; then
  exec ./gradlew clean buildPlugin runIde -PtargetProject="$TARGET_PROJECT"
else
  exec ./gradlew clean buildPlugin runIde
fi
