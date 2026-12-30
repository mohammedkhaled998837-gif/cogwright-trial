"""A rate card per currency, because a shop sells hours in more than one currency.

The rate card used to hold one rate per labour class, which made an EGP job and a USD job
compete for the same row: setting the standard rate in dollars refused every job priced in
pounds. The key is the class and the currency together.
"""

LABOUR_RATE_CURRENCY_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE labour_rates_by_currency (
        rate_class          TEXT NOT NULL CHECK (
                                rate_class IN ('apprentice', 'standard', 'diagnostic', 'field',
                                               'overtime')
                            ),
        currency            TEXT NOT NULL CHECK (length(currency) = 3),
        hourly_rate_minor   INTEGER NOT NULL CHECK (hourly_rate_minor >= 0),
        updated_at          TEXT NOT NULL,
        PRIMARY KEY (rate_class, currency)
    )
    """,
    """
    INSERT INTO labour_rates_by_currency (rate_class, currency, hourly_rate_minor, updated_at)
    SELECT rate_class, currency, hourly_rate_minor, updated_at FROM labour_rates
    """,
    "DROP TABLE labour_rates",
    "ALTER TABLE labour_rates_by_currency RENAME TO labour_rates",
)
