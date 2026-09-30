# Phase 16: idx-journal to Cloud Run (GraphQLBackend cutover) - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md.

**Date:** 2026-09-30
**Phase:** 16-idx-journal-to-cloud-run-graphqlbackend-cutover
**Areas discussed:** Read path on Cloud Run, Write-tool auth gate, Local stdio vs remote coexistence

## Read path on Cloud Run
| Option | Selected |
|---|---|
| GitHub API, always fresh (Recommended) | ✓ |
| Ephemeral /tmp shallow clone | |
| Hybrid: API for hot reads, tarball for bulk | |

## Write-tool auth gate
| Option | Selected |
|---|---|
| Hard username allowlist (Recommended) | ✓ |
| Rely on secrecy of URL + OAuth client creds | |

## Local stdio vs remote coexistence
| Option | Selected |
|---|---|
| Keep local stdio for Claude Code; remote is additional (Recommended) | ✓ |
| Switch Claude Code to the remote server too | |
| Remote read+write, Mac stdio read-only | |

## Claude's Discretion
Cutover, credential and rollback (PAT vs GitHub App, Secret Manager, deploy sequence) - area not selected.

## Deferred Ideas
Read-only mobile allowlist (Phase 26).
