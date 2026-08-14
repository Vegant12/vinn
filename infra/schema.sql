-- infra/schema.sql -- Phase 3 fact tables. Plain PostgreSQL 18 (D-05), NOT
-- TimescaleDB (CLAUDE.md §4). Apply with: psql "$IDX_POSTGRES_DSN" -f infra/schema.sql

CREATE TABLE IF NOT EXISTS ohlcv (
    ticker      TEXT NOT NULL,
    ts          DATE NOT NULL,
    open        NUMERIC(18,4) NOT NULL,
    high        NUMERIC(18,4) NOT NULL,
    low         NUMERIC(18,4) NOT NULL,
    close       NUMERIC(18,4) NOT NULL,
    prev_close  NUMERIC(18,4),
    volume      BIGINT NOT NULL,
    value       BIGINT NOT NULL,   -- DATA-02: IDX-REPORTED IDR turnover, never close*volume
    frequency   BIGINT,            -- DATA-02: IDX-reported trade count
    listed_shares BIGINT,
    adj_factor  NUMERIC(18,8),     -- NULL until Phase 4 / DATA-06 computes it. No 1.0 default:
                                   -- a default would make an unadjusted row look adjusted.
    source      TEXT NOT NULL,
    as_of       DATE NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, ts)
);
CREATE INDEX IF NOT EXISTS ohlcv_ts_brin ON ohlcv USING BRIN (ts);

CREATE TABLE IF NOT EXISTS flow (
    ticker       TEXT NOT NULL,
    ts           DATE NOT NULL,
    foreign_buy  BIGINT,
    foreign_sell BIGINT,
    foreign_net  BIGINT GENERATED ALWAYS AS (foreign_buy - foreign_sell) STORED,
    source       TEXT NOT NULL,
    as_of        DATE NOT NULL,
    ingested_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, ts)
);

-- DATA-08: IHSG is a first-class series and the trading-day oracle. Close-only by source
-- (DigitalStatistic/GetApiData returns closes, not OHLC) -- so it gets its own table rather
-- than fake OHLC rows in ohlcv.
CREATE TABLE IF NOT EXISTS index_daily (
    index_code  TEXT NOT NULL,     -- 'COMPOSITE' == IHSG
    ts          DATE NOT NULL,
    close       NUMERIC(18,4) NOT NULL,
    source      TEXT NOT NULL,
    as_of       DATE NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (index_code, ts)
);

-- DATA-08: "was this a trading day?" is answered by row presence, never a weekday calculation.
CREATE OR REPLACE VIEW trading_days AS
    SELECT ts FROM index_daily WHERE index_code = 'COMPOSITE';

CREATE TABLE IF NOT EXISTS ticker_flags (
    ticker            TEXT NOT NULL,
    ts                DATE NOT NULL,
    uma               BOOLEAN NOT NULL DEFAULT FALSE,
    suspended         BOOLEAN NOT NULL DEFAULT FALSE,
    special_notation  TEXT[] NOT NULL DEFAULT '{}',  -- DATA-10: a SET of codes, never a raw string
    full_call_auction BOOLEAN NOT NULL DEFAULT FALSE,
    listing_board     TEXT,
    auto_rejection_regime TEXT,    -- DATA-11: regime id from policy/auto_rejection_regimes.yml
    limit_hit         TEXT CHECK (limit_hit IN ('NONE', 'ARA', 'ARB')),
    source            TEXT NOT NULL,
    as_of             DATE NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, ts)
);

CREATE TABLE IF NOT EXISTS announcements (
    id           TEXT PRIMARY KEY,   -- DATA-14: sha256(url + title)
    ticker       TEXT NOT NULL,
    published_at TIMESTAMPTZ NOT NULL,
    title        TEXT NOT NULL,
    url          TEXT NOT NULL,
    category     TEXT,
    attachments  JSONB NOT NULL DEFAULT '[]'::jsonb,
    raw          JSONB,
    source       TEXT NOT NULL,
    as_of        DATE NOT NULL,
    ingested_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS announcements_ticker_published
    ON announcements (ticker, published_at DESC);

CREATE TABLE IF NOT EXISTS corporate_actions (
    id            TEXT PRIMARY KEY,  -- sha256(ticker|action_type|ex_date|source)
    ticker        TEXT NOT NULL,
    action_type   TEXT NOT NULL CHECK (action_type IN
                    ('DIVIDEND','SPLIT','REVERSE_SPLIT','RIGHTS','BONUS','WARRANT','MERGER')),
    cum_date      DATE,
    ex_date       DATE,
    record_date   DATE,
    payment_date  DATE,
    -- DATA-05: structured integer pair, never a free-text ratio column. Blueprint is stale here.
    ratio_old_shares INTEGER CHECK (ratio_old_shares > 0),
    ratio_new_shares INTEGER CHECK (ratio_new_shares > 0),
    cash_amount   NUMERIC(18,4),
    ratio_confidence TEXT CHECK (ratio_confidence IN ('high','medium','manual')),
    evidence      TEXT,              -- matched snippet or operator note (D-07/D-08)
    raw           JSONB,
    source        TEXT NOT NULL,
    as_of         DATE NOT NULL,
    ingested_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ratio_pair_complete
        CHECK ((ratio_old_shares IS NULL) = (ratio_new_shares IS NULL)),
    CONSTRAINT ratio_required_for_share_actions
        CHECK (action_type NOT IN ('SPLIT','REVERSE_SPLIT','RIGHTS','BONUS')
               OR (ratio_old_shares IS NOT NULL AND ratio_new_shares IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS financials (
    ticker       TEXT NOT NULL,
    period       TEXT NOT NULL,   -- '2025FY' | '2025Q1' | '2025Q2' | '2025Q3'
    statement    TEXT NOT NULL CHECK (statement IN ('IS','BS','CF','RATIO')),
    payload      JSONB NOT NULL,  -- DATA-13: values already magnitude-normalized at ingest
    xbrl_format  TEXT CHECK (xbrl_format IN ('inline_html','classic_instance')),
    unmapped_tags JSONB NOT NULL DEFAULT '[]'::jsonb,  -- visible gap, never a silent drop
    filed_at     TIMESTAMPTZ,
    source       TEXT NOT NULL,
    as_of        DATE NOT NULL,
    ingested_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, period, statement)
);

CREATE TABLE IF NOT EXISTS ownership (
    ticker        TEXT NOT NULL,
    period        DATE NOT NULL,   -- KSEI month-end
    local_shares  BIGINT,
    foreign_shares BIGINT,
    total_shares  BIGINT,
    local_pct     NUMERIC(9,4),
    foreign_pct   NUMERIC(9,4),
    breakdown     JSONB NOT NULL DEFAULT '{}'::jsonb,  -- full KSEI category split
    source        TEXT NOT NULL,
    as_of         DATE NOT NULL,
    ingested_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, period)
);

CREATE TABLE IF NOT EXISTS macro (
    series_id   TEXT NOT NULL,   -- 'BI_RATE' | 'USDIDR_BUY' | 'USDIDR_SELL'
    ts          DATE NOT NULL,
    value       NUMERIC(18,6) NOT NULL,
    source      TEXT NOT NULL,
    as_of       DATE NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (series_id, ts)
);

-- DATA-17 job-level idempotency. Purpose-built for per-source ETL; the blueprint's run_log
-- (pipeline/tickers[]/status) is the Phase 6/7 daily-brief log and is NOT reused here.
CREATE TABLE IF NOT EXISTS etl_run_log (
    source       TEXT NOT NULL,  -- 'ohlcv_flow'|'ihsg'|'ticker_flags'|'announcements'
                                 -- |'ownership'|'macro'|'financials'|'corporate_actions'|'reconcile'
    run_key      TEXT NOT NULL,  -- 'YYYY-MM-DD' daily | 'YYYY-MM' monthly | 'TICKER:YYYY:tw3'
    status       TEXT NOT NULL CHECK (status IN ('OK','PARTIAL','FAILED','STALE')),
    started_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at  TIMESTAMPTZ,
    rows_written INTEGER NOT NULL DEFAULT 0,
    detail       JSONB,
    PRIMARY KEY (source, run_key)
);

-- DATA-18: divergence is reported as a NUMBER and stored, never a silent pass/fail.
CREATE TABLE IF NOT EXISTS price_reconciliation (
    ticker         TEXT NOT NULL,
    ts             DATE NOT NULL,
    alt_source     TEXT NOT NULL,   -- 'YFINANCE'
    idx_close      NUMERIC(18,4),
    alt_close      NUMERIC(18,4),
    divergence_pct NUMERIC(12,6),
    checked_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, ts, alt_source)
);

-- CLAUDE.md §4: the TimescaleDB upgrade path stays one SQL statement away, behind an
-- extension check. This block intentionally converts nothing.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'timescaledb') THEN
        RAISE NOTICE 'timescaledb detected but hypertable conversion is deliberately NOT applied '
                     '(CLAUDE.md §4: 1.1M rows does not need it). To upgrade, run '
                     'SELECT create_hypertable(''ohlcv'', ''ts'', migrate_data => true);';
    END IF;
END $$;

-- Every table above is created idempotently, so re-applying this file is a no-op.
--
-- Table ownership by plan (which plan writes to each table):
--   ohlcv, flow              -> 03-05
--   index_daily               -> 03-06
--   ticker_flags               -> 03-07
--   announcements               -> 03-08
--   ownership                    -> 03-09
--   macro                         -> 03-10
--   financials                     -> 03-11
--   corporate_actions               -> 03-12
--   price_reconciliation             -> 03-13
--   etl_run_log                       -> 03-04
