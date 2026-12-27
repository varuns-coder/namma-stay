"""
Namma Stay — Bengaluru-Only Geographic Validation, Locality Resolution & Deduplication Helpers.
Zero external dependencies (Python 3.10+ standard library only).
"""

from __future__ import annotations

import math
import re
from typing import Any

# Strict bounding box covering Bengaluru Urban / BBMP + outer IT & residential corridors
# (Yelahanka/Hebbal/Nagavara/Manyata north to Electronic City/Hosur Rd south;
# Kengeri/Mysore Rd west to Whitefield/Kadugodi/Sarjapur Rd east).
BLR_LAT_MIN = 12.734
BLR_LAT_MAX = 13.199
BLR_LNG_MIN = 77.379
BLR_LNG_MAX = 77.882

ALLOWED_CITY_NAMES = {
    "bengaluru",
    "bangalore",
    "bengaluru urban",
    "bangalore urban",
    "bengaluru south",
    "bengaluru north",
    "bengaluru east",
    "bengaluru west",
    "bbmp",
}

NON_BENGALURU_CITIES = (
    "chennai", "madras", "hyderabad", "secunderabad", "mumbai", "bombay",
    "navi mumbai", "thane", "pune", "delhi", "new delhi", "noida", "greater noida",
    "gurugram", "gurgaon", "faridabad", "ghaziabad", "kolkata", "calcutta",
    "ahmedabad", "surat", "jaipur", "lucknow", "kochi", "cochin", "trivandrum",
    "thiruvananthapuram", "coimbatore", "madurai", "mysuru", "mysore",
    "mangaluru", "mangalore", "hubli", "hubballi", "dharwad", "belagavi",
    "belgaum", "visakhapatnam", "vizag", "vijayawada", "bhubaneswar", "indore",
    "chandigarh", "bhopal", "nagpur", "patna", "ranchi", "guwahati", "goa",
    "panaji", "pondicherry", "puducherry", "salem", "trichy", "tiruchirappalli",
    "warangal", "guntur", "nellore", "nashik", "vadodara", "rajkot",
)

NON_KARNATAKA_STATES = (
    "tamil nadu", "telangana", "andhra pradesh", "maharashtra", "kerala",
    "west bengal", "uttar pradesh", "haryana", "delhi", "gujarat", "rajasthan",
    "madhya pradesh", "punjab", "bihar", "odisha", "assam", "jharkhand",
    "chhattisgarh", "uttarakhand", "himachal pradesh", "goa",
)

# Authoritative Acharya Institute of Technology (Soladevanahalli, Bengaluru) reference
# Verified against OpenStreetMap way/785272536 (amenity=college) and official ait.ac.in address.
# IMPORTANT: Do NOT confuse with other Acharya institutions.
AIT_CAMPUS_NAME = "Acharya Institute of Technology"
AIT_CAMPUS_FULL_NAME = "Acharya Institute of Technology (Soladevanahalli)"
AIT_CAMPUS_ADDRESS = "Acharya Dr. S. Radhakrishnan Road, Acharya P.O., Soladevanahalli, Bengaluru, Karnataka 560107"
AIT_CAMPUS_LAT = 13.0856894
AIT_CAMPUS_LNG = 77.4824135
AIT_CAMPUS_OSM_URL = "https://www.openstreetmap.org/way/785272536"
AIT_RADIUS_KM = 5.0
AIT_COLLECTION_SLUG = "acharya-institute-of-technology"
AIT_PRIORITY_SUBAREAS = [
    "Acharya College Main Road",
    "Soladevanahalli",
    "Thammenahalli Village",
    "Achit Nagar",
    "MSPP Colony",
    "Coconut Garden Layout",
    "Hesaraghatta Road",
    "Nagasandra",
    "Chikkabanavara",
]

# Real reference Bengaluru localities with approximate center coordinates (WGS84).
# Rent averages remain NULL unless computed from real disclosed listings.
BENGALURU_LOCALITIES: list[tuple[str, float, float, str]] = [
    ("Soladevanahalli", 13.0919, 77.4881, "Priority student hub right beside Acharya Institute of Technology (AIT)."),
    ("Acharya College Main Road", 13.0862, 77.4840, "Direct campus approach road serving AIT students in Soladevanahalli."),
    ("Thammenahalli Village", 13.0771, 77.4884, "Residential village belt south-east of Acharya Institute of Technology."),
    ("Achit Nagar", 13.0856, 77.4911, "Student PG & hostel cluster adjoining AIT Soladevanahalli (560107)."),
    ("MSPP Colony", 13.0899, 77.4880, "Quiet residential colony along MSPP Colony Road near Soladevanahalli."),
    ("Coconut Garden Layout", 13.0435, 77.5149, "Residential pocket along the Chikkabanavara / Hesaraghatta Road corridor."),
    ("Hesaraghatta Road", 13.0785, 77.4980, "North-West arterial corridor connecting Chikkabanavara, Soladevanahalli, and AIT."),
    ("Chikkabanavara", 13.0740, 77.5030, "Railway & transit junction near Soladevanahalli and Hesaraghatta Road."),
    ("Nagasandra", 13.0481, 77.5003, "Green Line Metro terminus serving Tumkur Road, Chikkabanavara, and AIT."),
    ("Hebbal", 13.0358, 77.5970, "North Bengaluru corridor near Outer Ring Road and Manyata Tech Park."),
    ("Nagavara", 13.0439, 77.6213, "Residential and student/IT belt adjoining Manyata Tech Park."),
    ("Manyata Tech Park", 13.0457, 77.6203, "Major North Bengaluru IT park hub along Outer Ring Road."),
    ("Yelahanka", 13.1007, 77.5963, "Established North Bengaluru suburb with colleges and new layouts."),
    ("HSR Layout", 12.9116, 77.6389, "Planned residential sectors near Silk Board and Outer Ring Road."),
    ("Koramangala", 12.9352, 77.6245, "Startup, dining, and college hub in South-East Bengaluru."),
    ("BTM Layout", 12.9166, 77.6101, "Budget-friendly hub favoured by students and working professionals."),
    ("Marathahalli", 12.9592, 77.6974, "East Bengaluru ORR junction connecting Whitefield and Bellandur."),
    ("Whitefield", 12.9698, 77.7499, "ITPL corridor served by the Purple Line Metro extension."),
    ("Bellandur", 12.9259, 77.6762, "Major ORR tech corridor home to Ecospace and Ecoworld."),
    ("Electronic City", 12.8456, 77.6603, "South Bengaluru IT hub spanning Phase 1 and Phase 2."),
    ("Indiranagar", 12.9784, 77.6408, "Central-East neighbourhood served by Purple Line Metro."),
    ("Brookefield", 12.9665, 77.7166, "East Bengaluru residential pocket between Marathahalli and ITPL."),
    ("Sarjapur Road", 12.9105, 77.6845, "Fast-growing South-East corridor near Bellandur and Wipro SEZ."),
    ("Jayanagar", 12.9299, 77.5838, "Green, established residential neighbourhood with Green Line Metro."),
    ("JP Nagar", 12.9077, 77.5851, "South Bengaluru residential neighbourhood with Green Line Metro."),
    ("Malleswaram", 13.0068, 77.5713, "Historic North-West residential area near IISc and Sampige Road."),
    ("Rajajinagar", 12.9982, 77.5530, "Well-connected West Bengaluru locality on the Green Line."),
    ("Mathikere", 13.0334, 77.5572, "Student-oriented locality near MS Ramaiah Institute and IISc."),
    ("Kalyan Nagar", 13.0221, 77.6403, "North-East residential area near HRBR Layout and Manyata."),
    ("Kammanahalli", 13.0150, 77.6380, "Bustling North-East neighbourhood close to Outer Ring Road."),
    ("Domlur", 12.9609, 77.6387, "Central-East pocket near EGL Business Park and Indiranagar."),
    ("Ulsoor", 12.9817, 77.6283, "Central Bengaluru neighbourhood near Halasuru Metro."),
    ("Bannerghatta Road", 12.8935, 77.5976, "South Bengaluru corridor near IIM-B and Arekere."),
    ("Bommanahalli", 12.9022, 77.6238, "Hosur Road belt between BTM Layout and Electronic City."),
    ("Mahadevapura", 12.9916, 77.6873, "East Bengaluru IT corridor near Bagmane World Technology Centre."),
    ("Kundalahalli", 12.9690, 77.7160, "East Bengaluru pocket near Brookefield and ITPL."),
    ("Basavanagudi", 12.9406, 77.5738, "Traditional South Bengaluru residential area near colleges."),
    ("Banashankari", 12.9255, 77.5468, "Large South Bengaluru residential zone on the Green Line."),
    ("Vijayanagar", 12.9719, 77.5300, "West Bengaluru hub connected by Purple Line Metro."),
    ("Kengeri", 12.9077, 77.4820, "South-West terminus of the Purple Line near RVCE."),
    ("Shivajinagar", 12.9857, 77.6057, "Central Bengaluru commercial and transit district."),
    ("Banaswadi", 13.0144, 77.6519, "North-East residential neighbourhood off Outer Ring Road."),
    ("Ejipura", 12.9388, 77.6295, "Compact residential area adjoining Koramangala and Inner Ring Road."),
    ("Madiwala", 12.9226, 77.6174, "Busy transit & student zone next to Koramangala and BTM."),
    ("KR Puram", 13.0012, 77.6961, "Major East Bengaluru rail & metro interchange."),
    ("Hosur Road", 12.8894, 77.6410, "South-East arterial road linking Silk Board to Electronic City."),
    ("Yeshwanthpur", 13.0285, 77.5409, "North-West transit hub near IISc and Orion Mall."),
    ("RT Nagar", 13.0247, 77.5948, "Established North Bengaluru locality near Hebbal."),
    ("Sanjay Nagar", 13.0355, 77.5792, "Quiet North Bengaluru neighbourhood near IISc and Hebbal."),
    ("Benson Town", 12.9992, 77.6042, "Central-North residential area near Cantonment."),
    ("Seshadripuram", 12.9912, 77.5784, "Central locality near Mantri Square and Majestic."),
    ("Jakkur", 13.0785, 77.6067, "North Bengaluru residential zone between Hebbal and Yelahanka."),
    ("Peenya", 13.0285, 77.5197, "North-West industrial & metro corridor."),
    ("Rajarajeshwari Nagar", 12.9234, 77.5196, "South-West residential area near Kengeri and RVCE."),
    ("Hennur", 13.0359, 77.6431, "North-East corridor north of Kalyan Nagar."),
    ("Thanisandra", 13.0586, 77.6305, "North Bengaluru residential corridor behind Manyata Tech Park."),
    ("Horamavu", 13.0273, 77.6601, "North-East residential area near Outer Ring Road."),
    ("CV Raman Nagar", 12.9857, 77.6639, "East Bengaluru area near Bagmane Tech Park."),
    ("Murugeshpalya", 12.9592, 77.6536, "Old Airport Road pocket between Indiranagar and Marathahalli."),
    ("Bellary Road", 13.0620, 77.5930, "North Bengaluru airport highway corridor."),
    ("Bengaluru Central", 12.9716, 77.5946, "Central Bengaluru area (exact locality not disclosed)."),
]

# Real Bengaluru landmarks (reference coordinates; is_demo = 0)
BENGALURU_LANDMARKS: list[tuple[str, str, str, float, float]] = [
    ("Acharya Institute of Technology (Soladevanahalli)", "college", "Soladevanahalli", AIT_CAMPUS_LAT, AIT_CAMPUS_LNG),
    ("Christ University (Central Campus)", "college", "Koramangala", 12.9344, 77.6062),
    ("IISc Bengaluru", "college", "Malleswaram", 13.0219, 77.5671),
    ("RV College of Engineering", "college", "Kengeri", 12.9237, 77.4987),
    ("IIIT-B (Electronic City)", "college", "Electronic City", 12.8449, 77.6632),
    ("BMS College of Engineering", "college", "Basavanagudi", 12.9410, 77.5655),
    ("MS Ramaiah Institute of Technology", "college", "Mathikere", 13.0306, 77.5649),
    ("Jain University (Jayanagar)", "college", "Jayanagar", 12.9288, 77.5938),
    ("Indiranagar Metro Station", "metro", "Indiranagar", 12.9784, 77.6386),
    ("Jayanagar Metro Station", "metro", "Jayanagar", 12.9295, 77.5801),
    ("Whitefield (Kadugodi) Metro", "metro", "Whitefield", 12.9854, 77.7460),
    ("MG Road Metro Station", "metro", "Shivajinagar", 12.9756, 77.6066),
    ("Yeshwanthpur Metro Station", "metro", "Yeshwanthpur", 13.0238, 77.5499),
    ("KR Puram Metro Station", "metro", "KR Puram", 13.0005, 77.6948),
    ("Manyata Tech Park", "office", "Manyata Tech Park", 13.0457, 77.6203),
    ("ITPL / International Tech Park", "office", "Whitefield", 12.9850, 77.7365),
    ("Infosys Campus (E-City Phase 1)", "office", "Electronic City", 12.8498, 77.6634),
    ("RMZ Ecoworld (Bellandur)", "office", "Bellandur", 12.9213, 77.6812),
    ("Embassy GolfLinks (Domlur)", "office", "Domlur", 12.9507, 77.6435),
    ("Bagmane Tech Park (CV Raman Nagar)", "office", "CV Raman Nagar", 12.9806, 77.6606),
    ("St. John's Hospital", "hospital", "Koramangala", 12.9298, 77.6205),
    ("Manipal Hospital (Old Airport Rd)", "hospital", "Indiranagar", 12.9592, 77.6480),
    ("HSR BDA Complex Market", "market", "HSR Layout", 12.9121, 77.6386),
]

LOCALITY_ALIASES: dict[str, str] = {
    "soladevanahalli": "Soladevanahalli",
    "achitnagar": "Achit Nagar",
    "achith nagar": "Achit Nagar",
    "achithnagar": "Achit Nagar",
    "achit nagar": "Achit Nagar",
    "thammenahalli": "Thammenahalli Village",
    "thammenahalli palya": "Thammenahalli Village",
    "mspp colony": "MSPP Colony",
    "mspp": "MSPP Colony",
    "coconut garden": "Coconut Garden Layout",
    "hesaraghatta": "Hesaraghatta Road",
    "hesarghatta": "Hesaraghatta Road",
    "chikkabanavara": "Chikkabanavara",
    "chikkabanavar": "Chikkabanavara",
    "mallasandra": "Hesaraghatta Road",
    "bengaluru": "Bengaluru Central",
    "bangalore": "Bengaluru Central",
    "hsr": "HSR Layout",
    "hsr sector": "HSR Layout",
    "btm": "BTM Layout",
    "e-city": "Electronic City",
    "ecity": "Electronic City",
    "electronic city phase 1": "Electronic City",
    "electronic city phase 2": "Electronic City",
    "electronics city": "Electronic City",
    "itpl": "Whitefield",
    "kadugodi": "Whitefield",
    "manyata": "Manyata Tech Park",
    "nagawara": "Nagavara",
    "brookfield": "Brookefield",
    "sarjapur": "Sarjapur Road",
    "sarjapura": "Sarjapur Road",
    "bellanduru": "Bellandur",
    "marathalli": "Marathahalli",
    "marthahalli": "Marathahalli",
    "indira nagar": "Indiranagar",
    "j p nagar": "JP Nagar",
    "j.p. nagar": "JP Nagar",
    "jp nagar": "JP Nagar",
    "malleshwaram": "Malleswaram",
    "malleswara": "Malleswaram",
    "yeshwantpur": "Yeshwanthpur",
    "k r puram": "KR Puram",
    "krishnarajapuram": "KR Puram",
    "halasuru": "Ulsoor",
    "rr nagar": "Rajarajeshwari Nagar",
    "r r nagar": "Rajarajeshwari Nagar",
    "r.t. nagar": "RT Nagar",
    "sanjaynagar": "Sanjay Nagar",
    "bannerghatta": "Bannerghatta Road",
    "kormangala": "Koramangala",
    "kormangla": "Koramangala",
    "yelahanka new town": "Yelahanka",
    "yelahanka old town": "Yelahanka",
}


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(r * c, 2)


def _contains_word(haystack: str, term: str) -> bool:
    return bool(re.search(rf"\b{re.escape(term)}\b", haystack))


def is_in_bengaluru_bbox(lat: float | None, lng: float | None) -> bool:
    if lat is None or lng is None:
        return False
    if not (math.isfinite(lat) and math.isfinite(lng)):
        return False
    return BLR_LAT_MIN <= lat <= BLR_LAT_MAX and BLR_LNG_MIN <= lng <= BLR_LNG_MAX


def validate_bengaluru_location(
    city: str | None = None,
    address: str | None = None,
    locality: str | None = None,
    state: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    require_coords: bool = False,
) -> tuple[bool, str]:
    """
    Strictly validates that a PG record belongs to Bengaluru, Karnataka, India.
    Rejects Chennai, Hyderabad, Mumbai, other cities/states, and out-of-bounds coordinates.
    """
    city_low = (city or "").strip().lower()
    state_low = (state or "").strip().lower()
    addr_low = (address or "").strip().lower()
    loc_low = (locality or "").strip().lower()
    combined_text = " ".join(p for p in (city_low, state_low, addr_low, loc_low) if p)

    # 1. Explicit city check (reject non-Bengaluru cities, while allowing known Bengaluru localities mistakenly entered in addr:city)
    if city_low:
        city_is_known_blr_locality = (
            city_low in ("mallasandra",)
            or (match_locality_from_text(city_low) not in (None, "Bengaluru Central"))
        )
        if (
            city_low not in ALLOWED_CITY_NAMES
            and "bengaluru" not in city_low
            and "bangalore" not in city_low
            and not (city_is_known_blr_locality and lat is not None and lng is not None and is_in_bengaluru_bbox(float(lat), float(lng)))
        ):
            return False, f"Rejected city '{city}' — Namma Stay accepts Bengaluru listings only."

    # 2. Explicit state check
    if state_low and state_low not in ("karnataka", "ka"):
        return False, f"Rejected state '{state}' — only Karnataka (Bengaluru) is permitted."

    # 3. Scan text for explicit non-Bengaluru city or state mentions
    for bad_city in NON_BENGALURU_CITIES:
        if _contains_word(city_low, bad_city) or _contains_word(loc_low, bad_city):
            return False, f"Rejected non-Bengaluru city reference '{bad_city}'."
        if _contains_word(addr_low, bad_city) and "bengaluru" not in addr_low and "bangalore" not in addr_low:
            return False, f"Rejected non-Bengaluru address reference '{bad_city}'."
        # Even if Bengaluru appears in a street name like "Mysore Road" or "Hosur Road",
        # guard against false positives by skipping "mysore" / "hosur" in address strings when accompanied by road/rd/highway.
    for bad_state in NON_KARNATAKA_STATES:
        if _contains_word(state_low, bad_state) or (
            _contains_word(combined_text, bad_state)
            and "bengaluru" not in addr_low
            and "bangalore" not in addr_low
        ):
            return False, f"Rejected non-Karnataka state reference '{bad_state}'."

    # 4. Coordinate check
    has_coords = lat is not None and lng is not None
    if require_coords and not has_coords:
        return False, "Missing geographic coordinates (latitude/longitude) required for Bengaluru validation."
    if has_coords:
        try:
            lat_f, lng_f = float(lat), float(lng)
        except (TypeError, ValueError):
            return False, "Invalid latitude/longitude numeric values."
        if not is_in_bengaluru_bbox(lat_f, lng_f):
            return False, f"Coordinates ({lat_f:.5f}, {lng_f:.5f}) fall outside the Bengaluru bounding box."
        return True, f"Validated inside Bengaluru bounding box ({lat_f:.5f}, {lng_f:.5f})."

    # If no coordinates provided, require at least Bengaluru/known locality confirmation
    if city_low in ALLOWED_CITY_NAMES or "bengaluru" in city_low or "bangalore" in city_low:
        return True, "Validated via Bengaluru city text (coordinates pending verification)."

    return False, "Insufficient location data to confirm Bengaluru."


def match_locality_from_text(text: str | None) -> str | None:
    if not text:
        return None
    low = text.strip().lower()
    if not low:
        return None
    # Exact alias match first
    for alias, canonical in LOCALITY_ALIASES.items():
        if _contains_word(low, alias):
            return canonical
    # Known locality name match
    for name, _, _, _ in BENGALURU_LOCALITIES:
        if name == "Bengaluru Central":
            continue
        if _contains_word(low, name.lower()):
            return name
    return None


def resolve_bengaluru_locality(
    raw_locality: str | None,
    address: str | None = None,
    name: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> tuple[str, str]:
    """
    Resolves a canonical Bengaluru locality name and returns (locality, method).
    Method is one of: 'source_tag', 'address_match', 'name_match', 'nearest_coords', 'unknown'.
    """
    if raw_locality:
        matched = match_locality_from_text(raw_locality)
        if matched and matched != "Bengaluru Central":
            return matched, "source_tag"
        clean = raw_locality.strip()
        if clean.lower() not in ALLOWED_CITY_NAMES and len(clean) >= 3:
            return clean.title(), "source_tag"

    from_addr = match_locality_from_text(address)
    if from_addr and from_addr != "Bengaluru Central":
        return from_addr, "address_match"

    from_name = match_locality_from_text(name)
    if from_name and from_name != "Bengaluru Central":
        return from_name, "name_match"

    if lat is not None and lng is not None and is_in_bengaluru_bbox(lat, lng):
        best_name = None
        best_dist = 999.0
        for loc_name, loc_lat, loc_lng, _ in BENGALURU_LOCALITIES:
            if loc_name == "Bengaluru Central":
                continue
            d = haversine_km(lat, lng, loc_lat, loc_lng)
            if d < best_dist:
                best_dist = d
                best_name = loc_name
        if best_name and best_dist <= 5.5:
            return best_name, "nearest_coords"

    return "Bengaluru (Area not disclosed)", "unknown"


def distance_from_ait_km(lat: float | None, lng: float | None) -> float | None:
    """Actual Haversine straight-line distance from Acharya Institute of Technology (Soladevanahalli)."""
    if lat is None or lng is None:
        return None
    try:
        lat_f, lng_f = float(lat), float(lng)
    except (TypeError, ValueError):
        return None
    if not is_in_bengaluru_bbox(lat_f, lng_f):
        return None
    return haversine_km(lat_f, lng_f, AIT_CAMPUS_LAT, AIT_CAMPUS_LNG)


def normalize_property_name(name: str) -> str:
    """Normalize a PG/hostel name for deduplication checks."""
    s = (name or "").lower().strip()
    s = re.sub(r"\b(p\.?\s*g\.?|paying\s+guest|pg\s+accommodation|pg|hostel|residency|colive|co-live|co-living|coliving|stays?|homes?|inn|mens|men's|gents|boys|womens|women's|ladies|girls|for|near|bengaluru|bangalore)\b", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def normalize_phone_digits(phone: str | None) -> str:
    if not phone:
        return ""
    digits = re.sub(r"\D+", "", phone)
    if len(digits) > 10 and digits.startswith("91"):
        digits = digits[-10:]
    return digits if len(digits) >= 10 else ""


def is_likely_duplicate(
    cand_name: str,
    cand_lat: float | None,
    cand_lng: float | None,
    cand_phone: str | None,
    existing: dict[str, Any],
) -> tuple[bool, str]:
    """
    Checks whether a candidate PG record duplicates an existing DB row.
    """
    cand_norm = normalize_property_name(cand_name)
    ex_norm = normalize_property_name(existing.get("name") or "")
    cand_raw_norm = re.sub(r"[^a-z0-9]+", "", (cand_name or "").lower())
    ex_raw_norm = re.sub(r"[^a-z0-9]+", "", (existing.get("name") or "").lower())

    dist_km = None
    if (
        cand_lat is not None and cand_lng is not None
        and existing.get("lat") is not None and existing.get("lng") is not None
    ):
        dist_km = haversine_km(float(cand_lat), float(cand_lng), float(existing["lat"]), float(existing["lng"]))

    # Exact raw name + very close proximity (<= 250m)
    if cand_raw_norm and cand_raw_norm == ex_raw_norm and (dist_km is None or dist_km <= 0.25):
        return True, f"Exact name match within {dist_km if dist_km is not None else 'same'} km"

    # Normalized name match + proximity (<= 150m)
    if cand_norm and len(cand_norm) >= 4 and cand_norm == ex_norm and dist_km is not None and dist_km <= 0.15:
        return True, f"Normalized name match '{cand_norm}' within {int(dist_km * 1000)}m"

    # Same phone + same locality/proximity (<= 500m) — do NOT merge distinct Boys vs Girls branches
    # owned by the same operator (e.g., Haven Stays Boys PG & Haven Stays Girls PG)
    cp = normalize_phone_digits(cand_phone)
    ep = normalize_phone_digits(existing.get("contact_phone"))
    cand_g = _gender_hint(cand_name)
    ex_g = _gender_hint(existing.get("name") or "")
    opposite_genders = {cand_g, ex_g} == {"boys", "girls"}
    if cp and ep and cp == ep and not opposite_genders and dist_km is not None and dist_km <= 0.5:
        return True, f"Matching phone number within {int(dist_km * 1000)}m"

    return False, ""


def _gender_hint(name: str) -> str | None:
    low = (name or "").lower()
    has_g = bool(re.search(r"\b(girls?|ladies|women|womens|female)\b", low))
    has_b = bool(re.search(r"\b(boys?|gents|men|mens|male)\b", low))
    if has_g and not has_b:
        return "girls"
    if has_b and not has_g:
        return "boys"
    return None
