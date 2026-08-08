#!/usr/bin/env bash
# GOV-04: refuse any push to main that is not a fast-forward, and refuse deletion.
set -euo pipefail
ZERO=0000000000000000000000000000000000000000
status=0
while read -r _local_ref local_sha remote_ref remote_sha; do
  [ "${remote_ref}" = "refs/heads/main" ] || continue
  if [ "${local_sha}" = "${ZERO}" ]; then
    echo "GOV-04: refusing to delete main." >&2; status=1; continue
  fi
  if [ "${remote_sha}" != "${ZERO}" ] && ! git merge-base --is-ancestor "${remote_sha}" "${local_sha}"; then
    echo "GOV-04: refusing non-fast-forward push to main (${remote_sha} is not an ancestor of ${local_sha})." >&2
    status=1
  fi
done
exit ${status}
