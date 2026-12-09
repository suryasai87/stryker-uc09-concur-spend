"""Identity resolution inside the degraded (synthetic snapshot) mode.

The bundled snapshot stores principals MASKED (it never contains a clear email). The viewer is matched by
applying the same masking to their own email; when that does not resolve, the demo VP persona is shown and the
page is labeled synthetic.
"""
from __future__ import annotations

from . import rules
from .synth import DEPLOYER_WORKER_ID


def mask_email(v: str) -> str:
    if not v or "@" not in v:
        return v
    return f"{v[0]}***@{v.split('@', 1)[1]}"


def synthetic_scope(email: str, sec) -> rules.Scope:
    masked = mask_email((email or "").lower())
    matches = [w for p, w in sec.principal_map.items() if p == masked]
    wid = matches[0] if len(matches) == 1 else DEPLOYER_WORKER_ID
    ids = {wid} | rules.descendants(wid, sec.closure)
    who = "you" if len(matches) == 1 else "the demo VP persona"
    return rules.Scope(False, frozenset(ids), wid, f"Synthetic snapshot · org scope of {who} ({len(ids)} people)")
