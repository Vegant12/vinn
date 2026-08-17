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
    -- Phase 4 / DATA-07: the rights subscription price. TERP = (P_cum*N + PR*M)/(N+M) is
    -- uncomputable without it, and a ratio-only fallback is systematically wrong for every
    -- real rights issue (04-RESEARCH Pitfall 1). RIGHTS-only, mirroring cash_amount/DIVIDEND.
    subscription_price NUMERIC(18,4),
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
               OR (ratio_old_shares IS NOT NULL AND ratio_new_shares IS NOT NULL)),
    CONSTRAINT subscription_price_required_for_rights
        CHECK (action_type <> 'RIGHTS' OR subscription_price IS NOT NULL)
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

-- Phase 4 / IND-01..04. DERIVED, not ingested -- but it follows the same fact-table
-- conventions as every Phase 3 table (source/as_of NOT NULL, composite natural-key PK,
-- BRIN on ts) so one set of rules covers the whole schema.
-- D-06: TYPED COLUMNS, not the blueprint's JSONB payload. 7 tickers x ~1,250 trading days
-- is ~8,750 rows; typed columns give Phase 5's trigger engine `WHERE rsi14 > 70` instead
-- of JSONB key extraction on every trigger evaluation.
CREATE TABLE IF NOT EXISTS indicators (
    ticker      TEXT NOT NULL,
    ts          DATE NOT NULL,
    -- IND-03: the compute-plane version that produced this row. NOT NULL with no default --
    -- an unversioned indicator row is indistinguishable from a stale one.
    engine_ver  TEXT NOT NULL,
    -- trend (blueprint 7.1)
    sma20       NUMERIC(18,4),
    sma50       NUMERIC(18,4),
    sma200      NUMERIC(18,4),
    ema12       NUMERIC(18,4),
    ema26       NUMERIC(18,4),
    macd        NUMERIC(18,4),
    macd_signal NUMERIC(18,4),
    macd_hist   NUMERIC(18,4),
    -- momentum
    rsi14       NUMERIC(12,6),
    stoch_k     NUMERIC(12,6),
    stoch_d     NUMERIC(12,6),
    roc20       NUMERIC(12,6),
    -- volatility
    atr14           NUMERIC(18,4),
    bb_upper        NUMERIC(18,4),
    bb_mid          NUMERIC(18,4),
    bb_lower        NUMERIC(18,4),
    realized_vol60  NUMERIC(12,6),   -- annualized stdev of daily log returns, 60 trading days
    -- volume
    vol_ma20    NUMERIC(20,2),
    vol_ratio   NUMERIC(12,6),
    obv         BIGINT,
    -- IND-02: MEDIAN of IDX-REPORTED turnover over 20 trading days. Never close*volume
    -- (CLAUDE.md §0 finding 1), and never the adjusted series -- turnover is already
    -- cash-denominated and invariant under a share-count adjustment.
    adtv20_idr      BIGINT,
    -- D-07: fixed, source-tagged provenance constant rather than a per-row provenance
    -- column. Exactly one computation path exists; a per-row column would imply a branch
    -- that does not. Add one the day a fallback path is introduced, not before.
    adtv20_source   TEXT,
    -- structure
    pivot_high          NUMERIC(18,4),   -- Williams fractal k=2; NULL when this bar is not a pivot
    pivot_low           NUMERIC(18,4),
    dist_to_sma200_pct  NUMERIC(12,6),
    high_52w            NUMERIC(18,4),
    low_52w             NUMERIC(18,4),
    source      TEXT NOT NULL,
    as_of       DATE NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, ts),
    CONSTRAINT adtv20_provenance_complete CHECK ((adtv20_idr IS NULL) = (adtv20_source IS NULL)),
    CONSTRAINT adtv20_source_known CHECK (adtv20_source IS NULL OR adtv20_source = 'MEDIAN_OF_IDX_REPORTED_VALUE')
);
CREATE INDEX IF NOT EXISTS indicators_ts_brin ON indicators USING BRIN (ts);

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
--   indicators                        -> 04-05/06

-- Phase 4 additive migrations. infra/schema.sql is re-applied idempotently on every run
-- (engine/etl/db.apply_schema), and CREATE TABLE IF NOT EXISTS is a no-op against a table
-- that already exists -- so a column added to a table body above never reaches a database
-- created before this phase. These statements are how it actually lands. They are written
-- to be safe to run any number of times.
ALTER TABLE corporate_actions ADD COLUMN IF NOT EXISTS subscription_price NUMERIC(18,4);
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'subscription_price_required_for_rights') THEN
        ALTER TABLE corporate_actions
            ADD CONSTRAINT subscription_price_required_for_rights
            CHECK (action_type <> 'RIGHTS' OR subscription_price IS NOT NULL);
    END IF;
END $$;
