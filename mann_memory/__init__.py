"""Hermes Local Mann Memory compatibility facade; all legacy helper imports remain available."""
from . import _legacy
from .permissions import AccessPolicy, AuthorizedStore, strict_namespace
from .security import (memory_guard, trusted_runtime_author, runtime_author,
                       conservative_noise_regex, conservative_cleanup_reason)

# Preserve the engine API while selecting hardened shared seams.
_legacy._safe_namespace = strict_namespace
_legacy._memory_guard = memory_guard
_legacy._noise_regex = conservative_noise_regex
_legacy._proposal_cleanup_reason = conservative_cleanup_reason
for _name in dir(_legacy):
    if not _name.startswith("__"):
        globals()[_name] = getattr(_legacy, _name)

from .storage import _Store
from .provider import LocalSQLiteMemoryProvider, register
__version__ = _legacy.__version__
