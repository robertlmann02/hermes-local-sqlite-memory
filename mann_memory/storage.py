"""Compatible store assembled from bounded, auditable responsibilities."""
from . import _legacy as legacy
from .database import DatabaseMixin
from .portability import PortabilityMixin
from .reasoning import ReasoningMixin
from .security import StorageGuardMixin


class _Store(PortabilityMixin, ReasoningMixin, StorageGuardMixin, DatabaseMixin, legacy._Store):
    def _eligible(self, row, kind):
        # Reasoning's content-only eligibility must not bypass a full-row scan
        # when metadata/evidence, rather than the visible content, is unsafe.
        from .security import public_row_safe
        return public_row_safe(dict(row), self) and super()._eligible(row, kind)

    def review_proposal(self, proposal_id, action):
        # This check precedes the reasoning mixin, whose manual-review branch
        # intentionally does not delegate approval to the legacy implementation.
        if str(action or "").lower() == "approve":
            from .security import row_guard
            with self._lock, self._connect() as conn:
                row = conn.execute("SELECT * FROM review_queue WHERE id=?", (proposal_id,)).fetchone()
            if row and row_guard(dict(row))["quarantine"]:
                raise ValueError("quarantined proposal requires operator inspection")
        return super().review_proposal(proposal_id, action)
