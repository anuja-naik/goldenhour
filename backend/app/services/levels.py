"""Hospital capability levels, as defined in the GoldenHour brief.

L1 Trauma    : 24x7 emergency + CT scan + general surgery + (neurosurgery or orthopaedics)
L2 Emergency : 24x7 emergency + X-ray + surgeon (general surgery)
L3 Stabilise : any facility with 24x7 emergency care
A higher level also satisfies the needs of lower levels.
"""
LEVEL_RANK = {"L1": 3, "L2": 2, "L3": 1}
SEVERITY_LEVEL = {"critical": "L1", "serious": "L2", "minor": "L3"}
SEVERITY_LABEL = {
    "critical": "Critical: head injury, major bleeding, unconscious",
    "serious": "Serious: fractures, moderate bleeding, conscious",
    "minor": "Minor: cuts and bruises, needs checking",
}


def hospital_level(h) -> str | None:
    if not h.emergency_24x7:
        return None
    if h.has_ct and h.general_surgery and (h.neurosurgery or h.orthopaedics):
        return "L1"
    if h.has_xray and h.general_surgery:
        return "L2"
    return "L3"


def meets(level: str | None, required: str) -> bool:
    return level is not None and LEVEL_RANK[level] >= LEVEL_RANK[required]
