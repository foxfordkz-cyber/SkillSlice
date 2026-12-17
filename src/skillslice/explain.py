"""Inspect a profile decision without emitting the underlying prompt text."""

from .core import MAX_FILE, PackError, byte_count, plan
from .native_export import build_native


def explain_profile(
    pack, profile, budget, count=byte_count, unit="utf8_bytes", *, native=False
):
    # Same public bounds as plan; the higher internal limit measures a complete
    # candidate even when the caller's requested budget is insufficient.
    if type(budget) is not int or not 1 <= budget <= 1_000_000:
        raise PackError("Budget must be between 1 and 1000000")
    roots = pack.resolve_profile(profile)
    full = plan(pack, 1_000_000, explicit=roots, count=count)
    if native:
        _, document = build_native(pack, profile, 1_000_000, count)
        size = count(document)
    else:
        size = full.spent
    ordered = [
        {
            "id": key,
            "selected_by_profile": key in roots,
            "required_by": [
                parent
                for parent in full.selected
                if key in pack.manifest[parent].requires
            ],
        }
        for key in full.selected
    ]
    # For the body the SDK's wire format and optional digest add separate
    # overhead. Report coverage of the Markdown text here, not the whole call.
    exceeds_mcp = not native and byte_count(full.text) > MAX_FILE
    return {
        "profile": profile,
        "format": "native_file" if native else "context_body",
        "unit": unit,
        "budget": budget,
        "minimum_for_unchanged_profile": size,
        "short_by": max(0, size - budget),
        "fits": size <= budget and not exceeds_mcp,
        "exceeds_mcp_body_byte_ceiling": exceeds_mcp,
        "required": ordered,
    }
