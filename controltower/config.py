"""Constants: palette, project baseline, map coordinates, file paths."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDICATORS_PATH = ROOT / "indicators.json"
MANUAL_VALUES_PATH = ROOT / "manual_values.json"
DATA_DIR = ROOT / "data"                      # runtime-only (git-ignored)
LAST_GOOD_PATH = DATA_DIR / "last_good.json"
AVIATIONSTACK_USAGE_PATH = DATA_DIR / "aviationstack_usage.json"

# Presentation palette (final deck)
NAVY = "#103347"
TEAL = "#16788A"
OFF_WHITE = "#F5F6F4"
CHARCOAL = "#333333"

STATUS_COLORS = {
    "NORMAL": "#2E8B57",
    "WARNING": "#D99A00",
    "CRITICAL": "#C0392B",
    "UNAVAILABLE": "#8A949B",
}

DATA_CLASS_COLORS = {
    "LIVE": "#16788A",
    "MANUAL": "#4B5D6B",
    "MODELED": "#6A4C93",
    "SIMULATED": "#B5651D",
    "PRIVATE": "#5B5B5B",
    "UNAVAILABLE": "#8A949B",
    "STALE": "#D99A00",
    "PROJECT TARGET": "#103347",
}

# Standardized project values (Milestones 1-7 and final deck)
BASELINE = {
    "net_weight_lb": 10_000,
    "gross_weight_lb": 10_600,
    "product_value_usd": 45_000.00,
    "air_freight_rate_usd_per_lb": 1.85,
    "chargeable_weight_lb": 10_000,
    "tariff_pct": 12.5,
    "insurance_usd": 381.00,
    "mpf_usd": 155.88,
    "hmf_usd": 0.00,
    "brokerage_usd": 350.00,
    "drayage_usd": 250.00,
    "inland_usd": 400.00,
    "landed_cost_usd": 70_661.88,
    "landed_cost_per_lb": 7.07,
    "emissions_kg": 26_407,
    "transit_target_h": 72,
    "temp_min_c": 0.0,
    "temp_max_c": 2.0,
    "supplier": "AquaChile (20/25)",
    "backup_supplier": "Salmones Camanchaca (16/25, conditional)",
    "carrier": "LATAM Cargo",
    "backup_carrier": "American Airlines Cargo (conditional)",
    "incoterm": "CIP Philadelphia International Airport Cargo Terminal, Incoterms 2020",
    "hts": "0304.41.00.10",
}

EMISSION_FACTORS = {
    "air_g_per_tkm": 750.1,
    "truck_g_per_tkm": 128.0,
    "gross_tonnes": 4.808,
    "air_km_direct": 7_150,
    "air_km_miami": 8_300,
    "truck_kg_total": 621.0,      # Milestone 7: pre-carriage + final mile
}

LOCATIONS = {
    "PMC": {"name": "Puerto Montt (AquaChile, Planta Cardonal)", "lat": -41.4693, "lon": -72.9424},
    "SCL": {"name": "Santiago (SCL) Arturo Merino Benitez", "lat": -33.3930, "lon": -70.7858},
    "MIA": {"name": "Miami International (MIA)", "lat": 25.7959, "lon": -80.2870},
    "PHL": {"name": "Philadelphia International (PHL)", "lat": 39.8744, "lon": -75.2424},
}

# Points used by live weather indicators
NWS_POINTS = {"MIA": (25.7959, -80.2870), "PHL": (39.8744, -75.2424)}
RUTA5_POINTS = {"Puerto Montt": (-41.47, -72.94), "Temuco": (-38.74, -72.60), "Chillan": (-36.61, -72.10)}

PRESENTERS = {
    "Person 1": ["C1", "C2"],
    "Person 2": ["C4", "C5"],
    "Person 3": ["C3", "C7"],
    "Person 4": ["C6", "C8"],
}

USER_AGENT_BASE = "BlueTide-ControlTower/1.0 (SCMT467 academic project)"
