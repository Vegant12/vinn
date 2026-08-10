"""scripts/spike_idx_access.py -- Spike 1 (roadmap criterion 1). Paced IDX access durability run.

Runs the PRODUCTION fetch module (engine/ingest/idx_fetch.py) -- not a throwaway probe -- at
backfill-scale request volume against TradingSummary/GetStockSummary, one paced request per
trading date walking backwards, logging every outcome to JSONL so an interrupted run resumes.

Per D-01 this is run from the OPERATOR'S OWN machine/network first, never from a CI runner or an
agent sandbox: those are datacenter-class egress and Cloudflare scores them far more aggressively
(confirmed 403 from such a sandbox on 2026-08-10). Per D-03 the pass bar is ONE clean paced
session, not the multi-day repetition .planning/research/SUMMARY.md Part 5 originally specified;
later reputation decay is a post-launch operational concern, not a phase gate.

Usage: uv run python scripts/spike_idx_access.py [--requests N] [--start YYYY-MM-DD]
                                                 [--resume] [--log PATH] [--fixtures-dir PATH]
    --requests defaults to 1250 (~5 years of trading days -- backfill scale).
    --resume skips dates already logged with outcome "ok".
    Ctrl-C is safe: the log is flushed per row; re-run with --resume.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path

from engine.config import Settings, load_settings
from engine.ingest.idx_fetch import (
    PACE_MAX_SECONDS,
    PACE_MIN_SECONDS,
    STOCK_SUMMARY_PATH,
    STOCK_SUMMARY_REFERER,
    CurlCffiFetcher,
    Fetcher,
    fetch_with_retry,
    pace,
)
from engine.ingest.result import (
    REASON_CHALLENGE,
    REASON_HTTP_ERROR,
    REASON_RETRIES_EXHAUSTED,
    FetchResult,
    Ok,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_LOG = Path(".planning/phases/02-idx-access-host-foundation/spike1-log.jsonl")
DEFAULT_FIXTURES = Path("engine/tests/fixtures")
DEFAULT_REQUESTS = 1250  # ~5y of trading days: backfill scale, roadmap criterion 1
CHALLENGE_PERSISTENCE_THRESHOLD = 3  # D-03: three consecutive exhausted-retry-budget dates is
# what "the challenge persists past cooldown" means operationally -- each single date already
# burned MAX_ATTEMPTS attempts / MAX_TOTAL_SECONDS wall clock (a real cooldown window) before
# being logged as anything other than "ok". Three in a row means the cooldown itself stopped
# working, which is the SUMMARY.md Part 5 fail condition D-03 kept even while relaxing the
# multi-day-repetition requirement to a single clean session.

FEED = "stock_summary"
FIXTURE_SUMMARY = "idx_stock_summary_sample.json"
FIXTURE_CHALLENGE = "idx_challenge_page.html"
FIXTURE_KEEP_RECORDS = 20  # GOV-02: the full 963-ticker payload would approach 1 MiB
CHALLENGE_BODY_MAX_CHARS = 200_000

# T-02-24: mask Cloudflare session tokens before any captured body ever touches disk. Key name
# is preserved (the group), only the value is replaced -- so a fixture reviewer can still see
# which token family was present without the token itself leaking into git history.
_TOKEN_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(__cf_bm=)[^;\"'\s]+"),
    re.compile(r"(_cfuvid=)[^;\"'\s]+"),
    re.compile(r"(cf_chl[a-z_]*=)[^;\"'\s]+"),
    re.compile(r"(cf_clearance=)[^;\"'\s]+"),
]


def candidate_dates(start: dt.date, count: int) -> list[dt.date]:
    # Weekend skip is a request-budget optimisation only. It is NOT a trading-day oracle --
    # DATA-08 (Phase 3) makes IHSG-row presence the authority. A holiday here simply logs a
    # no-data outcome.
    dates: list[dt.date] = []
    day = start
    while len(dates) < count:
        if day.weekday() < 5:
            dates.append(day)
        day -= dt.timedelta(days=1)
    return dates


def already_ok(log_path: Path) -> set[str]:
    if not log_path.exists():
        return set()
    ok: set[str] = set()
    with log_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if row.get("outcome") == "ok" and "date" in row:
                ok.add(row["date"])
    return ok


def redact_challenge_body(html: str) -> str:
    redacted = html
    for pattern in _TOKEN_PATTERNS:
        redacted = pattern.sub(r"\1REDACTED", redacted)
    return redacted[:CHALLENGE_BODY_MAX_CHARS]


def trim_summary_payload(payload: object, keep: int = FIXTURE_KEEP_RECORDS) -> dict[str, object]:
    if isinstance(payload, dict) and isinstance(payload.get("data"), list):
        data = payload["data"]
        original_len = len(data)
        trimmed: dict[str, object] = dict(payload)
        trimmed["data"] = data[:keep]
        trimmed["_fixture_note"] = (
            f"trimmed to {keep} of {original_len} records for GOV-02 (1 MiB); "
            "captured live during Spike 1"
        )
        return trimmed
    return {"_fixture_note": "unexpected payload shape", "raw": payload}


_OUTCOME_KEYS = ("ok", "challenge", "hard_block", "http_error", "exhausted")


def summarise(rows: list[dict[str, object]]) -> dict[str, object]:
    counts: dict[str, int] = dict.fromkeys(_OUTCOME_KEYS, 0)
    total = 0
    longest_streak = 0
    current_streak = 0
    for row in rows:
        total += 1
        outcome = row.get("outcome")
        if outcome in counts:
            counts[outcome] += 1  # type: ignore[index]
        if outcome == "ok":
            current_streak = 0
        else:
            current_streak += 1
            longest_streak = max(longest_streak, current_streak)
    summary: dict[str, object] = {"total": total, **counts}
    summary["longest_consecutive_failure_streak"] = longest_streak
    return summary


def verdict(summary: dict[str, object]) -> str:
    ok = summary.get("ok", 0)
    streak = summary.get("longest_consecutive_failure_streak", 0)
    # D-03: zero successes cannot pass; a streak at/past the persistence threshold means the
    # Cloudflare challenge outlasted the retry wrapper's own cooldown window three dates running.
    if ok == 0 or (isinstance(streak, int) and streak >= CHALLENGE_PERSISTENCE_THRESHOLD):
        return "FAIL"
    return "PASS"


def _classify_outcome(result: FetchResult) -> tuple[str, str]:
    if isinstance(result, Ok):
        return "ok", "ok"
    reason = result.reason
    if reason == REASON_RETRIES_EXHAUSTED:
        return "exhausted", reason
    if reason == REASON_CHALLENGE:
        return "challenge", reason
    if reason.startswith(REASON_HTTP_ERROR):
        return "http_error", reason
    # REASON_NON_JSON and any other unclassified reason is a hard, non-retriable block.
    return "hard_block", reason


def _cf_ray_edge(fetcher: object) -> str | None:
    headers = getattr(fetcher, "last_response_headers", None)
    if not headers:
        return None
    for key in ("cf-ray", "Cf-Ray", "CF-RAY"):
        value = headers.get(key)
        if value:
            return value[-3:]
    return None


def _write_summary_fixture(fixtures_dir: Path, payload: object) -> None:
    path = fixtures_dir / FIXTURE_SUMMARY
    path.write_text(
        json.dumps(trim_summary_payload(payload, keep=FIXTURE_KEEP_RECORDS), indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _write_challenge_fixture(fixtures_dir: Path, body: str) -> None:
    path = fixtures_dir / FIXTURE_CHALLENGE
    path.write_text(redact_challenge_body(body), encoding="utf-8", newline="\n")


def _default_fetcher_factory(settings: Settings) -> Fetcher:
    return CurlCffiFetcher(base_url=settings.base_url)


# Module-level seams the test suite monkeypatches -- no network access and no real wall-clock
# sleep offline. main() reads these through the module attribute, never a bound local, so a
# monkeypatch after import still takes effect.
FETCHER_FACTORY: Callable[[Settings], Fetcher] = _default_fetcher_factory
SLEEP: Callable[[float], None] = time.sleep


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="spike_idx_access.py",
        description=(
            "Spike 1 (roadmap criterion 1): paced, resumable IDX access durability run. "
            "Per D-01, run this from the operator's own machine/network, never a CI runner "
            "or agent sandbox."
        ),
    )
    parser.add_argument(
        "--requests", type=int, default=DEFAULT_REQUESTS, help="backfill-scale request count"
    )
    parser.add_argument(
        "--start", type=str, default=None, help="YYYY-MM-DD to walk backwards from (default: today)"
    )
    parser.add_argument(
        "--resume", action="store_true", help="skip dates already logged with outcome 'ok'"
    )
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG, help="JSONL evidence log path")
    parser.add_argument(
        "--fixtures-dir", type=Path, default=DEFAULT_FIXTURES, help="captured fixture directory"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="offline/test mode -- use a placeholder egress label instead of loading .env",
    )
    return parser.parse_args(argv)


def _resolve_settings(dry_run: bool) -> Settings:
    if dry_run:
        return Settings(egress_label="dry-run")
    # D-01: a missing .env fails here, before any request is issued.
    return load_settings()


def main(argv: list[str]) -> int:  # noqa: C901 -- single linear run loop, splitting hurts readability
    args = _parse_args(argv[1:])
    settings = _resolve_settings(args.dry_run)

    start_date = dt.date.fromisoformat(args.start) if args.start else dt.date.today()
    dates = candidate_dates(start_date, args.requests)
    skip = already_ok(args.log) if args.resume else set()
    pending = [d for d in dates if d.isoformat() not in skip]

    est_minutes = args.requests * (PACE_MIN_SECONDS + PACE_MAX_SECONDS) / 2 / 60
    print(
        f"Spike 1 -- egress_label={settings.egress_label} requests={args.requests} "
        f"pending={len(pending)} est_wall_clock_minutes~={est_minutes:.1f}"
    )
    print(
        "D-01: run from the OPERATOR'S OWN machine/network. A datacenter-class egress "
        "(CI runner, agent sandbox, hyperscaler VM) produces a false FAIL here."
    )

    fetcher = FETCHER_FACTORY(settings)
    args.log.parent.mkdir(parents=True, exist_ok=True)
    args.fixtures_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, object]] = []
    captured_summary = False
    captured_challenge = False
    mode = "a" if args.resume else "w"

    try:
        with args.log.open(mode, encoding="utf-8", newline="\n") as log_f:
            for i, date in enumerate(pending):
                path = f"{STOCK_SUMMARY_PATH}?length=-1&start=0&date={date:%Y%m%d}"
                t0 = time.monotonic()
                result = fetch_with_retry(
                    fetcher, path, referer_page=STOCK_SUMMARY_REFERER, feed=FEED
                )
                elapsed = time.monotonic() - t0
                outcome, reason = _classify_outcome(result)

                row: dict[str, object] = {
                    "ts": dt.datetime.now(dt.UTC).isoformat(),
                    "egress_label": settings.egress_label,
                    "date": date.isoformat(),
                    "outcome": outcome,
                    "reason": reason,
                    "elapsed_s": elapsed,
                    "cf_ray_edge": _cf_ray_edge(fetcher),
                }
                rows.append(row)
                log_f.write(json.dumps(row) + "\n")
                log_f.flush()

                if outcome == "ok" and not captured_summary and isinstance(result, Ok):
                    _write_summary_fixture(args.fixtures_dir, result.data)
                    captured_summary = True

                if outcome in ("challenge", "hard_block") and not captured_challenge:
                    body = getattr(fetcher, "last_response_text", None)
                    if body:
                        _write_challenge_fixture(args.fixtures_dir, body)
                        captured_challenge = True

                if i < len(pending) - 1:
                    pace(sleep=SLEEP)

            summary = summarise(rows)
            result_verdict = verdict(summary)
            summary_row: dict[str, object] = {
                "ts": dt.datetime.now(dt.UTC).isoformat(),
                "row_type": "summary",
                **summary,
                "verdict": result_verdict,
            }
            log_f.write(json.dumps(summary_row) + "\n")
            log_f.flush()
    except KeyboardInterrupt:
        print("Interrupted -- re-run with --resume to continue")
        return 130

    print(f"VERDICT: {result_verdict}")
    print(summary)
    return 0 if result_verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
