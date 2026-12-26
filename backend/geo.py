"""Hidden Nassau 'map': known places + geocode cache + distance fare for custom taxi addresses.

Distance formula (only for addresses with no fixed route): $15 base + $2 per road km (up to 2 guests).
"""
import math
import re
import logging
import uuid

import httpx

CUSTOM_BASE_USD = 18.0
CUSTOM_PER_KM_USD = 2.0
_VIEWBOX = "-77.57,25.11,-77.24,24.97"  # New Providence + Paradise Island

# (name shown in drop-downs, lat, lng, extra aliases). Core endpoints are included for distance legs only.
NASSAU_PLACES = [
    ("LPIA — Nassau Airport", 25.0393, -77.4661, ["lpia", "airport", "lynden pindling"], True),
    ("Nassau Cruise Port", 25.0785, -77.3395, ["cruise", "prince george", "wharf"], True),
    ("Downtown Nassau / Bay Street", 25.0782, -77.3420, ["downtown", "bay street"], True),
    ("Cable Beach", 25.0808, -77.4059, ["cable beach"], True),
    ("Baha Mar", 25.0782, -77.4126, ["baha mar", "sls", "grand hyatt", "rosewood"], True),
    ("Paradise Island / Atlantis", 25.0850, -77.3200, ["atlantis", "paradise island", "marina village"], True),
    ("Arawak Cay Fish Fry", 25.0778, -77.3625, ["fish fry", "arawak"], True),
    ("Montague Beach", 25.0790, -77.3080, ["montagu", "montague"], True),
    ("Lyford Cay", 25.0180, -77.5195, ["lyford"], True),
    ("Adelaide Village", 24.9990, -77.5050, ["adelaide"], True),
    ("Compass Point / West Bay", 25.0780, -77.4920, ["compass point"], True),
    ("Junkanoo Beach", 25.0824, -77.3435, ["junkanoo"], True),
    ("Love Beach", 25.0770, -77.4650, ["love beach"], True),
    ("Humes House @ Hillcrest", 25.0560, -77.3480, ["humes", "hillcrest"], True),
    ("Palm Cay", 25.0230, -77.2770, ["palm cay"], True),
    ("Cabbage Beach", 25.0890, -77.3180, ["cabbage"], True),
    # Popular tourist spots priced by distance (not on the fixed-rate list)
    ("Sears Hill / Sears Road", 25.0727, -77.3299, ["sears hill", "sears road", "sears addition", "montrose avenue"], False),
    ("Emerald Wave (484 West Bay St, Cable Beach)", 25.0761, -77.4166, ["emerald wave", "emerald waves", "484 west bay"], False),
    ("West Wind Club (428 West Bay St, Cable Beach)", 25.0773, -77.4070, ["west wind", "westwind", "west winds", "westwinds", "westwind club", "westwind i", "westwind ii", "west wind ii", "428 west bay"], False),
    ("Mackey Street Airbnb (Mackey St, Nassau)", 25.0745, -77.3287, ["mackey street", "mackey st", "mackey street airbnb", "macket street", "mackay street", "mackey airbnb"], False),
    ("Paradise Island Ferry Terminal (Blue Lagoon / Dolphin Encounters)", 25.0812, -77.3252, ["ferry terminal", "blue lagoon ferry", "dolphin encounters", "one marina drive"], False),
    ("Sea Breeze Lane (Sea Breeze Estates)", 25.0258, -77.3144, ["sea breeze", "seabreeze", "sea breeze lane", "sea breeze estates"], False),




    ("Queen's Staircase / Fort Fincastle", 25.0747, -77.3397, ["queen's staircase", "queens staircase", "fort fincastle", "water tower"], False),
    ("Fort Charlotte", 25.0779, -77.3601, ["fort charlotte"], False),
    ("Ardastra Gardens & Zoo", 25.0768, -77.3654, ["ardastra", "flamingo"], False),
    ("Nassau Botanic Gardens", 25.0762, -77.3685, ["botanic"], False),
    ("Clifton Heritage National Park", 25.0072, -77.5486, ["clifton"], False),
    ("Graycliff Hotel & Chocolatier", 25.0763, -77.3449, ["graycliff"], False),
    ("John Watling's Distillery", 25.0758, -77.3462, ["john watling", "watlings", "buena vista"], False),
    ("Pirates of Nassau Museum", 25.0775, -77.3433, ["pirates of nassau", "pirate museum"], False),
    ("Straw Market", 25.0782, -77.3425, ["straw market"], False),
    ("Parliament Square", 25.0778, -77.3418, ["parliament"], False),
    ("Government House", 25.0762, -77.3436, ["government house"], False),
    ("British Colonial Hilton", 25.0790, -77.3455, ["british colonial", "hilton"], False),
    ("Margaritaville Beach Resort", 25.0795, -77.3448, ["margaritaville"], False),
    ("Potter's Cay Dock", 25.0790, -77.3290, ["potter's cay", "potters cay"], False),
    ("Long Wharf Beach / Western Esplanade", 25.0806, -77.3510, ["long wharf", "western esplanade"], False),
    ("Saunders Beach", 25.0793, -77.3740, ["saunders"], False),
    ("Goodman's Bay", 25.0794, -77.3920, ["goodman"], False),
    ("Sandals Royal Bahamian", 25.0785, -77.4245, ["sandals"], False),
    ("Melia Nassau Beach", 25.0800, -77.4150, ["melia"], False),
    ("Sandyport", 25.0700, -77.4740, ["sandyport"], False),
    ("Old Fort Bay", 25.0560, -77.5170, ["old fort bay"], False),
    ("Orange Hill Beach", 25.0670, -77.4800, ["orange hill"], False),
    ("Gambier Village", 25.0610, -77.4950, ["gambier"], False),
    ("Jaws Beach", 24.9960, -77.5360, ["jaws beach"], False),
    ("Albany Resort", 24.9970, -77.5320, ["albany"], False),
    ("South Ocean", 24.9930, -77.5150, ["south ocean"], False),
    ("Coral Harbour", 24.9835, -77.4680, ["coral harbour", "coral harbor"], False),
    ("Carmichael Road", 25.0150, -77.3900, ["carmichael"], False),
    ("The Mall at Marathon", 25.0500, -77.3240, ["marathon"], False),
    ("Princess Margaret Hospital", 25.0710, -77.3365, ["princess margaret", "pmh"], False),
    ("Doctors Hospital", 25.0730, -77.3410, ["doctors hospital"], False),
    ("Bahamas National Trust — The Retreat", 25.0590, -77.3000, ["the retreat", "national trust"], False),
    ("Fox Hill", 25.0470, -77.2950, ["fox hill"], False),
    ("Yamacraw Beach", 25.0215, -77.2610, ["yamacraw"], False),
    ("Warwick Paradise Island", 25.0858, -77.3330, ["warwick"], False),
    ("Riu Palace Paradise Island", 25.0870, -77.3150, ["riu"], False),
    ("One&Only Ocean Club", 25.0880, -77.3035, ["ocean club", "one&only", "one and only", "four seasons"], False),
    ("Hurricane Hole Marina", 25.0838, -77.3290, ["hurricane hole"], False),
    ("Versailles Gardens", 25.0870, -77.3020, ["versailles"], False),
    ("Rawson Square", 25.0777, -77.3412, ["rawson"], False),
    ("Educulture Junkanoo Museum", 25.0712, -77.3372, ["educulture", "junkanoo museum"], False),
    ("Pompey Museum (Vendue House)", 25.0780, -77.3437, ["pompey", "vendue house"], False),
    ("Christ Church Cathedral", 25.0776, -77.3430, ["christ church"], False),
    ("National Art Gallery of The Bahamas", 25.0755, -77.3455, ["national art gallery", "villa doyle"], False),
    ("Nassau Public Library (Old Gaol)", 25.0770, -77.3410, ["public library", "old gaol"], False),
    ("Bahamas Rum Cake Factory", 25.0772, -77.3440, ["rum cake"], False),
    ("Fort Montagu", 25.0785, -77.3095, ["fort montagu", "fort montague"], False),
    ("Blackbeard's Tower", 25.0640, -77.2860, ["blackbeard"], False),
    ("Nassau Yacht Haven", 25.0792, -77.3290, ["yacht haven"], False),
    ("The Cloisters (Paradise Island)", 25.0884, -77.3050, ["cloisters"], False),
    ("Ocean Club Golf Course", 25.0915, -77.2840, ["ocean club golf"], False),
    ("Blue Lagoon Island Ferry (Paradise Island)", 25.0845, -77.3270, ["blue lagoon ferry", "blue lagoon island ferry"], False),
    ("Royal Blue Golf Club (Baha Mar)", 25.0720, -77.4140, ["royal blue golf"], False),
    ("Delaporte Point", 25.0720, -77.4560, ["delaporte"], False),
    ("Nirvana Beach", 25.0745, -77.4700, ["nirvana beach"], False),
    ("Primeval Forest National Park", 25.0230, -77.4440, ["primeval forest"], False),
    ("Stuart Cove's Dive Bahamas", 24.9935, -77.5300, ["stuart cove"], False),
    ("Westwinds (vacation rentals)", 25.0730, -77.4440, ["westwinds", "west winds"], False),
    ("Westridge (vacation rentals)", 25.0640, -77.4320, ["westridge"], False),
    ("Prospect Ridge (vacation rentals)", 25.0580, -77.4100, ["prospect ridge"], False),
    ("Tropical Gardens (vacation rentals)", 25.0750, -77.4840, ["tropical gardens"], False),
    ("Mount Pleasant Village (vacation rentals)", 25.0640, -77.5230, ["mount pleasant"], False),
    ("Montagu Heights (vacation rentals)", 25.0740, -77.3110, ["montagu heights"], False),
    ("Eastern Road / Village Road (vacation rentals)", 25.0700, -77.2990, ["eastern road", "village road"], False),
    ("Winton Heights (vacation rentals)", 25.0560, -77.2850, ["winton"], False),
    ("Port New Providence (vacation rentals)", 25.0380, -77.2790, ["port new providence"], False),
    ("Bayview Village (Paradise Island)", 25.0855, -77.3110, ["bayview village", "bay view village"], False),
    ("Paradise Harbour Club (Paradise Island)", 25.0840, -77.2960, ["paradise harbour"], False),
    # Popular Airbnb / vacation-rental neighbourhoods (distance-priced)
    ("Caves Heights (Airbnb area)", 25.0690, -77.4580, ["caves heights", "the caves"], False),
    ("Vista Marina (Airbnb area)", 25.0750, -77.4620, ["vista marina"], False),
    ("Rock Point (Airbnb area)", 25.0710, -77.4880, ["rock point"], False),
    ("Charlotteville (Airbnb area)", 25.0670, -77.5110, ["charlotteville"], False),
    ("Westward Villas (Airbnb area)", 25.0450, -77.4250, ["westward villas"], False),
    ("Lake Cunningham (Airbnb area)", 25.0480, -77.4000, ["lake cunningham"], False),
    ("Stapledon Gardens (Airbnb area)", 25.0560, -77.3790, ["stapledon"], False),
    ("Chippingham (Airbnb area)", 25.0700, -77.3700, ["chippingham"], False),
    ("Palmdale (Airbnb area)", 25.0680, -77.3460, ["palmdale"], False),
    ("Centreville / Collins Avenue (Airbnb area)", 25.0690, -77.3360, ["centreville", "collins avenue", "collins ave"], False),
    ("Highland Park (Airbnb area)", 25.0590, -77.3340, ["highland park"], False),
    ("Blair Estates (Airbnb area)", 25.0650, -77.3000, ["blair estates", "blair"], False),
    ("Camperdown (Airbnb area)", 25.0480, -77.3050, ["camperdown"], False),
    ("Elizabeth Estates (Airbnb area)", 25.0480, -77.2770, ["elizabeth estates"], False),
    ("South Beach (Airbnb area)", 25.0080, -77.3450, ["south beach"], False),
    ("Venetia Estates / Bel-Air (Airbnb area)", 24.9990, -77.4500, ["venetia", "bel-air", "bel air estates"], False),
    ("Love Beach Condos (Airbnb area)", 25.0765, -77.4680, ["love beach condo", "love beach condos"], False),
    ("Cable Beach Condos (Airbnb area)", 25.0798, -77.3990, ["cable beach condo", "cable beach condos", "cable beach airbnb"], False),
    ("Paradise Island Airbnb (Harbour Drive)", 25.0853, -77.3230, ["paradise island airbnb", "harbour drive"], False),
    # Famous guest Airbnb / vacation-rental complexes and streets (distance-priced)
    ("The Reef at Atlantis (Airbnb condos)", 25.0868, -77.3262, ["the reef at atlantis", "reef atlantis", "the reef"], False),
    ("Harborside Resort at Atlantis (Airbnb villas)", 25.0838, -77.3243, ["harborside", "harbourside"], False),
    ("Ocean Club Residences & Marina (Airbnb)", 25.0866, -77.3058, ["ocean club residences"], False),
    ("Ocean Club Estates (Airbnb villas)", 25.0905, -77.2950, ["ocean club estates"], False),
    ("Paradise Island Beach Club (Airbnb)", 25.0888, -77.3098, ["paradise island beach club"], False),
    ("Sunrise Beach Club & Villas (Airbnb)", 25.0892, -77.3082, ["sunrise beach club", "sunrise beach villas"], False),
    ("Bay Street Condos / The Pointe (Airbnb)", 25.0790, -77.3443, ["the pointe", "pointe nassau"], False),
    ("One Cable Beach (Airbnb condos)", 25.0802, -77.4022, ["one cable beach"], False),
    ("Goldwynn Residences, Cable Beach (Airbnb)", 25.0792, -77.3885, ["goldwynn", "goldwyn"], False),
    ("The Grove, West Bay Street (Airbnb area)", 25.0785, -77.3800, ["the grove"], False),
    ("Sandyport Townhouses (Airbnb)", 25.0705, -77.4752, ["sandyport townhouse", "sandyport airbnb"], False),
    ("Old Fort Bay Residences (Airbnb)", 25.0565, -77.5160, ["old fort bay residence", "old fort bay airbnb"], False),
    ("Albany Residences (Airbnb)", 24.9975, -77.5310, ["albany residence", "albany airbnb"], False),
    ("Palm Cay Marina Residences (Airbnb)", 25.0235, -77.2775, ["palm cay residence", "palm cay airbnb"], False),
    ("Montagu Bay / East Bay Condos (Airbnb)", 25.0792, -77.3060, ["montagu bay", "east bay condo"], False),
    ("East Bay Street (Airbnb area)", 25.0792, -77.3210, ["east bay street", "east bay st"], False),
    ("Shirley Street (Airbnb area)", 25.0752, -77.3255, ["shirley street", "shirley st"], False),
    ("Pinewood Gardens (Airbnb area)", 25.0385, -77.3310, ["pinewood"], False),
    ("Golden Gates (Airbnb area)", 25.0300, -77.3650, ["golden gates"], False),
    ("Gleniston Gardens (Airbnb area)", 25.0455, -77.3250, ["gleniston"], False),
    ("Imperial Park (Airbnb area)", 25.0540, -77.3140, ["imperial park"], False),
    ("Coral Harbour Canal Homes (Airbnb)", 24.9850, -77.4660, ["coral harbour canal", "coral harbour airbnb"], False),
    ("Lyford Cay Villas (Airbnb)", 25.0195, -77.5180, ["lyford cay villa", "lyford cay airbnb"], False),
    # Famous hotels (distance-priced). Baha Mar's Grand Hyatt/SLS/Rosewood and the Atlantis towers use the flat-rate Baha Mar / Atlantis stops.
    ("Comfort Suites Paradise Island (hotel)", 25.0846, -77.3237, ["comfort suites"], False),
    ("Club Land'Or Resort, Paradise Island (hotel)", 25.0850, -77.3175, ["club land'or", "club landor", "land or"], False),
    ("Breezes Resort, Cable Beach (hotel)", 25.0800, -77.4210, ["breezes"], False),
    ("Quality Inn Cable Beach (hotel)", 25.0795, -77.3980, ["quality inn"], False),
    ("Courtyard by Marriott, Junkanoo Beach (hotel)", 25.0805, -77.3480, ["courtyard", "marriott"], False),
    ("Towne Hotel, Downtown Nassau", 25.0765, -77.3420, ["towne hotel"], False),
    ("El Greco Hotel, West Bay Street", 25.0790, -77.3485, ["el greco"], False),
    ("Ocean Spray Hotel, West Bay Street", 25.0798, -77.3500, ["ocean spray"], False),
    ("Nassau Harbour Club Hotel & Marina", 25.0792, -77.3170, ["harbour club", "nassau harbour club"], False),
    ("Orange Hill Beach Inn (hotel)", 25.0700, -77.4790, ["orange hill beach inn", "orange hill inn"], False),
    ("A Stone's Throw Away (boutique hotel)", 25.0745, -77.4870, ["stones throw", "stone's throw"], False),
]


_PLACES: list = [(n, la, lo, al, c) for n, la, lo, al, c in NASSAU_PLACES]


async def load_places(db) -> None:
    global _PLACES
    rows = await db.nassau_places.find({"active": {"$ne": False}}).sort("name", 1).to_list(1000)
    _PLACES = [(r["name"], float(r["lat"]), float(r["lng"]), list(r.get("aliases") or []), bool(r.get("fixed_endpoint")))
               for r in rows if r.get("lat") is not None and r.get("lng") is not None]


async def get_rates(db) -> tuple:
    cfg = await db.site_config.find_one({"_id": "main"}, {"custom_base_usd": 1, "custom_per_km_usd": 1}) or {}
    base = cfg.get("custom_base_usd")
    per_km = cfg.get("custom_per_km_usd")
    return (float(base) if base is not None else CUSTOM_BASE_USD,
            float(per_km) if per_km is not None else CUSTOM_PER_KM_USD)


def extra_place_labels() -> list:
    return [p[0] for p in _PLACES if not p[4]]


_PI_WORDS = ("paradise island", "atlantis", "ocean club", "one&only", "one and only", "marina village", "cabbage beach",
             "cove atlantis", "royal towers", "harborside", "hurricane hole", "warwick", "riu palace", "versailles",
             "comfort suites paradise", "paradise harbour", "paradise beach", "pi bridge", "paradise")


_COORD_RE = re.compile(r"(-?\d{1,2}\.\d{3,})\s*,\s*(-?\d{1,3}\.\d{3,})")


def coords_in(text: str):
    """(lat, lng) from a guest's pinned location / pasted maps link, if it's on New Providence."""
    m = _COORD_RE.search(str(text or ""))
    if not m:
        return None
    lat, lng = float(m.group(1)), float(m.group(2))
    return (lat, lng) if 24.9 <= lat <= 25.15 and -77.6 <= lng <= -77.2 else None


def _on_paradise(lat: float, lng: float) -> bool:
    return lat >= 25.083 and -77.345 <= lng <= -77.27


def crosses_paradise(*texts) -> bool:
    """True when any pickup / stop / drop-off is on Paradise Island (needs the $2 bridge toll pass)."""
    if any((c := coords_in(t)) and _on_paradise(*c) for t in texts if t):
        return True
    words = set(_PI_WORDS)
    for name, lat, lng, aliases, _core in _PLACES:
        if _on_paradise(lat, lng):
            words.update([name.lower(), *[a.lower() for a in aliases]])
    blob = " | ".join(_norm(t) for t in texts if t)
    return any(w in blob for w in words)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower().replace("’", "'")).strip()


def _known(text: str):
    t = _norm(text)
    best, best_len = None, 0
    for name, lat, lng, aliases, _core in _PLACES:
        for a in [name.lower(), *aliases]:
            if a in t and len(a) > best_len:
                best, best_len = (lat, lng), len(a)
    return best


async def seed_places(db) -> None:
    for name, lat, lng, aliases, core in NASSAU_PLACES:
        await db.nassau_places.update_one({"name": name}, {"$setOnInsert": {"lat": lat, "lng": lng, "aliases": aliases, "fixed_endpoint": core, "active": True}}, upsert=True)
    async for r in db.nassau_places.find({"id": {"$exists": False}}, {"_id": 1}):
        await db.nassau_places.update_one({"_id": r["_id"]}, {"$set": {"id": uuid.uuid4().hex[:10]}})
    await load_places(db)


async def geocode(text: str, db):
    pin = coords_in(text)
    if pin:
        return pin
    hit = _known(text)
    if hit:
        return hit
    key = _norm(text)
    if not key:
        return None
    cached = await db.geo_cache.find_one({"q": key})
    if cached:
        return (cached["lat"], cached["lng"]) if cached.get("lat") is not None else None
    lat = lng = None
    try:
        async with httpx.AsyncClient(timeout=6.0, headers={"User-Agent": "RoxTaxi/1.0 (roxtaxi.com)"}) as c:
            r = await c.get("https://nominatim.openstreetmap.org/search", params={
                "q": f"{text}, New Providence, Bahamas", "format": "json", "limit": 1,
                "countrycodes": "bs", "viewbox": _VIEWBOX, "bounded": 1})
            rows = r.json() if r.status_code == 200 else []
            if rows:
                lat, lng = float(rows[0]["lat"]), float(rows[0]["lon"])
    except Exception as ex:  # noqa: BLE001
        logging.warning("geocode failed for %r: %s", text, ex)
        return None  # don't cache transient failures
    await db.geo_cache.update_one({"q": key}, {"$set": {"lat": lat, "lng": lng}}, upsert=True)
    return (lat, lng) if lat is not None else None


def _haversine_km(a, b) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


async def road_km(a, b) -> float:
    try:
        async with httpx.AsyncClient(timeout=4.0) as c:
            r = await c.get(f"https://router.project-osrm.org/route/v1/driving/{a[1]},{a[0]};{b[1]},{b[0]}",
                            params={"overview": "false"})
            d = r.json()
            if d.get("code") == "Ok":
                return d["routes"][0]["distance"] / 1000.0
    except Exception:  # noqa: BLE001
        pass
    return _haversine_km(a, b) * 1.3  # typical Nassau road winding


async def distance_fare(from_text: str, to_text: str, db) -> dict:
    a = await geocode(from_text, db)
    b = await geocode(to_text, db)
    missing = from_text if not a else to_text if not b else None
    if missing:
        return {"ok": False, "error": f"We couldn't find \"{missing}\" on the Nassau map. Try a nearby landmark or WhatsApp us."}
    km = round(max(0.5, await road_km(a, b)), 1)
    base, per_km = await get_rates(db)
    fare = float(math.floor(base + per_km * km + 0.5))
    return {"ok": True, "km": km, "fare": fare, "base": base, "per_km": per_km}
