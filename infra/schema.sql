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
                                 -- Phase 11 adds two COMPUTE sources (not ingested feeds), so a
                                 -- failed recompute degrades the brief exactly the way a failed
                                 -- fetch does: |'adjust'|'indicators'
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

-- Phase 5 / TRIG-01..07, RISK-01..06. DERIVED like `indicators`, and following the same
-- fact-table conventions (source/as_of NOT NULL, composite natural-key PK, BRIN on ts).
-- D-06: typed columns for everything ever queried by value; `evidence` stays JSONB because
-- the 17 rules have 17 heterogeneous payload shapes and nothing queries an evidence sub-field.
-- D-07: trigger_runs writes one row per EVALUATED date even when nothing fired, so "ran and
-- found nothing" is distinguishable from "never ran" -- OPS-03/OPS-04 need that, and TRIG-06's
-- quiet-day rate needs it as an honest denominator.
CREATE TABLE IF NOT EXISTS trigger_runs (
    ts                DATE NOT NULL,
    tickers_evaluated INTEGER NOT NULL CHECK (tickers_evaluated >= 0),
    -- UNMUTED fired triggers only. This is TRIG-06's numerator input: trigger_count = 0 is a
    -- quiet day. muted_count and unevaluable_count are tracked separately so neither a mute
    -- nor a missing data feed can manufacture one.
    trigger_count     INTEGER NOT NULL CHECK (trigger_count >= 0),
    muted_count       INTEGER NOT NULL CHECK (muted_count >= 0),
    unevaluable_count INTEGER NOT NULL CHECK (unevaluable_count >= 0),
    ruleset_ver       TEXT NOT NULL,
    source            TEXT NOT NULL,
    as_of             DATE NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ts)
);
CREATE INDEX IF NOT EXISTS trigger_runs_ts_brin ON trigger_runs USING BRIN (ts);

-- TRIG-01/02/03/07. One row per rule that actually fired. T_AUTO_REJECT is the 17th id and is
-- deliberately distinct from T_MOVE/T_GAP (TRIG-02). `always_escalates` is denormalized so
-- Phase 6's brief can `WHERE always_escalates` with no Python import coupling (TRIG-03).
CREATE TABLE IF NOT EXISTS triggers (
    ticker            TEXT NOT NULL,
    ts                DATE NOT NULL,
    trigger_id        TEXT NOT NULL CHECK (trigger_id IN (
                          'T_MOVE','T_GAP','T_VOLUME','T_VALUE_DRY','T_ZONE_IN','T_STOP',
                          'T_TARGET','T_MA_CROSS','T_RSI','T_ANNOUNCE','T_FILING','T_CA',
                          'T_FLAG','T_MACRO','T_COMMODITY','T_STALE','T_AUTO_REJECT')),
    trigger_class     TEXT NOT NULL CHECK (trigger_class IN (
                          'Price','Volume','Liquidity','Level','Technical','Corporate',
                          'Risk','Macro','Hygiene')),
    always_escalates  BOOLEAN NOT NULL,
    muted             BOOLEAN NOT NULL DEFAULT FALSE,
    evidence          JSONB NOT NULL,
    ruleset_ver       TEXT NOT NULL,
    source            TEXT NOT NULL,
    as_of             DATE NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, ts, trigger_id),
    -- Blueprint 7.2 HARD RULE + D-09: an always-escalating trigger cannot be suppressed.
    -- Enforced here as well as in engine/schema/trigger.py so a future writer that bypasses
    -- the Pydantic model still cannot store the forbidden state.
    CONSTRAINT always_escalating_is_never_muted CHECK (NOT (always_escalates AND muted))
);
CREATE INDEX IF NOT EXISTS triggers_ts_brin ON triggers USING BRIN (ts);

-- RISK-01..06. No header table: PASS is itself a written row (RISK-06, "a verdict, not an
-- opinion"), so every (check_id, subject) pair writes on every evaluated date regardless of
-- outcome and there is no quiet-day concept to record separately.
-- Phase 17 (2026-10-02): 'single_position', 'sector', 'top5_concentration' are RETIRED check ids. They stay in
-- the CHECK list, and the grandfathered column + grandfathered_only_warns constraint stay, so historical rows
-- remain valid (D-05). Live code writes only liquidity / ticker_flag / correlated_cluster; see
-- engine/schema/risk_verdict.py::RETIRED_CHECK_IDS.
CREATE TABLE IF NOT EXISTS risk_verdicts (
    ts             DATE NOT NULL,
    check_id       TEXT NOT NULL CHECK (check_id IN (
                       'single_position','sector','top5_concentration','liquidity',
                       'ticker_flag','correlated_cluster')),
    -- ticker for per-ticker checks, sector name for the sector check, 'BOOK' for whole-book
    -- checks. Never NULL -- a NULL subject is indistinguishable from a missing row.
    subject        TEXT NOT NULL,
    verdict        TEXT NOT NULL CHECK (verdict IN ('PASS','WARN','BLOCK')),
    limit_value    TEXT,
    observed_value TEXT,
    grandfathered  BOOLEAN NOT NULL DEFAULT FALSE,
    evidence       JSONB NOT NULL,
    ruleset_ver    TEXT NOT NULL,
    source         TEXT NOT NULL,
    as_of          DATE NOT NULL,
    ingested_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ts, check_id, subject),
    -- RISK-04: a grandfathered breach WARNS. A grandfathered BLOCK or PASS is incoherent.
    CONSTRAINT grandfathered_only_warns CHECK (NOT grandfathered OR verdict = 'WARN')
);
CREATE INDEX IF NOT EXISTS risk_verdicts_ts_brin ON risk_verdicts USING BRIN (ts);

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
--   trigger_runs, triggers            -> 05-01 (DDL) / 05-06 (writer)
--   risk_verdicts                     -> 05-01 (DDL) / 05-08 (writer)
--   fundamental_ratios                -> 999.1-02 (DDL) / 999.1-05 (writer)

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

-- Phase 999.1 / D-04(c). DERIVED, not ingested. Follows the same fact-table conventions as
-- `indicators` (source/as_of NOT NULL, composite natural-key PK, engine_ver NOT NULL with no
-- default) but is PERIOD-cadence like `financials`, not daily-cadence -- these ratios move
-- once per filing, not once per trading day.
--
-- Why a SEPARATE table rather than extra keys inside financials' statement='RATIO' payload:
-- Phase 3's XBRL ETL upserts `financials` rows on every re-ingest (engine/etl/financials.py
-- via db.upsert_many, ON CONFLICT (ticker, period, statement) DO UPDATE). A compute-plane
-- writer sharing that row means whichever writer ran last wins, silently. That is exactly the
-- dual-write CLAUDE.md forbids: every fact has exactly one authoritative home.
--
-- Why EAV (one row per ratio) rather than a typed column per ratio, deviating from the
-- `indicators` D-06 typed-column choice: CONTEXT.md D-01/D-02 require that adding a future
-- ratio is a git-diffable edit to policy/fundamental-ratios.yml. A typed column per ratio
-- makes every new ratio an ALTER TABLE plus a schema-module edit -- the "redesign, not a
-- config change" outcome D-01 rules out. The row count is tiny (7 tickers x ~20 periods x ~4
-- ratios is under 600 rows), so the `indicators` performance rationale for typed columns
-- (WHERE rsi14 > 70 instead of JSONB extraction on every trigger evaluation) does not apply:
-- nothing filters ratios by value.
CREATE TABLE IF NOT EXISTS fundamental_ratios (
    ticker      TEXT NOT NULL,
    period      TEXT NOT NULL,        -- '2025FY' | '2025Q1' | ... same vocabulary as financials.period
    ratio_key   TEXT NOT NULL,        -- 'net_interest_margin' | 'casa_ratio' | 'credit_cost' | 'net_gearing'
    -- NULL when an input was absent or the denominator was zero. A NULL here is a VISIBLE gap
    -- paired with a non-empty missing_inputs, never a fabricated zero.
    value       NUMERIC(24,10),
    -- The item_keys (or any_of group labels) that could not be resolved for this ticker and
    -- period. '[]' means the ratio computed cleanly. This is DATA-12's unmapped_tags
    -- discipline applied to the compute plane: a gap is a typed value, never an omitted key.
    missing_inputs JSONB NOT NULL DEFAULT '[]'::jsonb,
    -- RATIO_ENGINE_VER at compute time. NOT NULL with no default -- an unversioned ratio row
    -- is indistinguishable from a stale one (IND-03's rule, applied here).
    engine_ver  TEXT NOT NULL,
    source      TEXT NOT NULL,
    as_of       DATE NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, period, ratio_key),
    -- A value with an empty gap list, or no value with a named reason. Never both, never neither.
    CONSTRAINT ratio_value_gap_exclusive CHECK (
        (value IS NOT NULL AND missing_inputs = '[]'::jsonb)
        OR (value IS NULL AND missing_inputs <> '[]'::jsonb)
    )
);
CREATE INDEX IF NOT EXISTS fundamental_ratios_ticker_key
    ON fundamental_ratios (ticker, ratio_key);

-- Phase 19 / DATA-19: manual_kpis
-- Operator-entered disclosed KPIs that are not XBRL facts (CBDK marketing sales, SEED-002).
-- git ledger/manual_kpis.jsonl is authoritative; this table is a derived cache loaded by
-- `python -m engine.etl.manual_kpis` (no dual-write). Read by idx-data `get_manual_kpis`.
-- Cloud Run's read role is covered by scripts/provision_cloud_run_db_role.py's
-- GRANT SELECT ON ALL TABLES + ALTER DEFAULT PRIVILEGES (no per-table grant here).
CREATE TABLE IF NOT EXISTS manual_kpis (
    ticker         TEXT NOT NULL,
    kpi_key        TEXT NOT NULL,
    period         TEXT NOT NULL,          -- '2026Q2' | '2026FY', same vocabulary as financials.period
    basis          TEXT NOT NULL,
    value          NUMERIC(24,6) NOT NULL,
    unit           TEXT NOT NULL,
    disclosed_on   DATE NOT NULL,
    source_title   TEXT NOT NULL,
    source_url     TEXT NOT NULL,
    entered_at     TIMESTAMPTZ NOT NULL,
    entered_reason TEXT NOT NULL,
    source         TEXT NOT NULL,
    as_of          DATE NOT NULL,          -- = disclosed_on: the date the fact became known
    ingested_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, kpi_key, period),
    -- D-03: cumulative/YTD values are rejected upstream; the table refuses them too.
    CONSTRAINT manual_kpis_basis_known CHECK (basis IN ('discrete_quarter', 'point_in_time'))
);
CREATE INDEX IF NOT EXISTS manual_kpis_ticker_period ON manual_kpis (ticker, period DESC);

-- Phase 20 / TA-01: ta_pivots
-- Confirmed k=2 Williams fractal pivots per (ticker, timeframe). DERIVED data, recomputable from
-- ohlcv + adj_factor (no dual-write: ohlcv/corporate_actions stay authoritative). indicators and
-- its pivot_high/pivot_low columns are deliberately untouched (D-01).
-- As-of consumers read ONLY through engine.ta.store.pivots_as_of, which filters on
-- confirmed_date <= as_of (D-03). formation_date is identity, never an as-of key.
-- price is on the adjusted basis at write time; engine.ta.store.write_ta_pivots replaces a
-- ticker's whole set on every run so an adj_factor recompute cannot leave stale prices.
-- computed_as_of is write bookkeeping (the data date the set was computed from), NOT the
-- consumer's as-of -- named so nobody filters on it by mistake.
-- Weekly/monthly bars are NOT stored (D-07); only pivots are persisted.
CREATE TABLE IF NOT EXISTS ta_pivots (
    ticker          TEXT NOT NULL,
    timeframe       TEXT NOT NULL,
    formation_date  DATE NOT NULL,
    kind            TEXT NOT NULL,
    confirmed_date  DATE NOT NULL,
    price           NUMERIC(18,4) NOT NULL,
    -- TA-23: the TA version that produced this row. NOT NULL with no default -- an unversioned
    -- pivot row is indistinguishable from a stale one.
    ta_engine_ver   TEXT NOT NULL,
    source          TEXT NOT NULL,
    computed_as_of  DATE NOT NULL,
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, timeframe, formation_date, kind),
    CONSTRAINT ta_pivots_timeframe_known CHECK (timeframe IN ('daily', 'weekly', 'monthly')),
    CONSTRAINT ta_pivots_kind_known CHECK (kind IN ('high', 'low')),
    CONSTRAINT ta_pivots_confirmed_after_formation CHECK (confirmed_date > formation_date)
);
CREATE INDEX IF NOT EXISTS ta_pivots_confirmed ON ta_pivots (ticker, timeframe, confirmed_date);
