"""Persistence: the database handle, the schema, migrations and the audit trail.

This layer knows SQL. It does not know the rules: it stores what it is given and
returns typed records, and it never decides whether a write is allowed.
"""
