-- Схема БД системы оценки эмитентов
-- База данных: emitent_scoring

-- Расширения
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Справочник эмитентов
CREATE TABLE IF NOT EXISTS emitents (
    inn             VARCHAR(12)  PRIMARY KEY,
    ogrn            VARCHAR(13),
    name            TEXT,
    status          VARCHAR(50),  -- ACTIVE, LIQUIDATED и т.д.
    created_at      TIMESTAMP    DEFAULT NOW(),
    updated_at      TIMESTAMP    DEFAULT NOW()
);

-- Признаки из DaData (ЕГРЮЛ через API)
CREATE TABLE IF NOT EXISTS dadata_features (
    inn                     VARCHAR(12)  PRIMARY KEY,
    opf_short               VARCHAR(50),
    opf_code                VARCHAR(20),
    okved_main              VARCHAR(20),
    okved_type              VARCHAR(10),
    okved_section           VARCHAR(10),
    region                  VARCHAR(100),
    city                    VARCHAR(100),
    fias_level              INTEGER,
    address_qc              INTEGER,
    bad_address             SMALLINT,
    branch_count            INTEGER,
    company_age_years       NUMERIC(6,1),
    director_tenure_years   NUMERIC(6,1),
    is_active               SMALLINT,
    is_liquidating          SMALLINT,
    is_bankrupt             SMALLINT,
    collected_at            TIMESTAMP    DEFAULT NOW()
);

-- Признаки из Федресурса (банкротства)
CREATE TABLE IF NOT EXISTS fedresurs_features (
    inn                         VARCHAR(12)  PRIMARY KEY,
    fedresurs_found             SMALLINT,
    fedresurs_total             INTEGER,
    fedresurs_has_active_case   SMALLINT,
    fedresurs_watching          SMALLINT,
    fedresurs_bankruptcy_proc   SMALLINT,
    fedresurs_terminated        SMALLINT,
    collected_at                TIMESTAMP    DEFAULT NOW()
);

-- Признаки из ЕГРЮЛ ФНС
CREATE TABLE IF NOT EXISTS egrul_features (
    inn                 VARCHAR(12)  PRIMARY KEY,
    egrul_found         SMALLINT,
    egrul_kpp           VARCHAR(20),
    egrul_kpp_prefix    INTEGER,
    egrul_reg_date      VARCHAR(20),
    egrul_region        VARCHAR(100),
    egrul_entity_type   VARCHAR(10),
    egrul_total_records INTEGER,
    egrul_has_multiple  SMALLINT,
    egrul_age_years     NUMERIC(6,1),
    collected_at        TIMESTAMP    DEFAULT NOW()
);

-- Дебиторская задолженность (с поддержкой исторических периодов)
CREATE TABLE IF NOT EXISTS dz_data (
    inn         VARCHAR(12)  NOT NULL,
    period      DATE         NOT NULL,
    sold        NUMERIC(18,2),
    paid        NUMERIC(18,2),
    debt_end    NUMERIC(18,2),
    debt_start  NUMERIC(18,2),
    PRIMARY KEY (inn, period)
);

-- ДЗ по срокам (с поддержкой исторических периодов)
CREATE TABLE IF NOT EXISTS dz_terms (
    inn             VARCHAR(12)  NOT NULL,
    period          DATE         NOT NULL,
    debt_0_90       NUMERIC(18,2),
    debt_over_90    NUMERIC(18,2),
    bad_debt        NUMERIC(18,2),  
    bad_debt_rate   NUMERIC(8,4),  
    has_bad_debt    SMALLINT,      
    PRIMARY KEY (inn, period)
);

-- Витрину признаков feature_store создаёт db/loader.py из готового CSV,
-- поэтому набор колонок здесь не дублируется.

-- Финансовая отчётность из ГИР БО (по годам)
CREATE TABLE IF NOT EXISTS girbo_features (
    inn                 VARCHAR(12)  NOT NULL,
    period              INTEGER      NOT NULL,
    girbo_found         SMALLINT,
    girbo_org_id        BIGINT,
    girbo_revenue       DOUBLE PRECISION,
    girbo_cost          DOUBLE PRECISION,
    girbo_gross_profit  DOUBLE PRECISION,
    girbo_sales_profit  DOUBLE PRECISION,
    girbo_net_profit    DOUBLE PRECISION,
    girbo_assets        DOUBLE PRECISION,
    girbo_non_current   DOUBLE PRECISION,
    girbo_current       DOUBLE PRECISION,
    girbo_equity        DOUBLE PRECISION,
    girbo_lt_debt       DOUBLE PRECISION,
    girbo_st_debt       DOUBLE PRECISION,
    girbo_receivables   DOUBLE PRECISION,
    girbo_payables      DOUBLE PRECISION,
    girbo_roa           DOUBLE PRECISION,
    girbo_current_ratio DOUBLE PRECISION,
    girbo_equity_ratio  DOUBLE PRECISION,
    PRIMARY KEY (inn, period)
);

-- Открытые данные ФНС (Прозрачный бизнес)
CREATE TABLE IF NOT EXISTS pb_features (
    inn              VARCHAR(12) PRIMARY KEY,
    pb_has_arrear    INTEGER DEFAULT 0,
    pb_arrear_total  DOUBLE PRECISION,
    pb_has_offense   INTEGER DEFAULT 0,
    pb_offense_count INTEGER DEFAULT 0,
    pb_revenue       DOUBLE PRECISION,
    pb_expense       DOUBLE PRECISION,
    pb_profit        DOUBLE PRECISION,
    pb_fin_year      VARCHAR(4),
    pb_taxpaysum     DOUBLE PRECISION,
    pb_tax_nds       DOUBLE PRECISION,
    pb_tax_profit    DOUBLE PRECISION,
    pb_tax_insurance DOUBLE PRECISION,
    pb_sschr         DOUBLE PRECISION,
    pb_sschr_year    VARCHAR(4)
);

-- Пользователи и заявки на регистрацию
CREATE TABLE IF NOT EXISTS users (
    id             SERIAL       PRIMARY KEY,
    username       VARCHAR(100) NOT NULL UNIQUE,
    password_hash  VARCHAR(100) NOT NULL,
    full_name      VARCHAR(200),
    role           VARCHAR(20)  NOT NULL,  -- admin, manager, analyst
    is_active      BOOLEAN      DEFAULT TRUE,
    status         VARCHAR(20),            -- pending, rejected или NULL
    requested_role VARCHAR(20),
    created_at     TIMESTAMP    DEFAULT NOW()
);

-- Лог запросов к внешним источникам
CREATE TABLE IF NOT EXISTS etl_log (
    id          BIGSERIAL   PRIMARY KEY,
    source      VARCHAR(30) NOT NULL,
    inn         VARCHAR(12),
    status      VARCHAR(20) NOT NULL,
    error       TEXT,
    duration_ms INTEGER,
    created_at  TIMESTAMP   DEFAULT NOW()
);

-- История предсказаний (из интерфейса)
CREATE TABLE IF NOT EXISTS scoring_history (
    id              UUID         DEFAULT uuid_generate_v4() PRIMARY KEY,
    inn             VARCHAR(12),
    ogrn            VARCHAR(13),
    company_name    TEXT,
    model_type      VARCHAR(20),    
    probability     NUMERIC(6,4),
    risk_category   VARCHAR(10),    
    risk_label      VARCHAR(50),
    threshold       NUMERIC(6,4),
    -- внутренние данные (только для мониторинга)
    sold            NUMERIC(18,2),
    paid            NUMERIC(18,2),
    debt_end        NUMERIC(18,2),
    analyst_id      INTEGER      REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMP    DEFAULT NOW()
);

-- Индексы
CREATE INDEX IF NOT EXISTS idx_dz_data_period        ON dz_data(period);
CREATE INDEX IF NOT EXISTS idx_dz_terms_period       ON dz_terms(period);
CREATE INDEX IF NOT EXISTS idx_etl_log_source        ON etl_log(source, status);
CREATE INDEX IF NOT EXISTS idx_scoring_history_inn   ON scoring_history(inn);
CREATE INDEX IF NOT EXISTS idx_scoring_history_date  ON scoring_history(created_at);

-- Комментарии
COMMENT ON TABLE emitents         IS 'Справочник эмитентов';
COMMENT ON TABLE dadata_features  IS 'Признаки из DaData (ЕГРЮЛ через API)';
COMMENT ON TABLE fedresurs_features IS 'Признаки из Федресурса (банкротства)';
COMMENT ON TABLE egrul_features   IS 'Признаки из ЕГРЮЛ ФНС (КПП, дата регистрации)';
COMMENT ON TABLE dz_data          IS 'Дебиторская задолженность по периодам';
COMMENT ON TABLE dz_terms         IS 'ДЗ по срокам с таргетом по периодам';
COMMENT ON TABLE scoring_history  IS 'История предсказаний из интерфейса';
COMMENT ON COLUMN dz_data.period  IS 'Дата среза, например 2025-12-31';
COMMENT ON COLUMN dz_terms.has_bad_debt IS 'Таргет: 1 если bad_debt/paid > 5%';