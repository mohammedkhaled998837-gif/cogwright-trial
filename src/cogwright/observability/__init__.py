"""Observability: what the shop's operator can see from outside the process.

Three things live here and nothing else does: the metrics registry, the optional
and the small HTTP surface a container or a dashboard reads. The
domain never imports this package; the CLI wires it in at the edge.
"""

from cogwright.observability.health import HealthServer, health_payload
from cogwright.observability.metrics import observe, render_metrics

__all__ = [
    "HealthServer",
    "health_payload",
    "observe",
    "render_metrics",
]
