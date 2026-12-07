#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "usage: $0 <doc-url-or-token> <old-revision> <new-revision> [user|bot]" >&2
}

if [[ $# -lt 3 || $# -gt 4 ]]; then
  usage
  exit 2
fi

doc=$1
old_revision=$2
new_revision=$3
identity=${4:-user}

if [[ ! $old_revision =~ ^[1-9][0-9]*$ || ! $new_revision =~ ^[1-9][0-9]*$ ]]; then
  echo "revision must be a positive integer" >&2
  exit 2
fi

if [[ $identity != "user" && $identity != "bot" ]]; then
  echo "identity must be user or bot" >&2
  exit 2
fi

for bin in lark-cli jq diff; do
  if ! command -v "$bin" >/dev/null 2>&1; then
    echo "missing required command: $bin" >&2
    exit 127
  fi
done

fetch_revision() {
  local requested=$1
  local response returned

  response=$(lark-cli docs +fetch \
    --doc "$doc" \
    --revision-id "$requested" \
    --scope full \
    --detail simple \
    --doc-format markdown \
    --as "$identity" \
    --format json)

  if [[ $(jq -r '.ok // false' <<<"$response") != "true" ]]; then
    echo "failed to fetch revision $requested" >&2
    jq -c '.' <<<"$response" >&2
    return 1
  fi

  returned=$(jq -r '.data.document.revision_id // empty' <<<"$response")
  if [[ $returned != "$requested" ]]; then
    echo "revision mismatch: requested=$requested returned=${returned:-<empty>}" >&2
    return 1
  fi

  jq -r '.data.document.content' <<<"$response"
}

old_content=$(fetch_revision "$old_revision")
new_content=$(fetch_revision "$new_revision")

set +e
diff -u \
  --label "revision-$old_revision" \
  --label "revision-$new_revision" \
  <(printf '%s\n' "$old_content") \
  <(printf '%s\n' "$new_content")
status=$?
set -e

case $status in
  0)
    echo "no content differences between revision $old_revision and $new_revision"
    ;;
  1)
    ;;
  *)
    exit "$status"
    ;;
esac
