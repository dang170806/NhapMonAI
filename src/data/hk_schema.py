"""Label rule and column lists for the Hong Kong monitoring table.

Evaluation_Label is not an independent expert judgement. It is a deterministic
threshold of Final_Score, so Final_Score must never be a model input.
"""

from __future__ import annotations

WATER_FEATURES = [
    "Unionised Ammonia (mg/L)",
    "Temperature (°C)",
    "Suspended Solids (mg/L)",
    "Secchi Disc Depth (M)",
    "Salinity (psu)",
    "pH",
    "Orthophosphate Phosphorus (mg/L)",
    "Faecal Coliforms (cfu/100mL)",
    "Dissolved Oxygen (mg/L)",
    "5-day Biochemical Oxygen Demand (mg/L)",
    "Depth",
]

SEDIMENT_FEATURES = [
    "Zinc (mg/kg)",
    "Total Cyanide (mg/kg)",
    "Mercury (mg/kg)",
    "Lead (mg/kg)",
    "Copper (mg/kg)",
    "Chromium (mg/kg)",
    "Chemical Oxygen Demand (mg/kg)",
    "Cadmium (mg/kg)",
    "Arsenic (mg/kg)",
]

LABELS = ["Không nuôi được", "Trung tính", "Nuôi được"]
SAMPLE_KEYS = ["Station", "Dates", "Sample No"]


def label_from_score(score: float) -> str:
    """Map Final_Score onto the three aquaculture labels.

    The cut points are closed on the right of each lower bin:
    score < 0.6, 0.6 <= score < 0.8, and score >= 0.8.
    """
    if score < 0.6:
        return "Không nuôi được"
    if score < 0.8:
        return "Trung tính"
    return "Nuôi được"
