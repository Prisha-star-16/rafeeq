"""Accessible, heat-aware trip planning.

Uses Google Directions when a key is set; otherwise estimates from distance so
the prototype works offline. The choice of option is simple, explainable rules.
"""
import json
import logging
import math
import os
from datetime import datetime, timedelta

import httpx

from app import config

log = logging.getLogger('rafeeq.trips')
HEAT_LIMIT_C = 38          # above this, keep outdoor walking very short
HEAT_MAX_WALK_M = 100
DEFAULT_MAX_WALK_M = 400
ACCESSIBLE_TAXI_BUFFER_MIN = 15
ARRIVE_EARLY_MIN = 15      # aim to arrive before the appointment


def _load_places():
    with open(os.path.join(config.DATA_DIR, 'accessible_places.json'), encoding='utf-8') as f:
        return json.load(f)['places']


PLACES = _load_places()


def find_place(query):
    q = (query or '').strip().lower()
    if not q:
        return None
    for p in PLACES:
        names = [p['name'].lower()] + [a.lower() for a in p.get('aliases', [])]
        if any(n in q or q in n for n in names):
            return p
    return None


def distance_km(a, b):
    lat1, lng1, lat2, lng2 = map(math.radians, [a['lat'], a['lng'], b['lat'], b['lng']])
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(h))


def get_temperature(lat, lng):
    try:
        r = httpx.get('https://api.open-meteo.com/v1/forecast',
                      params={'latitude': lat, 'longitude': lng, 'current': 'temperature_2m'},
                      timeout=8)
        return float(r.json()['current']['temperature_2m'])
    except Exception:
        log.warning('Weather lookup failed; assuming no heat restriction')
        return None


def _google(origin, dest, mode, arrive_by):
    params = {'origin': f"{origin['lat']},{origin['lng']}",
              'destination': f"{dest['lat']},{dest['lng']}",
              'mode': mode, 'key': config.GOOGLE_MAPS_API_KEY}
    if mode == 'transit':
        params['arrival_time'] = int(arrive_by.timestamp())
    else:
        params['departure_time'] = 'now'
    data = httpx.get('https://maps.googleapis.com/maps/api/directions/json',
                     params=params, timeout=10).json()
    if data.get('status') != 'OK':
        return None
    leg = data['routes'][0]['legs'][0]
    seconds = leg.get('duration_in_traffic', leg['duration'])['value']
    walk = sum(s['distance']['value'] for s in leg['steps'] if s.get('travel_mode') == 'WALKING')
    return {'duration_min': round(seconds / 60), 'walk_m': walk if mode == 'transit' else 0}


def get_options(origin, dest, arrive_by):
    """Returns travel options: taxi, accessible_taxi and (if available) transit."""
    driving = transit = None
    if config.GOOGLE_MAPS_API_KEY:
        try:
            driving = _google(origin, dest, 'driving', arrive_by)
            transit = _google(origin, dest, 'transit', arrive_by)
        except Exception:
            log.warning('Google Directions failed; using estimates')
    km = distance_km(origin, dest)
    if not driving:
        driving = {'duration_min': round(km / 40 * 60 + 8), 'walk_m': 0}
    if not transit and km > 2:
        transit = {'duration_min': round(km / 22 * 60 + 15), 'walk_m': 700}
    options = [
        {'mode': 'taxi', **driving},
        {'mode': 'accessible_taxi', 'duration_min': driving['duration_min'] + ACCESSIBLE_TAXI_BUFFER_MIN,
         'walk_m': 0},
    ]
    if transit:
        options.append({'mode': 'transit', **transit})
    return options


def choose_option(needs, options, temperature_c):
    """Picks the option and explains why, in plain words."""
    needs = needs or {}
    max_walk = needs.get('max_walk_m', DEFAULT_MAX_WALK_M)
    reasons = []
    if temperature_c is not None and temperature_c >= HEAT_LIMIT_C:
        max_walk = min(max_walk, HEAT_MAX_WALK_M)
        reasons.append(f'it is very hot ({temperature_c:.0f}°C), so walking is kept to a minimum')
    by_mode = {o['mode']: o for o in options}
    if needs.get('wheelchair') or needs.get('accessible_vehicle'):
        reasons.append('a wheelchair-accessible vehicle is needed')
        return by_mode['accessible_taxi'], reasons
    ok = [o for o in options if o['mode'] != 'accessible_taxi' and o['walk_m'] <= max_walk]
    if not ok:
        reasons.append('public transport needs too much walking')
        return by_mode['taxi'], reasons
    best = min(ok, key=lambda o: o['duration_min'])
    if best['mode'] == 'taxi':
        reasons.append('a taxi is the quickest option with almost no walking')
    else:
        reasons.append(f"public transport works with about {best['walk_m']} m of walking")
    return best, reasons


def plan(user, destination, arrive_by):
    """Full plan from the user's home to a destination."""
    home = user.home
    if not home or 'lat' not in home:
        return {'error': 'Home location not saved. Ask the user for their area and save it with update_profile.'}
    place = find_place(destination)
    if not place:
        return {'error': f'"{destination}" is not in the accessible places list yet. '
                         f'Known places: ' + ', '.join(p['name'] for p in PLACES)}
    if isinstance(arrive_by, str):
        arrive_by = datetime.fromisoformat(arrive_by)
    target = arrive_by - timedelta(minutes=ARRIVE_EARLY_MIN)
    options = get_options(home, place, target)
    temp = get_temperature(place['lat'], place['lng'])
    choice, reasons = choose_option(user.needs, options, temp)
    leave_by = target - timedelta(minutes=choice['duration_min'])
    return {
        'destination': place['name'],
        'recommended_mode': choice['mode'],
        'travel_minutes': choice['duration_min'],
        'walking_metres': choice['walk_m'],
        'leave_by': leave_by.isoformat(timespec='minutes'),
        'arrive_around': target.isoformat(timespec='minutes'),
        'temperature_c': temp,
        'why': reasons,
        'access_notes': place.get('access_notes', ''),
        'all_options': options,
    }


# Approximate area centres so the prototype works without a Maps key.
AREAS = {
    'al nahda sharjah': (25.3000, 55.3720), 'al majaz': (25.3260, 55.3850),
    'al qasimia': (25.3440, 55.3950), 'muwaileh': (25.3000, 55.4500),
    'deira': (25.2700, 55.3100), 'bur dubai': (25.2550, 55.2950),
    'karama': (25.2450, 55.3030), 'al qusais': (25.2850, 55.3800),
    'mirdif': (25.2200, 55.4200), 'al mizhar': (25.2400, 55.5000),
    'al barsha': (25.1100, 55.2000), 'jumeirah': (25.2050, 55.2450),
}


def resolve_home(area):
    """Turns 'Al Nahda Sharjah' into coordinates. Uses Google if available."""
    key = (area or '').lower()
    for name, (lat, lng) in AREAS.items():
        if name in key or key in name:
            return {'label': area, 'lat': lat, 'lng': lng}
    place = find_place(area)
    if place:
        return {'label': area, 'lat': place['lat'], 'lng': place['lng']}
    if config.GOOGLE_MAPS_API_KEY:
        try:
            data = httpx.get('https://maps.googleapis.com/maps/api/geocode/json',
                             params={'address': f'{area}, UAE', 'key': config.GOOGLE_MAPS_API_KEY},
                             timeout=10).json()
            loc = data['results'][0]['geometry']['location']
            return {'label': area, 'lat': loc['lat'], 'lng': loc['lng']}
        except Exception:
            log.warning('Geocoding failed for %s', area)
    return None
