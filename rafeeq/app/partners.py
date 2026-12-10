"""Calls to partner services (rides, clinics, pharmacy).

In the prototype these point at mocks/services.py. Swap the base URL and
request shapes for real partners later without touching the agent.
"""
import httpx

from app import config


def _post(path, payload=None):
    r = httpx.post(f'{config.MOCK_SERVICES_URL}{path}', json=payload or {}, timeout=10)
    r.raise_for_status()
    return r.json()


def _get(path, params=None):
    r = httpx.get(f'{config.MOCK_SERVICES_URL}{path}', params=params, timeout=10)
    r.raise_for_status()
    return r.json()


def book_ride(passenger_ref, pickup, destination, pickup_at, accessible):
    return _post('/rides', {'passenger_ref': passenger_ref, 'pickup': pickup,
                            'destination': destination, 'pickup_at': pickup_at.isoformat(),
                            'accessible': accessible})


def ride_status(ride_id):
    return _get(f'/rides/{ride_id}')


def delay_ride(ride_id, minutes):
    return _post(f'/rides/{ride_id}/delay', {'minutes': minutes})


def cancel_ride(ride_id):
    return _post(f'/rides/{ride_id}/cancel')


def book_appointment(patient_ref, clinic, at):
    return _post('/appointments', {'patient_ref': patient_ref, 'clinic': clinic, 'at': at.isoformat()})


def free_slots(clinic, date):
    return _get(f'/clinics/{clinic}/slots', {'date': date})


def notify_late(appointment_id, minutes, reason=''):
    return _post(f'/appointments/{appointment_id}/late', {'minutes': minutes, 'reason': reason})


def request_refill(patient_ref, medication):
    return _post('/pharmacy/refills', {'patient_ref': patient_ref, 'medication': medication})
