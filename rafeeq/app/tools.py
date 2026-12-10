"""The agent's tools: what Claude can see (SCHEMAS) and what actually happens."""
import logging
import re
from datetime import datetime

from app import db, partners, scheduler, trips

log = logging.getLogger('rafeeq.tools')
TIME_RE = re.compile(r'^([01]?\d|2[0-3]):[0-5]\d$')


def _obj(properties, required=()):
    return {'type': 'object', 'properties': properties, 'required': list(required)}


S, I, B = {'type': 'string'}, {'type': 'integer'}, {'type': 'boolean'}

SCHEMAS = [
    {'name': 'update_profile',
     'description': 'Save details about the user after they tell you. Only pass fields that changed. '
                    'Use consent=true only after the user clearly agrees to use Rafeeq.',
     'input_schema': _obj({
         'name': S, 'language': {'type': 'string', 'enum': ['en', 'ar', 'hi', 'ur', 'ml', 'tl']},
         'prefers_voice': B, 'consent': B,
         'home_area': {'type': 'string', 'description': 'Area and emirate, e.g. "Al Nahda Sharjah"'},
         'wheelchair': B,
         'max_walk_m': {'type': 'integer', 'description': 'How far they can comfortably walk, in metres'},
         'other_needs': {'type': 'string', 'description': 'e.g. low vision, hard of hearing, needs companion'},
         'caregiver_name': S,
         'caregiver_phone': {'type': 'string', 'description': 'International format, e.g. +9715XXXXXXXX'},
         'caregiver_level': {'type': 'string', 'enum': ['alerts', 'adherence', 'full'],
                             'description': 'What the caregiver may see. The USER decides.'},
         'checkin_time': {'type': 'string', 'description': 'Daily check-in time, 24h HH:MM'}})},

    {'name': 'save_medication',
     'description': 'Save a medication ONLY after reading the details back to the user and getting a clear '
                    'yes. Creates the reminders. Copy the doctor\'s instructions exactly; never invent doses.',
     'input_schema': _obj({
         'name': S, 'dose': {'type': 'string', 'description': 'e.g. "1 tablet, 500 mg"'},
         'times': {'type': 'array', 'items': {'type': 'string'}, 'description': '24h times, e.g. ["08:00","20:00"]'},
         'instructions': {'type': 'string', 'description': 'Doctor instructions exactly as written'},
         'pills_left': I}, ['name', 'dose', 'times'])},

    {'name': 'stop_medication',
     'description': 'Stop reminders for a medication, only when the user says their doctor stopped it.',
     'input_schema': _obj({'medication_id': I}, ['medication_id'])},

    {'name': 'log_dose',
     'description': 'Record that the user took (or skipped) a dose that is waiting for confirmation.',
     'input_schema': _obj({'status': {'type': 'string', 'enum': ['taken', 'missed']},
                           'dose_log_id': I}, ['status'])},

    {'name': 'request_refill',
     'description': 'Ask the pharmacy for a refill of a saved medication, after the user agrees.',
     'input_schema': _obj({'medication_name': S}, ['medication_name'])},

    {'name': 'plan_trip',
     'description': 'Plan an accessible, heat-aware trip from the user\'s home. Returns the recommended '
                    'option, leave-by time and access notes. Does not book anything.',
     'input_schema': _obj({'destination': S,
                           'arrive_by': {'type': 'string', 'description': 'ISO date-time, e.g. 2026-12-17T10:00'}},
                          ['destination', 'arrive_by'])},

    {'name': 'book_ride',
     'description': 'Book a ride after the user confirms the plan. Rafeeq will remind them and watch for delays.',
     'input_schema': _obj({'destination': S,
                           'pickup_at': {'type': 'string', 'description': 'ISO date-time'},
                           'mode': {'type': 'string', 'enum': ['taxi', 'accessible_taxi']},
                           'arrive_by': {'type': 'string', 'description': 'ISO date-time of the appointment'},
                           'appointment_ref': {'type': 'string', 'description': 'Clinic appointment id, if any'}},
                          ['destination', 'pickup_at', 'mode'])},

    {'name': 'cancel_ride',
     'description': 'Cancel a booked trip after the user confirms.',
     'input_schema': _obj({'trip_id': I}, ['trip_id'])},

    {'name': 'find_appointment_slots',
     'description': 'Find free appointment times at a clinic on a date.',
     'input_schema': _obj({'clinic': S, 'date': {'type': 'string', 'description': 'YYYY-MM-DD'}},
                          ['clinic', 'date'])},

    {'name': 'book_appointment',
     'description': 'Book a clinic appointment after the user confirms the time.',
     'input_schema': _obj({'clinic': S, 'at': {'type': 'string', 'description': 'ISO date-time'}},
                          ['clinic', 'at'])},

    {'name': 'notify_caregiver',
     'description': 'Send a short message to the caregiver. category: alert (safety), adherence '
                    '(medication), general (anything else). The user\'s privacy setting decides what is allowed.',
     'input_schema': _obj({'message': S,
                           'category': {'type': 'string', 'enum': ['alert', 'adherence', 'general']}},
                          ['message', 'category'])},
]


# ---------------------------------------------------------------- implementations

def update_profile(user, home_area=None, wheelchair=None, max_walk_m=None, other_needs=None,
                   caregiver_phone=None, checkin_time=None, **simple):
    fields = {k: v for k, v in simple.items() if v is not None}
    needs = dict(user.needs or {})
    if wheelchair is not None:
        needs['wheelchair'] = wheelchair
    if max_walk_m is not None:
        needs['max_walk_m'] = max_walk_m
    if other_needs:
        needs['other'] = other_needs
    fields['needs'] = needs
    notes = []
    if home_area:
        home = trips.resolve_home(home_area)
        if home:
            fields['home'] = home
        else:
            notes.append(f'Could not find "{home_area}". Ask for a nearby landmark or a better-known area name.')
    if caregiver_phone:
        digits = re.sub(r'[^\d+]', '', caregiver_phone)
        if digits.startswith('00'):
            digits = '+' + digits[2:]
        if not digits.startswith('+'):
            notes.append('Caregiver phone needs the country code, e.g. +971.')
        else:
            fields['caregiver_phone'] = f'whatsapp:{digits}'
    if checkin_time:
        if TIME_RE.match(checkin_time):
            fields['checkin_time'] = checkin_time.zfill(5)
        else:
            notes.append('Check-in time must look like 09:00.')
    user = db.update_user(user.id, **fields)
    if user.checkin_time:
        scheduler.schedule_checkin(user)
    return {'saved': True, 'notes': notes, 'profile': db.profile_summary(user)}


def save_medication(user, name, dose, times, instructions='', pills_left=None):
    bad = [x for x in times if not TIME_RE.match(x.strip())]
    if bad or not times:
        return {'error': f'Times must be HH:MM in 24-hour format. Problem values: {bad or "none given"}'}
    med = db.add_medication(user.id, name, dose, [x.strip().zfill(5) for x in times],
                            instructions, pills_left)
    scheduler.schedule_medication(med)
    return {'saved': True, 'medication_id': med.id, 'reminders_at': med.times}


def stop_medication(user, medication_id):
    med = db.get_medication(medication_id)
    if not med or med.user_id != user.id:
        return {'error': 'Medication not found'}
    db.deactivate_medication(medication_id)
    scheduler.unschedule_medication(medication_id)
    return {'stopped': med.name}


def log_dose(user, status, dose_log_id=None):
    pending = db.pending_doses(user.id)
    if dose_log_id is None:
        if not pending:
            return {'error': 'No dose is waiting for confirmation right now.'}
        dose_log_id = pending[0][0].id
    log_row = db.get_dose_log(dose_log_id)
    if not log_row or log_row.user_id != user.id:
        return {'error': 'Dose not found'}
    _, med = db.set_dose_status(dose_log_id, status)
    result = {'recorded': status, 'medication': med.name}
    if status == 'missed':
        db.create_alert(user.id, 'missed_dose', f'User said they skipped {med.name}')
        result['caregiver_informed'] = scheduler.tell_caregiver(
            user, f'{user.name or "Your family member"} skipped their {med.name} dose.', 'adherence')
    if med.pills_left is not None and med.pills_left <= 5:
        result['refill_hint'] = f'Only {med.pills_left} left. Offer to request a refill.'
    return result


def request_refill(user, medication_name):
    ref = partners.request_refill(f'user-{user.id}', medication_name)
    db.create_alert(user.id, 'refill', f'Refill requested for {medication_name} ({ref["refill_id"]})')
    scheduler.tell_caregiver(user, f'I asked the pharmacy for a refill of {medication_name} '
                                   f'for {user.name or "your family member"}.', 'adherence')
    return ref


def plan_trip(user, destination, arrive_by):
    return trips.plan(user, destination, arrive_by)


def book_ride(user, destination, pickup_at, mode, arrive_by=None, appointment_ref=None):
    place = trips.find_place(destination)
    dest_name = place['name'] if place else destination
    pickup = datetime.fromisoformat(pickup_at)
    ride = partners.book_ride(f'user-{user.id}', (user.home or {}).get('label', 'home'),
                              dest_name, pickup, accessible=mode == 'accessible_taxi')
    trip = db.add_trip(user_id=user.id, origin=(user.home or {}).get('label'), destination=dest_name,
                       pickup_at=pickup, arrive_by=datetime.fromisoformat(arrive_by) if arrive_by else None,
                       mode=mode, ride_ref=ride['ride_id'], appointment_ref=appointment_ref)
    scheduler.schedule_trip_jobs(trip)
    scheduler.tell_caregiver(user, f'{user.name or "Your family member"} has a {mode.replace("_", " ")} '
                                   f'to {dest_name} at {pickup:%a %d %b %H:%M}.', 'general')
    return {'booked': True, 'trip_id': trip.id, 'ride_ref': ride['ride_id'], 'vehicle': ride['vehicle'],
            'pickup_at': pickup.isoformat(timespec='minutes'),
            'follow_up': 'Reminder 1 hour before pickup; delays are handled automatically.'}


def cancel_ride(user, trip_id):
    trip = db.get_trip(trip_id)
    if not trip or trip.user_id != user.id:
        return {'error': 'Trip not found'}
    if trip.ride_ref:
        partners.cancel_ride(trip.ride_ref)
    db.update_trip(trip_id, status='cancelled')
    for job_id in (f'trip-remind-{trip_id}', f'trip-check-{trip_id}'):
        if scheduler.scheduler.get_job(job_id):
            scheduler.scheduler.remove_job(job_id)
    return {'cancelled': True}


def find_appointment_slots(user, clinic, date):
    return partners.free_slots(clinic, date)


def book_appointment(user, clinic, at):
    appt = partners.book_appointment(f'user-{user.id}', clinic, datetime.fromisoformat(at))
    return {'booked': True, 'appointment_ref': appt['appointment_id'], 'clinic': clinic, 'at': at}


def notify_caregiver(user, message, category):
    if not user.caregiver_phone:
        return {'sent': False, 'reason': 'No caregiver saved.'}
    sent = scheduler.tell_caregiver(user, message, category)
    return {'sent': sent} if sent else {
        'sent': False, 'reason': f'The user\'s privacy setting ({user.caregiver_level}) does not allow '
                                 f'{category} messages. Ask the user if they want to share this.'}


REGISTRY = {s['name']: globals()[s['name']] for s in SCHEMAS}


def execute(name, args, user):
    fn = REGISTRY.get(name)
    if not fn:
        return {'error': f'Unknown tool {name}'}
    try:
        return fn(user, **args)
    except Exception as e:  # Claude sees the error and can recover or apologise
        log.exception('Tool %s failed', name)
        return {'error': f'{type(e).__name__}: {e}'}
