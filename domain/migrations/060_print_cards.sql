-- 预约转化登记：卡口 × 联系方式的十人登记单、整批粗估、晚到更正与印次冻结快照。
-- 同一批咨询拆成多少张登记单，汇总都必须回到同一组咨询数/预约数。

CREATE TABLE pc_sheets (
    ref TEXT PRIMARY KEY CHECK(length(ref) BETWEEN 1 AND 80),
    batch_ref TEXT NOT NULL CHECK(length(batch_ref) BETWEEN 1 AND 80),
    mount TEXT NOT NULL CHECK(mount IN ('K','M42')),
    channel TEXT NOT NULL CHECK(channel IN ('phone','web')),
    sheet_no INTEGER NOT NULL CHECK(sheet_no BETWEEN 1 AND 10000),
    size INTEGER NOT NULL DEFAULT 10 CHECK(size BETWEEN 1 AND 100),
    consultations INTEGER NOT NULL CHECK(consultations BETWEEN 0 AND 100),
    appointments INTEGER NOT NULL CHECK(appointments BETWEEN 0 AND 100),
    source TEXT NOT NULL DEFAULT 'registry' CHECK(length(source) BETWEEN 1 AND 80),
    arrived_at INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(mount, channel, sheet_no)
);
CREATE INDEX pc_sheets_stratum ON pc_sheets(mount, channel);
CREATE INDEX pc_sheets_batch ON pc_sheets(batch_ref);

CREATE TABLE pc_batch_estimates (
    ref TEXT PRIMARY KEY CHECK(length(ref) BETWEEN 1 AND 80),
    batch_ref TEXT NOT NULL CHECK(length(batch_ref) BETWEEN 1 AND 80),
    mount TEXT NOT NULL CHECK(mount IN ('K','M42')),
    channel TEXT NOT NULL CHECK(channel IN ('phone','web')),
    consultations INTEGER NOT NULL CHECK(consultations BETWEEN 0 AND 10000),
    appointments INTEGER NOT NULL CHECK(appointments BETWEEN 0 AND 10000),
    per_hundred INTEGER NOT NULL CHECK(per_hundred BETWEEN 0 AND 100),
    note TEXT NOT NULL DEFAULT '',
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX pc_batch_stratum ON pc_batch_estimates(mount, channel);

CREATE TABLE pc_corrections (
    ref TEXT PRIMARY KEY CHECK(length(ref) BETWEEN 1 AND 80),
    mount TEXT NOT NULL CHECK(mount IN ('K','M42')),
    channel TEXT NOT NULL CHECK(channel IN ('phone','web')),
    sheet_ref TEXT,
    consultations_delta INTEGER NOT NULL DEFAULT 0 CHECK(consultations_delta BETWEEN -1000 AND 1000),
    appointments_delta INTEGER NOT NULL DEFAULT 0 CHECK(appointments_delta BETWEEN -1000 AND 1000),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 1 AND 200),
    arrived_at INTEGER NOT NULL,
    source TEXT NOT NULL DEFAULT 'operator' CHECK(length(source) BETWEEN 1 AND 80),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX pc_corrections_arrival ON pc_corrections(arrived_at);
CREATE INDEX pc_corrections_stratum ON pc_corrections(mount, channel);

CREATE TABLE pc_print_runs (
    ref TEXT PRIMARY KEY CHECK(length(ref) BETWEEN 1 AND 80),
    plate TEXT NOT NULL CHECK(length(plate) BETWEEN 1 AND 80),
    contact_channel TEXT NOT NULL CHECK(contact_channel IN ('phone','web')),
    contact_label TEXT NOT NULL CHECK(length(contact_label) BETWEEN 1 AND 40),
    status TEXT NOT NULL DEFAULT 'issued' CHECK(status IN ('issued','reissued')),
    cards_per_venue INTEGER NOT NULL CHECK(cards_per_venue BETWEEN 1 AND 10000),
    as_of INTEGER,
    frozen_at INTEGER NOT NULL,
    source TEXT NOT NULL DEFAULT 'operator' CHECK(length(source) BETWEEN 1 AND 80),
    snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX pc_print_runs_created ON pc_print_runs(created_at, ref);
