"""Domain rules: what may happen, in what order, and who pays for it.

A service here owns one transaction, applies the rules, writes through the
repositories and records the audit entry. The CLI calls a service; a service never
prints and never parses.
"""
