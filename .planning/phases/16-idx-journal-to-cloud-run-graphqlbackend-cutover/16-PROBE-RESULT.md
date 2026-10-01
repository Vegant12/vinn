# Phase 16 Probe Result (plan 16-01)

Run 2026-10-01 against `Vegant12/vinn-journal-contract` (scratch, 2 mutations) and `Vegant12/vinn` (production, read-only, 0 mutations). Raw evidence: `16-probe-log.jsonl`. Verdict semantics follow 16-01-PLAN.md.

| ID | Assumption | Verdict | Evidence | Consequence for 16-06/16-07 |
|----|-----------|---------|----------|-----------------------------|
| A1 | `createCommitOnBranch` with identical content errors on no-op | **REFUTED (no-op is ACCEPTED)** | Re-adding `a.txt` with identical bytes created commit e9ff412; its tree oid equals the parent's tree oid (a54b2d32...). No error. | Backend must pre-diff (compare current blob oid/bytes) and skip the mutation itself, else empty commits accumulate and advance head. |
| A2 | One Tree query returns all blob texts in a directory | CONFIRMED | `object(expression:"<head>:positions"){... on Tree{entries{name type object{... on Blob{oid text byteSize isTruncated isBinary}}}}}` returned AAAA.md and BBBB.md text (1821 chars each) in a single response. | `list_dir`/read-all can use one Tree-entries query; no aliased per-blob reads needed (still guard each blob with `isTruncated`). |
| A3 | `Blob.text` truncates for large files; REST raw is the fallback | CONFIRMED | 3,145,728 B file: `byteSize=3145728`, `isTruncated=true`, `text` len 512,000. REST `git/blobs/{oid}` with `Accept: application/vnd.github.raw+json` returned all 3,145,728 B (HTTP 200). | Truncation threshold observed at 512,000 chars. REST raw-blob fallback is MANDATORY whenever `isTruncated` is true. |
| A5 | git blob sha1 of local bytes equals GraphQL blob oid; text round-trips | CONFIRMED | CRLF file and UTF-8 file (`Rp 1.000 - u-umlaut`): oid matched `sha1("blob N\0"+bytes)` and `text.encode("utf-8")` equalled sent bytes for both. | `new_cas_blob` may be computed from local bytes. |
| A6 (scratch) | `viewerPermission` usable under fine-grained PAT | CONFIRMED | `viewerPermission=ADMIN`, viewer `Vegant12`, rate limit cost 1; token-expiration header `2027-09-29 17:00:00 UTC`. | Usable for the 16-07 health probe. |
| A6 (production) | same, against `Vegant12/vinn` | CONFIRMED | `viewerPermission=ADMIN`, 0 mutations (mutation counter 0), HEAD read 2e03bba. | Production PAT can see and write the production repo. Note: first attempt returned NOT_FOUND because the PATs lacked repository selection; fixed by operator and re-run. |
| A7 | Branch protection/rulesets on production `main` do not block API commits | CONFIRMED-unprotected | `gh api repos/Vegant12/vinn/branches/main/protection`, `/rulesets`, `/rules/branches/main` all HTTP 403 "Upgrade to GitHub Pro or make this repository public". Plan limitation: no protection can exist on this private free-plan repo. | No blocking rule; cutover (16-12) not blocked. Repo must stay private (CLAUDE.md), so this holds unless the plan is upgraded. |
| A8 | `committedDate` semantics/offset | CONFIRMED | Raw `2026-10-01T03:38:38Z`, offset `Z` (UTC). | Convert UTC to Asia/Jakarta (+07:00) explicitly in 16-05/16-06 date logic. |
| A9 | Signature/author shape of API commits | CONFIRMED | `signature{state:VALID,isValid:true,signer:web-flow}`; author `Vegant12 <135119143+Vegant12@users.noreply.github.com>`; committer `GitHub <noreply@github.com>`. | Commits are GitHub-signed (web-flow); author is the PAT owner. |
| - | Long headline (220 chars) | CONFIRMED with caveat | Stored commit message is intact at 220 chars incl. trailing `[idem:<uuid>]` (verified via REST). GraphQL `messageHeadline` returns only 70 chars (truncated). | Read the idempotency token from GraphQL `message` (or REST `commit.message`), NEVER from `messageHeadline`; otherwise lost-response recovery cannot find the `[idem:...]` marker. |

## Blockers

None. A1 and the headline caveat are design constraints for plan 16-06, not cutover blockers.
