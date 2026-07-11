import hashlib
import logging
import os
import re
from functools import wraps

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

_ROUTES_BASE = "https://routes.googleapis.com"
_DIRECTIONS_ENDPOINT = "/directions/v2:computeRoutes"
_MATRIX_ENDPOINT = "/distanceMatrix/v2:computeRouteMatrix"
_FIELD_LEGS = "routes.legs.distanceMeters,routes.legs.duration,routes.legs.startLocation,routes.legs.endLocation"
_FIELD_LEGS_OPT = _FIELD_LEGS + ",routes.optimizedIntermediateWaypointIndex"


def google_maps_enabled():
    """Check if Google Maps API is configured."""
    key = _api_key()
    return bool(key)


def _api_key():
    return getattr(settings, "GOOGLE_MAPS_API_KEY", None) or os.environ.get("GOOGLE_MAPS_API_KEY")


def cached(ttl_seconds=None):
    """Decorator that caches function results using a hashed key."""
    timeout = ttl_seconds or getattr(settings, "GOOGLE_MAPS_CACHE_TIMEOUT", 300)

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            raw = f"{func.__module__}.{func.__name__}:{args}:{sorted(kwargs.items())}"
            cache_key = f"gmaps:{hashlib.md5(raw.encode()).hexdigest()}"
            result = cache.get(cache_key)
            if result is not None:
                return result
            result = func(*args, **kwargs)
            cache.set(cache_key, result, timeout)
            return result
        return wrapper
    return decorator


def _coord(o):
    """Extract (lat, lng) from a Location, Waypoint, tuple, or object with lat/lng."""
    if hasattr(o, "location") and hasattr(o.location, "latitude"):
        return (o.location.latitude, o.location.longitude)
    if hasattr(o, "latitude"):
        return (o.latitude, o.longitude)
    if isinstance(o, (tuple, list)) and len(o) >= 2:
        return (float(o[0]), float(o[1]))
    return o


def _latlng(lat, lng):
    return {"latitude": lat, "longitude": lng}


def _routes_api_post(endpoint, body, field_mask):
    """POST to the Google Routes API with auth and field-mask headers."""
    key = _api_key()
    if not key:
        logger.info("Google Maps not configured; returning None")
        return None

    url = _ROUTES_BASE + endpoint
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": field_mask,
    }
    try:
        resp = requests.post(url, json=body, headers=headers, timeout=15)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as e:
        logger.warning("Google Routes API error: %s", e)
        return None


def _parse_duration(iso_duration):
    """Parse an ISO 8601 duration like '120s' into minutes (float)."""
    if not iso_duration:
        return None
    match = re.match(r"(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", iso_duration, re.IGNORECASE)
    if not match:
        return None
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = float(match.group(3) or 0)
    return round(hours * 60 + minutes + seconds / 60, 1)


def _decode_polyline(encoded):
    """Decode a Google encoded polyline into a list of (lat, lng) tuples."""
    if not encoded:
        return []
    if isinstance(encoded, str):
        encoded = encoded.encode("ascii")
    points = []
    index = 0
    length = len(encoded)
    lat = 0
    lng = 0

    while index < length:
        shift = 0
        result = 0
        while True:
            b = encoded[index] - 63
            index += 1
            result |= (b & 0x1f) << shift
            shift += 5
            if b < 0x20:
                break
        dlat = ~(result >> 1) if (result & 1) else (result >> 1)
        lat += dlat

        shift = 0
        result = 0
        while True:
            b = encoded[index] - 63
            index += 1
            result |= (b & 0x1f) << shift
            shift += 5
            if b < 0x20:
                break
        dlng = ~(result >> 1) if (result & 1) else (result >> 1)
        lng += dlng

        points.append((lat / 1e5, lng / 1e5))

    return points


# ---------------------------------------------------------------------------
# Public API — identical signatures to the previous googlemaps-based module
# ---------------------------------------------------------------------------


def get_route_legs(waypoints):
    """Compute road distances and drive times between consecutive waypoints
    using the Routes API. Falls back to haversine if API is unavailable.

    waypoints — ordered list of Location or Waypoint objects, or (lat,lng) tuples.

    Returns list of dicts: [{distance_km, duration_min}, ...]
    First entry is zero (origin).
    """
    if len(waypoints) < 2:
        return [{"distance_km": 0, "duration_min": 0} for _ in waypoints]

    result = [{"distance_km": 0, "duration_min": 0}]

    for i in range(len(waypoints) - 1):
        leg = _get_single_leg(_coord(waypoints[i]), _coord(waypoints[i + 1]))
        result.append(leg)

    return result


@cached(ttl_seconds=3600)
def _get_single_leg(origin, destination):
    """Get a single driving leg between two (lat,lng) tuples, cached for 1 hour."""
    o_lat, o_lng = origin
    d_lat, d_lng = destination

    leg = _compute_route_leg(o_lat, o_lng, d_lat, d_lng)
    if leg is not None:
        return leg

    from apps.core.utils import haversine_distance, estimate_travel_time_minutes
    dist = haversine_distance(o_lat, o_lng, d_lat, d_lng)
    return {
        "distance_km": round(dist, 2),
        "duration_min": estimate_travel_time_minutes(dist),
    }


def _compute_route_leg(o_lat, o_lng, d_lat, d_lng):
    """Call Routes API computeRoutes for a single origin → destination."""
    body = {
        "origin": {"location": {"latLng": _latlng(o_lat, o_lng)}},
        "destination": {"location": {"latLng": _latlng(d_lat, d_lng)}},
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_AWARE",
        "units": "METRIC",
    }
    data = _routes_api_post(_DIRECTIONS_ENDPOINT, body, _FIELD_LEGS)
    if not data or "routes" not in data or not data["routes"]:
        return None

    route = data["routes"][0]
    api_legs = route.get("legs", [])
    if not api_legs:
        return None

    leg = api_legs[0]
    distance_m = leg.get("distanceMeters") or 0
    duration_min = _parse_duration(leg.get("duration"))

    return {
        "distance_km": round(distance_m / 1000.0, 2),
        "duration_min": duration_min or 0,
        "start_location": {
            "lat": leg.get("startLocation", {}).get("latLng", {}).get("latitude"),
            "lng": leg.get("startLocation", {}).get("latLng", {}).get("longitude"),
        },
        "end_location": {
            "lat": leg.get("endLocation", {}).get("latLng", {}).get("latitude"),
            "lng": leg.get("endLocation", {}).get("latLng", {}).get("longitude"),
        },
    }


def get_distance_matrix(origins, destinations):
    """Call Google Routes API computeRouteMatrix.

    origins / destinations — lists of Location objects or (lat,lng) tuples.

    Returns list of rows, each row is list of {distance_km, duration_min}.
    Falls back to haversine if API unavailable.
    """
    if not google_maps_enabled():
        return _haversine_distance_matrix(origins, destinations)

    def _to_waypoint(loc):
        lat, lng = _coord(loc)
        return {"waypoint": {"location": {"latLng": _latlng(lat, lng)}}}

    body = {
        "origins": [_to_waypoint(o) for o in origins],
        "destinations": [_to_waypoint(d) for d in destinations],
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_AWARE",
    }
    data = _routes_api_post(
        _MATRIX_ENDPOINT,
        body,
        "originIndex,destinationIndex,condition,distanceMeters,duration",
    )
    if not data:
        return _haversine_distance_matrix(origins, destinations)

    # Build a 2-D matrix from the flat response
    n_origins = len(origins)
    n_dests = len(destinations)
    matrix = [[{"distance_km": None, "duration_min": None} for _ in range(n_dests)] for _ in range(n_origins)]

    for entry in data:
        oi = entry.get("originIndex")
        di = entry.get("destinationIndex")
        if oi is None or di is None:
            continue
        if entry.get("condition") == "ROUTE_EXISTS":
            distance_m = entry.get("distanceMeters") or 0
            duration_min = _parse_duration(entry.get("duration"))
            matrix[oi][di] = {
                "distance_km": round(distance_m / 1000.0, 2),
                "duration_min": duration_min or 0,
            }

    return matrix


def _haversine_distance_matrix(origins, destinations):
    """Fallback: build a distance matrix using haversine."""
    from apps.core.utils import haversine_distance, estimate_travel_time_minutes

    rows = []
    for o in origins:
        o_lat, o_lng = _coord(o)
        cells = []
        for d in destinations:
            d_lat, d_lng = _coord(d)
            dist = haversine_distance(o_lat, o_lng, d_lat, d_lng)
            cells.append({
                "distance_km": round(dist, 2),
                "duration_min": estimate_travel_time_minutes(dist),
            })
        rows.append(cells)
    return rows


@cached(ttl_seconds=3600)
def _cached_route_geometry(origin, destination, intermediates):
    """Call Google Routes API for encoded polyline, cached for 1 hour."""
    body = {
        "origin": {"location": {"latLng": _latlng(*origin)}},
        "destination": {"location": {"latLng": _latlng(*destination)}},
        "intermediates": [{"location": {"latLng": _latlng(*s)}} for s in intermediates],
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_AWARE",
        "units": "METRIC",
    }
    data = _routes_api_post(
        _DIRECTIONS_ENDPOINT,
        body,
        "routes.polyline.encodedPolyline",
    )
    if data and "routes" in data and data["routes"]:
        encoded = data["routes"][0].get("polyline", {}).get("encodedPolyline")
        if encoded:
            return encoded
    return None


def get_route_geometry(waypoints):
    """Return road-following coordinates for the given ordered waypoints.

    waypoints — ordered list of Location or Waypoint objects, or (lat,lng) tuples.

    Returns a tuple (geometry, source) where geometry is a list of [lat, lng]
    coordinate pairs along the road network (via Google Routes API overview
    polyline) and source is "google" or "straight".
    """
    if len(waypoints) < 2:
        return [], "straight"

    coords = [_coord(w) for w in waypoints]
    origin = coords[0]
    destination = coords[-1]
    intermediates = coords[1:-1]
    straight_geometry = [[lat, lng] for lat, lng in coords]

    if not google_maps_enabled():
        return straight_geometry, "straight"

    encoded = _cached_route_geometry(tuple(origin), tuple(destination), tuple(tuple(c) for c in intermediates))
    if encoded:
        decoded = [[lat, lng] for lat, lng in _decode_polyline(encoded)]
        return decoded, "google"

    logger.warning("Route geometry unavailable; falling back to straight line")
    return straight_geometry, "straight"


def get_optimized_route_order(origin, destination, stops):
    """Use the Routes API computeRoutes with optimizeWaypointOrder.

    stops — list of Location objects or (lat,lng) tuples.

    Returns a list of indices into the original stops list in the
    optimal visiting order. Falls back to nearest-neighbor greedy
    if API is unavailable.
    """
    if not google_maps_enabled():
        return _greedy_nearest_neighbor_order(origin, destination, stops)

    o_lat, o_lng = _coord(origin)
    d_lat, d_lng = _coord(destination)

    body = {
        "origin": {"location": {"latLng": _latlng(o_lat, o_lng)}},
        "destination": {"location": {"latLng": _latlng(d_lat, d_lng)}},
        "intermediates": [
            {"location": {"latLng": _latlng(*_coord(s))}} for s in stops
        ],
        "travelMode": "DRIVE",
        "routingPreference": "TRAFFIC_AWARE",
        "units": "METRIC",
        "optimizeWaypointOrder": True,
    }
    data = _routes_api_post(_DIRECTIONS_ENDPOINT, body, _FIELD_LEGS_OPT)
    if data and "routes" in data and data["routes"]:
        wp_order = data["routes"][0].get("optimizedIntermediateWaypointIndex")
        if wp_order is not None:
            return wp_order

    return _greedy_nearest_neighbor_order(origin, destination, stops)


def _greedy_nearest_neighbor_order(origin, destination, stops):
    """Fallback TSP nearest-neighbor using haversine."""
    from apps.core.utils import haversine_distance

    ordered = []
    remaining = list(range(len(stops)))
    current = _coord(origin)

    while remaining:
        nearest_idx = 0
        nearest_dist = float("inf")
        for i, idx in enumerate(remaining):
            s_lat, s_lng = _coord(stops[idx])
            d = haversine_distance(current[0], current[1], s_lat, s_lng)
            if d < nearest_dist:
                nearest_dist = d
                nearest_idx = i
        chosen = remaining.pop(nearest_idx)
        ordered.append(chosen)
        current = _coord(stops[chosen])

    return ordered
