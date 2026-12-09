"""Turn a New York City street address into map coordinates.

Uses NYC Planning's GeoSearch service (https://geosearch.planninglabs.nyc),
which is free, needs no API key and covers the five boroughs only. Its data
comes from the city's Property Address Directory and is refreshed quarterly.
"""

import json
import math
import re
from dataclasses import dataclass
from decimal import Decimal
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

GEOSEARCH_URL = "https://geosearch.planninglabs.nyc/v2/search"
AUTOCOMPLETE_URL = "https://geosearch.planninglabs.nyc/v2/autocomplete"
TIMEOUT_SECONDS = 5
AUTOCOMPLETE_LIMIT = 5

# Coordinates are stored rounded to 3 decimal places (about 100 m), so a
# caregiver's exact home is never kept or shown.
COORDINATE_PLACES = Decimal("0.001")

EARTH_RADIUS_MILES = 3958.8


class GeocodingUnavailable(Exception):
    """The GeoSearch service could not be reached or sent a bad response."""


@dataclass(frozen=True)
class Location:
    latitude: Decimal
    longitude: Decimal
    neighborhood: str
    borough: str
    label: str = (
        ""  # the matched address, e.g. "70 WASHINGTON SQUARE SOUTH, New York, NY, USA"
    )


# A leading house number such as "70" or Queens-style "31-00".
HOUSE_NUMBER = re.compile(r"^\s*(\d+(?:-\d+)?)\b")


ZIP_CODE = re.compile(r"^\d{5}$")

# GeoSearch puts the best-known address first even when the text names another
# borough ("215 6th Ave, Brooklyn" came back as 215 6 Avenue in SoHo), so when
# a borough is typed after the street, look through this many matches for one
# in that borough.
BOROUGH_MATCHES = 10
BOROUGHS = {
    "manhattan": "Manhattan",
    "brooklyn": "Brooklyn",
    "queens": "Queens",
    "bronx": "Bronx",
    "the bronx": "Bronx",
    "staten island": "Staten Island",
}
BOROUGH_AT_END = re.compile(
    r"(?:^|[\s,])(manhattan|brooklyn|queens|(?:the )?bronx|staten island)"
    r"(?:,?\s*(?:ny|new york))?(?:,?\s*\d{5})?\s*$",
    re.IGNORECASE,
)


# Spellings of the same street word, so "6th Ave" matches "6 AVENUE".
STREET_WORDS = {
    "ave": "avenue",
    "av": "avenue",
    "st": "street",
    "str": "street",
    "blvd": "boulevard",
    "pl": "place",
    "rd": "road",
    "dr": "drive",
    "sq": "square",
    "pkwy": "parkway",
    "ln": "lane",
    "ct": "court",
    "ter": "terrace",
    "hwy": "highway",
    "e": "east",
    "w": "west",
    "n": "north",
    "s": "south",
}
ORDINAL = re.compile(r"^(\d+)(?:st|nd|rd|th)$")


def _street_words(text):
    """The street part of an address as comparable words:
    "215 6th Ave, Brooklyn" -> ["6", "avenue"]."""
    street = HOUSE_NUMBER.sub("", text.split(",")[0]).lower()
    words = []
    for word in re.findall(r"[a-z0-9]+", street):
        ordinal = ORDINAL.match(word)
        words.append(ordinal.group(1) if ordinal else STREET_WORDS.get(word, word))
    return words


def typed_borough(address):
    """The borough written after the street ("215 6th Ave, Brooklyn" ->
    "Brooklyn"), or "". A borough inside a street name ("Queens Blvd") or
    alone doesn't count."""
    match = BOROUGH_AT_END.search(address or "")
    if not match or not address[: match.start(1)].strip(" ,"):
        return ""
    return BOROUGHS[match.group(1).lower()]


def _zip_code_location(code):
    """The center of an NYC ZIP code as a Location, or None if it isn't one."""
    from .search import find_zip_code, zip_codes

    if find_zip_code(code) is None:
        return None
    place = zip_codes()[code]
    return Location(
        latitude=_round(place["latitude"]),
        longitude=_round(place["longitude"]),
        neighborhood=place["neighborhood"],
        borough=place["borough"],
        label=code,
    )


def _round(value):
    return Decimal(str(value)).quantize(COORDINATE_PLACES)


@dataclass(frozen=True)
class Suggestion:
    address: str  # e.g. "70 Washington Square South, Manhattan"
    neighborhood: str
    borough: str


def _fetch(url, params):
    """GET a GeoSearch URL and return its JSON. Raises GeocodingUnavailable."""
    request = Request(
        f"{url}?{urlencode(params)}",
        headers={"User-Agent": "PawPal (NYU course project)"},
    )
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.load(response)
    except (URLError, TimeoutError, ValueError) as error:
        raise GeocodingUnavailable(str(error)) from error


def _street(label):
    """ "70 WASHINGTON SQUARE SOUTH, New York, NY, USA" -> "70 Washington Square South"."""
    return " ".join(word.capitalize() for word in label.split(",")[0].split())


def autocomplete(text):
    """Up to AUTOCOMPLETE_LIMIT NYC addresses that start like `text`.

    Raises GeocodingUnavailable if the service can't be reached.
    """
    text = (text or "").strip()
    if len(text) < 3:
        return []
    data = _fetch(AUTOCOMPLETE_URL, {"text": text, "size": AUTOCOMPLETE_LIMIT})
    suggestions = []
    for feature in data.get("features") or []:
        properties = feature.get("properties", {})
        street = _street(properties.get("label") or "")
        borough = properties.get("borough") or ""
        if not street:
            continue
        suggestions.append(
            Suggestion(
                address=f"{street}, {borough}" if borough else street,
                neighborhood=properties.get("neighbourhood") or "",
                borough=borough,
            )
        )
    return suggestions


def geocode(address):
    """Return the Location of an NYC address, or None if it isn't found.

    Raises GeocodingUnavailable if the service can't be reached.
    """
    address = (address or "").strip()
    if not address:
        return None

    # A bare ZIP code: GeoSearch reads "10012" as a house number and answers
    # "10012 4 Avenue, Brooklyn" (#334), so use the ZIP code's own area.
    if ZIP_CODE.match(address):
        return _zip_code_location(address)

    borough = typed_borough(address)
    data = _fetch(
        GEOSEARCH_URL, {"text": address, "size": BOROUGH_MATCHES if borough else 1}
    )

    features = data.get("features") or []
    typed = HOUSE_NUMBER.match(address)
    if borough:
        # Only matches in the borough that was typed and, for an address,
        # on the same street ("215 6th Ave, Brooklyn" isn't 215 North 6th
        # Street) (C-09, O-01).
        street = _street_words(address[: BOROUGH_AT_END.search(address).start(1)])
        features = [
            f
            for f in features
            if f.get("properties", {}).get("borough") == borough
            and (
                not typed or _street_words(f["properties"].get("label") or "") == street
            )
        ]
    for candidate in features:
        label = candidate.get("properties", {}).get("label") or ""
        matched = HOUSE_NUMBER.match(label)
        # GeoSearch always returns its closest guess, even for addresses
        # outside NYC ("1 Hudson Pl, Hoboken" comes back as "45 HUDSON PLACE,
        # Staten Island"). If a house number was typed, the match must have it.
        if not typed or (matched and typed.group(1) == matched.group(1)):
            break
        if not borough:
            return None
    else:
        return None

    longitude, latitude = candidate["geometry"]["coordinates"][:2]
    properties = candidate.get("properties", {})

    return Location(
        latitude=_round(latitude),
        longitude=_round(longitude),
        neighborhood=properties.get("neighbourhood") or "",
        borough=properties.get("borough") or "",
        label=label,
    )


def distance_miles(lat1, lng1, lat2, lng2):
    """Straight-line distance between two points on Earth, in miles."""
    lat1, lng1, lat2, lng2 = (math.radians(float(v)) for v in (lat1, lng1, lat2, lng2))
    a = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))
