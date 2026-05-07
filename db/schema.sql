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
    debt_91_180     NUMERIC(18,2),
    debt_181_270    NUMERIC(18,2),
    debt_271_365    NUMERIC(18,2),
    debt_366_1095   NUMERIC(18,2),
    debt_over_1095  NUMERIC(18,2),
    bad_debt        NUMERIC(18,2),  
    bad_debt_rate   NUMERIC(8,4),  
    has_bad_debt    SMALLINT,      
    PRIMARY KEY (inn, period)
);

-- Витрина признаков (объединение всех источников за период)
CREATE TABLE IF NOT EXISTS feature_store (
    inn         VARCHAR(12)  NOT NULL,
    period      DATE         NOT NULL,
    -- таргет
    has_bad_debt        SMALLINT,
    bad_debt_rate   NUMERIC(12,4),
    -- внутренние признаки
    sold                NUMERIC(18,2),
    paid                NUMERIC(18,2),
    debt_end            NUMERIC(18,2),
    debt_start          NUMERIC(18,2),
    debt_change         NUMERIC(18,2),
    payment_rate        NUMERIC(8,4),
    has_debt_over_365   SMALLINT,
    -- DaData признаки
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
    -- Федресурс признаки
    fedresurs_found             SMALLINT,
    fedresurs_total             INTEGER,
    fedresurs_has_active_case   SMALLINT,
    fedresurs_watching          SMALLINT,
    fedresurs_bankruptcy_proc   SMALLINT,
    fedresurs_terminated        SMALLINT,
    -- ЕГРЮЛ ФНС признаки
    egrul_found         SMALLINT,
    egrul_kpp           VARCHAR(20),
    egrul_kpp_prefix    INTEGER,
    egrul_region        VARCHAR(100),
    egrul_entity_type   VARCHAR(10),
    egrul_total_records INTEGER,
    egrul_has_multiple  SMALLINT,
    egrul_age_years     NUMERIC(6,1),
    created_at          TIMESTAMP    DEFAULT NOW(),
    PRIMARY KEY (inn, period)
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
    created_at      TIMESTAMP    DEFAULT NOW()
);

-- Индексы
CREATE INDEX IF NOT EXISTS idx_dz_data_period        ON dz_data(period);
CREATE INDEX IF NOT EXISTS idx_dz_terms_period       ON dz_terms(period);
CREATE INDEX IF NOT EXISTS idx_feature_store_period  ON feature_store(period);
CREATE INDEX IF NOT EXISTS idx_scoring_history_inn   ON scoring_history(inn);
CREATE INDEX IF NOT EXISTS idx_scoring_history_date  ON scoring_history(created_at);

-- Комментарии
COMMENT ON TABLE emitents         IS 'Справочник эмитентов';
COMMENT ON TABLE dadata_features  IS 'Признаки из DaData (ЕГРЮЛ через API)';
COMMENT ON TABLE fedresurs_features IS 'Признаки из Федресурса (банкротства)';
COMMENT ON TABLE egrul_features   IS 'Признаки из ЕГРЮЛ ФНС (КПП, дата регистрации)';
COMMENT ON TABLE dz_data          IS 'Дебиторская задолженность по периодам';
COMMENT ON TABLE dz_terms         IS 'ДЗ по срокам с таргетом по периодам';
COMMENT ON TABLE feature_store    IS 'Витрина признаков — объединение всех источников';
COMMENT ON TABLE scoring_history  IS 'История предсказаний из интерфейса';
COMMENT ON COLUMN dz_data.period  IS 'Дата среза, например 2025-12-31';
COMMENT ON COLUMN dz_terms.has_bad_debt IS 'Таргет: 1 если bad_debt/paid > 5%';