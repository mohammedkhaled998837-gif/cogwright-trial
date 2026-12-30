"""The schema, frozen as literal SQL inside numbered migrations.

The DDL below is written out in full rather than generated from the enumerations
in `cogwright.specs.enums`. That is deliberate: a migration is a historical fact,
and regenerating it from today's vocabulary would silently rewrite what older
databases were built with. The cost of the choice is duplication, so
`tests/store/test_schema.py` fails if an enumeration and its CHECK clause drift
apart.
"""

from __future__ import annotations

INITIAL_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE customers (
        id              TEXT PRIMARY KEY,
        code            TEXT NOT NULL UNIQUE,
        name            TEXT NOT NULL CHECK (length(trim(name)) > 0),
        currency        TEXT NOT NULL CHECK (length(currency) = 3),
        terms           TEXT NOT NULL CHECK (
                            terms IN ('due_on_receipt', 'net_15', 'net_30', 'net_45', 'net_60')
                        ),
        tax_exempt      INTEGER NOT NULL DEFAULT 0 CHECK (tax_exempt IN (0, 1)),
        notes           TEXT NOT NULL DEFAULT '',
        created_at      TEXT NOT NULL,
        updated_at      TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE sites (
        id              TEXT PRIMARY KEY,
        customer_id     TEXT NOT NULL REFERENCES customers (id) ON DELETE RESTRICT,
        code            TEXT NOT NULL CHECK (length(trim(code)) > 0),
        name            TEXT NOT NULL CHECK (length(trim(name)) > 0),
        address_line1   TEXT NOT NULL DEFAULT '',
        address_line2   TEXT NOT NULL DEFAULT '',
        city            TEXT NOT NULL DEFAULT '',
        region          TEXT NOT NULL DEFAULT '',
        postal_code     TEXT NOT NULL DEFAULT '',
        country         TEXT NOT NULL CHECK (length(country) = 2),
        timezone        TEXT NOT NULL DEFAULT 'UTC',
        created_at      TEXT NOT NULL,
        updated_at      TEXT NOT NULL,
        UNIQUE (customer_id, code)
    )
    """,
    """
    CREATE TABLE equipment_models (
        id                      TEXT PRIMARY KEY,
        manufacturer            TEXT NOT NULL CHECK (length(trim(manufacturer)) > 0),
        model_code              TEXT NOT NULL UNIQUE CHECK (length(trim(model_code)) > 0),
        rated_power_watts       INTEGER NOT NULL CHECK (rated_power_watts >= 0),
        rated_speed_rpm         INTEGER NOT NULL CHECK (rated_speed_rpm >= 0),
        bearing_bore_hundredths_mm INTEGER NOT NULL CHECK (bearing_bore_hundredths_mm >= 0),
        service_interval_hundredths_hours INTEGER NOT NULL
                                CHECK (service_interval_hundredths_hours > 0),
        created_at              TEXT NOT NULL,
        updated_at              TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE equipment_units (
        id                  TEXT PRIMARY KEY,
        model_id            TEXT NOT NULL REFERENCES equipment_models (id) ON DELETE RESTRICT,
        site_id             TEXT NOT NULL REFERENCES sites (id) ON DELETE RESTRICT,
        serial_number       TEXT NOT NULL UNIQUE CHECK (length(trim(serial_number)) > 0),
        tag                 TEXT NOT NULL DEFAULT '',
        status              TEXT NOT NULL CHECK (
                                status IN ('in_service', 'in_shop', 'stored', 'scrapped')
                            ),
        commissioned_at     TEXT,
        warranty_months     INTEGER NOT NULL DEFAULT 0 CHECK (warranty_months >= 0),
        running_hundredths_hours INTEGER NOT NULL DEFAULT 0 CHECK (running_hundredths_hours >= 0),
        created_at          TEXT NOT NULL,
        updated_at          TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE audit_log (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        at              TEXT NOT NULL,
        actor           TEXT NOT NULL CHECK (length(trim(actor)) > 0),
        action          TEXT NOT NULL CHECK (length(trim(action)) > 0),
        entity          TEXT NOT NULL CHECK (length(trim(entity)) > 0),
        entity_id       TEXT NOT NULL CHECK (length(trim(entity_id)) > 0),
        payload         TEXT NOT NULL,
        previous_hash   TEXT NOT NULL,
        entry_hash      TEXT NOT NULL
    )
    """,
    "CREATE INDEX idx_sites_customer ON sites (customer_id)",
    "CREATE INDEX idx_units_site ON equipment_units (site_id)",
    "CREATE INDEX idx_units_model ON equipment_units (model_id)",
    "CREATE INDEX idx_audit_entity ON audit_log (entity, entity_id, id)",
)


WORK_ORDERS_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE sequences (
        name        TEXT PRIMARY KEY,
        next_value  INTEGER NOT NULL CHECK (next_value >= 1)
    )
    """,
    "INSERT INTO sequences (name, next_value) VALUES ('work_order', 1)",
    """
    CREATE TABLE work_orders (
        id                  TEXT PRIMARY KEY,
        number              TEXT NOT NULL UNIQUE CHECK (number LIKE 'WO-%-_____'),
        customer_id         TEXT NOT NULL REFERENCES customers (id) ON DELETE RESTRICT,
        site_id             TEXT NOT NULL REFERENCES sites (id) ON DELETE RESTRICT,
        unit_id             TEXT NOT NULL REFERENCES equipment_units (id) ON DELETE RESTRICT,
        state               TEXT NOT NULL CHECK (
                                state IN ('draft', 'intake', 'diagnosed', 'quoted', 'approved',
                                          'in_progress', 'awaiting_parts', 'inspection',
                                          'released', 'invoiced', 'closed', 'on_hold',
                                          'cancelled')
                            ),
        priority            TEXT NOT NULL CHECK (
                                priority IN ('low', 'normal', 'high', 'emergency')
                            ),
        warranty_outcome    TEXT NOT NULL CHECK (
                                warranty_outcome IN ('in_warranty', 'out_of_warranty', 'goodwill')
                            ),
        currency            TEXT NOT NULL CHECK (length(currency) = 3),
        reported_fault      TEXT NOT NULL DEFAULT '',
        opened_at           TEXT NOT NULL,
        held_from_state     TEXT CHECK (
                                held_from_state IS NULL OR held_from_state IN (
                                    'draft', 'intake', 'diagnosed', 'quoted', 'approved',
                                    'in_progress', 'awaiting_parts', 'inspection')
                            ),
        closed_at           TEXT,
        created_at          TEXT NOT NULL,
        updated_at          TEXT NOT NULL,
        CHECK ((state = 'on_hold') = (held_from_state IS NOT NULL))
    )
    """,
    "CREATE INDEX idx_work_orders_unit ON work_orders (unit_id, state)",
    "CREATE INDEX idx_work_orders_customer ON work_orders (customer_id, state)",
    """
    CREATE TABLE intake_findings (
        id              TEXT PRIMARY KEY,
        work_order_id   TEXT NOT NULL REFERENCES work_orders (id) ON DELETE CASCADE,
        defect_code     TEXT NOT NULL CHECK (
                            defect_code IN (
                                'bearing_wear', 'bearing_failure', 'seal_leak', 'shaft_wear',
                                'shaft_bend', 'imbalance', 'misalignment', 'winding_fault',
                                'insulation_breakdown', 'cooling_blockage', 'lubrication_failure',
                                'corrosion', 'casing_damage', 'coupling_wear',
                                'electrical_terminal', 'no_fault_found')
                        ),
        severity        TEXT NOT NULL CHECK (
                            severity IN ('minor', 'moderate', 'major', 'critical')
                        ),
        description     TEXT NOT NULL CHECK (length(trim(description)) > 0),
        recorded_at     TEXT NOT NULL,
        recorded_by     TEXT NOT NULL CHECK (length(trim(recorded_by)) > 0),
        UNIQUE (work_order_id, defect_code, description)
    )
    """,
    "CREATE INDEX idx_findings_order ON intake_findings (work_order_id)",
)


INVOICE_SEQUENCE: tuple[str, ...] = (
    # Migration three created the invoices table but never seeded its counter, so a
    # database migrated before this one has no 'invoice' sequence. Appending the seed
    # here keeps history honest: the earlier migration is left exactly as it ran.
    "INSERT INTO sequences (name, next_value) VALUES ('invoice', 1)",
)


CALIBRATION_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE tools (
        id                  TEXT PRIMARY KEY,
        serial              TEXT NOT NULL UNIQUE CHECK (length(trim(serial)) > 0),
        name                TEXT NOT NULL CHECK (length(trim(name)) > 0),
        kind                TEXT NOT NULL CHECK (
                                kind IN ('torque_wrench', 'vibration_meter', 'micrometer',
                                         'dial_gauge', 'temperature_probe', 'insulation_tester',
                                         'balancer', 'borescope')
                            ),
        calibrated_on       TEXT,
        calibration_months  INTEGER NOT NULL CHECK (calibration_months >= 0),
        retired             INTEGER NOT NULL DEFAULT 0 CHECK (retired IN (0, 1)),
        created_at          TEXT NOT NULL,
        updated_at          TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE work_order_tools (
        id              TEXT PRIMARY KEY,
        work_order_id   TEXT NOT NULL REFERENCES work_orders (id) ON DELETE CASCADE,
        tool_id         TEXT NOT NULL REFERENCES tools (id) ON DELETE RESTRICT,
        used_on         TEXT NOT NULL,
        recorded_at     TEXT NOT NULL,
        recorded_by     TEXT NOT NULL CHECK (length(trim(recorded_by)) > 0),
        UNIQUE (work_order_id, tool_id, used_on)
    )
    """,
    "CREATE INDEX idx_tools_kind ON tools (kind, retired)",
    "CREATE INDEX idx_order_tools ON work_order_tools (work_order_id)",
)


READING_WORK_ORDER_SCHEMA: tuple[str, ...] = (
    """
    ALTER TABLE condition_readings
        ADD COLUMN work_order_id TEXT REFERENCES work_orders (id) ON DELETE SET NULL
    """,
    "CREATE INDEX idx_readings_work_order ON condition_readings (work_order_id)",
)

CONDITION_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE condition_readings (
        id              TEXT PRIMARY KEY,
        unit_id         TEXT NOT NULL REFERENCES equipment_units (id) ON DELETE CASCADE,
        kind            TEXT NOT NULL CHECK (
                            kind IN ('vibration_velocity', 'vibration_acceleration',
                                     'bearing_temperature', 'winding_resistance', 'shaft_runout')
                        ),
        value_milli     INTEGER NOT NULL CHECK (value_milli >= 0),
        taken_at        TEXT NOT NULL,
        taken_by        TEXT NOT NULL CHECK (length(trim(taken_by)) > 0),
        tool_id         TEXT REFERENCES tools (id) ON DELETE RESTRICT,
        note            TEXT NOT NULL DEFAULT ''
    )
    """,
    "CREATE INDEX idx_readings_unit ON condition_readings (unit_id, kind, taken_at)",
)
