"""Cities and geographic features (approximate coordinates), place resolution."""
import re


CITIES = {
    "london": (51.51, -0.13), "paris": (48.86, 2.35), "madrid": (40.42, -3.70), "lisbon": (38.72, -9.14),
    "rome": (41.90, 12.50), "berlin": (52.52, 13.40), "moscow": (55.75, 37.62), "istanbul": (41.01, 28.98),
    "baghdad": (33.31, 44.37), "cairo": (30.04, 31.24), "tehran": (35.69, 51.39), "riyadh": (24.71, 46.68),
    "delhi": (28.61, 77.21), "new delhi": (28.61, 77.21), "mumbai": (19.08, 72.88), "kolkata": (22.57, 88.36),
    "kathmandu": (27.72, 85.32), "dhaka": (23.81, 90.41), "islamabad": (33.68, 73.05), "lahore": (31.55, 74.34),
    "beijing": (39.90, 116.40), "shanghai": (31.23, 121.47), "tokyo": (35.68, 139.69), "seoul": (37.57, 126.98),
    "singapore": (1.35, 103.82), "jakarta": (-6.21, 106.85), "bangkok": (13.76, 100.50), "hanoi": (21.03, 105.85),
    "sydney": (-33.87, 151.21), "canberra": (-35.28, 149.13), "wellington": (-41.29, 174.78),
    "washington": (38.91, -77.04), "new york": (40.71, -74.01), "los angeles": (34.05, -118.24),
    "mexico city": (19.43, -99.13), "havana": (23.11, -82.37), "panama city": (8.98, -79.52),
    "bogota": (4.71, -74.07), "lima": (-12.05, -77.04), "cusco": (-13.53, -71.97), "quito": (-0.18, -78.47),
    "la paz": (-16.49, -68.12), "santiago": (-33.45, -70.67), "valparaiso": (-33.05, -71.62),
    "buenos aires": (-34.60, -58.38), "montevideo": (-34.90, -56.16), "sao paulo": (-23.55, -46.63),
    "rio de janeiro": (-22.91, -43.17), "brasilia": (-15.79, -47.88), "caracas": (10.48, -66.90),
    "punta arenas": (-53.16, -70.91), "arica": (-18.48, -70.31), "antofagasta": (-23.65, -70.40),
    "temuco": (-38.74, -72.60), "easter island": (-27.11, -109.35), "tordesillas": (41.50, -4.99),
    "cape town": (-33.92, 18.42), "nairobi": (-1.29, 36.82), "lagos": (6.52, 3.38), "addis ababa": (9.03, 38.74),
    "khartoum": (15.50, 32.56), "timbuktu": (16.77, -3.01), "athens": (37.98, 23.73), "vienna": (48.21, 16.37),
    "warsaw": (52.23, 21.01), "kyiv": (50.45, 30.52), "stockholm": (59.33, 18.07), "amsterdam": (52.37, 4.90),
    "jerusalem": (31.77, 35.22), "mecca": (21.42, 39.83), "karachi": (24.86, 67.01), "colombo": (6.93, 79.86),
    "thimphu": (27.47, 89.64), "lhasa": (29.65, 91.12), "kabul": (34.56, 69.21), "tashkent": (41.30, 69.24),
    "ulaanbaatar": (47.89, 106.91), "manila": (14.60, 120.98), "gibraltar": (36.14, -5.35),
    "ushuaia": (-54.80, -68.30), "magellan strait": (-53.5, -70.5), "cape horn": (-55.98, -67.27),
}

# Approximate geographic feature geometry (lat, lon).
FEATURES = {
    "andes": ("mountain", [(10, -72.5), (7, -73.5), (3, -76.5), (-1, -78.5), (-6, -78), (-10, -76.5), (-14, -72.5), (-18, -69.5),
                          (-22, -68.5), (-26, -68.5), (-30, -70), (-35, -70.3), (-40, -71.5), (-45, -72.2), (-50, -73), (-54, -70.5)]),
    "himalayas": ("mountain", [(35, 73.5), (33, 77), (31, 79.5), (29.5, 82.5), (28.2, 85.5), (27.8, 88), (27.5, 91), (28, 94.5)]),
    "alps": ("mountain", [(43.8, 7.2), (45.3, 6.8), (46.3, 8), (46.6, 10), (47, 12), (47.3, 14), (47.6, 15.8)]),
    "rockies": ("mountain", [(60, -126), (55, -122.5), (50, -116.5), (45, -111), (40, -106), (36, -105.8), (32.5, -107)]),
    "urals": ("mountain", [(68, 66.5), (64, 60.5), (60, 59.5), (56, 59.7), (52, 58.8), (50.5, 57.5)]),
    "caucasus": ("mountain", [(44.6, 37.4), (43.6, 40.5), (42.7, 43.5), (42, 46.5), (41.3, 48.3)]),
    "atlas": ("mountain", [(35.8, -5.3), (33.8, -4.5), (32, -6), (31, -8.5), (30.3, -9.5)]),
    "appalachians": ("mountain", [(47, -69), (44, -71), (41, -73), (38, -79), (35, -82), (33, -84)]),
    "pyrenees": ("mountain", [(43.3, -1.8), (42.7, -0.5), (42.5, 1), (42.6, 2.5), (42.4, 3.2)]),
    "carpathians": ("mountain", [(49, 22), (49.3, 24), (48.5, 26), (47.5, 25.5), (46, 24), (45.5, 23)]),
    "great dividing range": ("mountain", [(-16, 145), (-20, 148), (-25, 151), (-30, 152), (-35, 149), (-38, 146)]),
    "nile": ("river", [(31.4, 30.6), (30, 31.2), (25.7, 32.6), (24, 32.9), (21.8, 31.3), (19, 30.5), (15.6, 32.5), (9.5, 31.7), (4.8, 31.6), (1.5, 32.5), (0, 32.4)]),
    "amazon": ("river", [(-0.2, -50.2), (-2, -53), (-2.5, -56), (-3.1, -60), (-3.4, -64), (-4.2, -69.9), (-4, -73.2), (-5.5, -74.5), (-10, -76)]),
    "ganges": ("river", [(22, 89.5), (24.5, 88.2), (25.3, 85.2), (25.4, 83), (27, 80.2), (29, 78.5), (31, 79)]),
    "indus": ("river", [(24, 67.5), (27, 68.5), (30, 71), (32, 71.5), (34, 72), (35.5, 74.5)]),
    "danube": ("river", [(45.2, 29.7), (44, 26.5), (44.5, 22.5), (45.2, 19.8), (47.5, 19), (48.2, 16.5), (48.3, 13.5), (48.5, 9.5)]),
    "mississippi": ("river", [(29.1, -89.2), (32, -91), (35, -90), (38.6, -90.2), (41.5, -90.5), (44.9, -93.2), (47.2, -95.2)]),
    "yangtze": ("river", [(31.2, 121.8), (30.6, 114.3), (30.7, 111.3), (29.7, 106.5), (28.8, 104.6), (27.5, 101.5), (30, 98), (33, 96)]),
    "congo": ("river", [(-6.3, 25.9), (-4, 23.5), (-2, 20.5), (1, 18), (3.2, 17.4), (5.5, 12.4), (6, 10.2)]),
    "niger": ("river", [(9.5, -10.7), (12.3, -8.7), (14.8, -4), (17, -3), (16, 0), (13, 4), (7, 6), (5.3, 6.7)]),
    "mekong": ("river", [(33, 94), (28, 98), (23, 100), (19, 101), (15, 105), (11, 105), (9, 106)]),
    "volga": ("river", [(57, 32), (56, 38), (54, 43), (51, 47), (48, 47), (46, 48)]),
    "rhine": ("river", [(46.5, 9.5), (47.5, 8), (48.5, 7.5), (49.5, 8), (50.5, 7.5), (51.5, 6.5), (52, 4.2)]),
    "euphrates": ("river", [(39, 40), (37.5, 38), (35, 39), (33, 41), (31, 44), (30, 47.5)]),
    "tigris": ("river", [(39, 41), (37, 43), (35, 44), (33, 44), (31, 47)]),
    "colorado river": ("river", [(40, -106), (38, -110), (36, -112), (35, -114), (32, -114.5)]),
    "yellow river": ("river", [(34.8, 96.5), (36, 104), (38, 111), (35.5, 113), (37.5, 117), (37.5, 119)]),
    "amazon rainforest": ("forest", [(-5, -80), (-11, -76), (-13, -70), (-12, -63), (-10, -57), (-6, -51), (1, -48), (5, -52), (7, -60), (6, -66), (2, -72), (-1, -77), (-5, -80)]),
    "congo rainforest": ("forest", [(-5, 12), (-5, 16), (-3, 20), (-4, 24), (-2, 28), (2, 29), (4, 25), (5, 20), (4, 16), (1, 13), (-2, 12), (-5, 12)]),
    "silk road": ("route", [(34.3, 108.9), (36, 103.8), (40.1, 94.7), (39.5, 76), (39.6, 66.9), (36.3, 59.6), (35.7, 51.4), (33.3, 44.4), (36.2, 37.1), (41, 29)]),
}

FEATURE_MENTION_ALIASES = {
    "amazon river": "amazon",
    "river amazon": "amazon",
    "nile river": "nile",
    "river nile": "nile",
    "amazon forest": "amazon rainforest",
    "rainforest of the amazon": "amazon rainforest",
    "congo forest": "congo rainforest",
    "rainforest of the congo": "congo rainforest",
    "rocky mountains": "rockies",
    "himalayan mountains": "himalayas",
    "himalaya": "himalayas",
}


def mentioned_features(text):
    """Return catalog features named in narration, in order of mention."""
    text = str(text or "").lower()
    terms = [(name, name) for name in FEATURES]
    terms.extend(FEATURE_MENTION_ALIASES.items())
    matches = []
    for phrase, feature in terms:
        match = re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text)
        if match:
            matches.append((match.start(), -len(phrase), match.end(), feature))

    found, occupied = [], []
    for start, _, end, feature in sorted(matches):
        if any(start < prev_end and end > prev_start for prev_start, prev_end in occupied):
            continue
        occupied.append((start, end))
        if feature not in found:
            found.append(feature)
    return found


def resolve(geo, spec):
    """spec: [lat, lon] | city | country | feature -> (lat, lon) or None"""
    if spec is None:
        return None
    if isinstance(spec, (list, tuple)) and len(spec) == 2:
        try:
            return float(spec[0]), float(spec[1])
        except Exception:
            return None
    s = str(spec).strip().lower()
    if s in CITIES:
        return CITIES[s]
    c = geo.find(s)
    if c:
        return c.center
    if s in FEATURES:
        pts = FEATURES[s][1]
        return pts[len(pts) // 2]
    return None
