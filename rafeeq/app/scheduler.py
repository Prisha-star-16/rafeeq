"""Proactive behaviour: reminders, check-ins, trip monitoring and escalation.

This is what makes Rafeeq an agent rather than a chatbot: it acts on time,
without being asked, and escalates when nobody answers.
"""
import logging
from datetime import timedelta

from apscheduler.schedulers.background import BackgroundScheduler

from app import config, db, messaging, partners, voice
from app.texts import first_name, t

log = logging.getLogger('rafeeq.scheduler')
scheduler = BackgroundScheduler(timezone=config.TIMEZONE)
STEP = config.ESCALATION_MINUTES


def later(minutes):
    return db.now() + timedelta(minutes=minutes)


def _person(user):
    return user.name or 'Your family member'


def caregiver_allowed(user, category):
    allowed = {'alerts': {'alert'}, 'adherence': {'alert', 'adherence'},
               'full': {'alert', 'adherence', 'general'}}
    return bool(user.caregiver_phone) and category in allowed.get(user.caregiver_level, {'alert'})


def tell_caregiver(user, text, category):
    if caregiver_allowed(user, category):
        messaging.send_to_number(user.caregiver_phone, f'Rafeeq: {text}')
        return True
    return False


# ---------------------------------------------------------------- start-up

def start():
    if not scheduler.running:
        scheduler.start()
    rebuild()
    scheduler.add_job(voice.cleanup_old_audio, 'cron', hour=3, id='cleanup-audio',
                      replace_existing=True)


def rebuild():
    """Recreate recurring jobs from the database (jobs live in memory)."""
    for med in db.active_medications():
        schedule_medication(med)
    for user in db.all_users():
        if user.checkin_time:
            schedule_checkin(user)
    for trip in db.upcoming_trips():
        schedule_trip_jobs(trip)


# ---------------------------------------------------------------- medication

def schedule_medication(med):
    for time_str in med.times.split(','):
        h, m = map(int, time_str.strip().split(':'))
        scheduler.add_job(dose_reminder, 'cron', hour=h, minute=m, args=[med.id],
                          id=f'med-{med.id}-{h:02d}{m:02d}', replace_existing=True)


def unschedule_medication(med_id):
    for job in scheduler.get_jobs():
        if job.id.startswith(f'med-{med_id}-'):
            job.remove()


def dose_reminder(med_id):
    med = db.get_medication(med_id)
    if not med or not med.active:
        return None
    user = db.get_user(med.user_id)
    dose_log = db.create_dose_log(med)
    messaging.send(user, t('dose_reminder', user.language, name=med.name, dose=med.dose),
                   as_voice=user.prefers_voice)
    scheduler.add_job(check_dose, 'date', run_date=later(STEP), args=[dose_log.id],
                      id=f'dose-check-{dose_log.id}', replace_existing=True)
    return dose_log.id


def check_dose(log_id):
    dose_log = db.bump_dose_attempt(log_id)
    if dose_log.status != 'pending':
        return 'resolved'
    med = db.get_medication(dose_log.medication_id)
    user = db.get_user(dose_log.user_id)
    if dose_log.attempts == 1:
        messaging.send(user, t('dose_nudge', user.language, name=med.name), as_voice=True)
    elif dose_log.attempts == 2:
        messaging.place_call(user.phone, t('dose_call', 'en', name=med.name))
    else:
        db.set_dose_status(log_id, 'missed')
        detail = f'{med.name} dose from {dose_log.scheduled_at:%H:%M} not confirmed'
        db.create_alert(user.id, 'missed_dose', detail)
        tell_caregiver(user, f'{_person(user)} has not confirmed their {med.name} dose from '
                             f'{dose_log.scheduled_at:%H:%M}. You may want to check in.', 'adherence')
        return 'missed'
    scheduler.add_job(check_dose, 'date', run_date=later(STEP), args=[log_id],
                      id=f'dose-check-{log_id}', replace_existing=True)
    return f'attempt {dose_log.attempts}'


# ---------------------------------------------------------------- daily check-in

def schedule_checkin(user):
    h, m = map(int, user.checkin_time.split(':'))
    scheduler.add_job(daily_checkin, 'cron', hour=h, minute=m, args=[user.id],
                      id=f'checkin-{user.id}', replace_existing=True)


def daily_checkin(user_id):
    user = db.get_user(user_id)
    checkin = db.create_checkin(user_id)
    messaging.send(user, t('checkin', user.language, first=first_name(user)),
                   as_voice=user.prefers_voice)
    scheduler.add_job(check_checkin, 'date', run_date=later(STEP * 2), args=[checkin.id],
                      id=f'checkin-check-{checkin.id}', replace_existing=True)
    return checkin.id


def check_checkin(checkin_id):
    if db.get_checkin(checkin_id).status != 'pending':
        return 'answered'
    checkin = db.bump_checkin(checkin_id)
    user = db.get_user(checkin.user_id)
    if checkin.attempts == 1:
        messaging.send(user, t('checkin_nudge', user.language, first=first_name(user)), as_voice=True)
    elif checkin.attempts == 2:
        messaging.place_call(user.phone, t('checkin_call', 'en'))
    else:
        db.bump_checkin(checkin_id, status='missed')
        db.create_alert(user.id, 'missed_checkin', "No reply to today's check-in after 3 attempts")
        tell_caregiver(user, f"{_person(user)} hasn't answered today's check-in after several "
                             'tries. Please call them to make sure they are okay.', 'alert')
        return 'missed'
    scheduler.add_job(check_checkin, 'date', run_date=later(STEP), args=[checkin_id],
                      id=f'checkin-check-{checkin_id}', replace_existing=True)
    return f'attempt {checkin.attempts}'


# ---------------------------------------------------------------- trips

def schedule_trip_jobs(trip):
    remind_at = trip.pickup_at - timedelta(minutes=60)
    check_at = trip.pickup_at - timedelta(minutes=10)
    if remind_at > db.now():
        scheduler.add_job(trip_reminder, 'date', run_date=remind_at, args=[trip.id],
                          id=f'trip-remind-{trip.id}', replace_existing=True)
    scheduler.add_job(trip_status_check, 'date', run_date=max(check_at, later(1)),
                      args=[trip.id], id=f'trip-check-{trip.id}', replace_existing=True)


def trip_reminder(trip_id):
    trip = db.get_trip(trip_id)
    if trip.status == 'cancelled':
        return
    user = db.get_user(trip.user_id)
    messaging.send(user, t('trip_reminder', user.language, dest=trip.destination,
                           time=f'{trip.pickup_at:%H:%M}'), as_voice=user.prefers_voice)


def _tell_clinic(trip, minutes, reason):
    if not trip.appointment_ref:
        return False
    try:
        partners.notify_late(trip.appointment_ref, minutes, reason)
        return True
    except Exception:
        log.exception('Could not notify clinic about appointment %s', trip.appointment_ref)
        return False


def trip_status_check(trip_id):
    """Checks the ride with the provider. Reacts to delays on its own."""
    trip = db.get_trip(trip_id)
    if not trip or not trip.ride_ref or trip.status == 'cancelled':
        return {'result': 'nothing to check'}
    user = db.get_user(trip.user_id)
    ride = partners.ride_status(trip.ride_ref)
    if ride['status'] != 'delayed':
        return {'result': 'on time'}

    delay = int(ride.get('delay_minutes', 0))
    clinic_note = ''
    if delay >= 15:
        partners.cancel_ride(trip.ride_ref)
        new_pickup = max(later(10), trip.pickup_at)
        new_ride = partners.book_ride(f'user-{user.id}', (user.home or {}).get('label', 'home'),
                                      trip.destination, new_pickup,
                                      accessible=trip.mode == 'accessible_taxi')
        late_by = max(0, round((new_pickup - trip.pickup_at).total_seconds() / 60))
        if late_by > 0 and _tell_clinic(trip, late_by, 'Taxi delay, new ride booked'):
            clinic_note = t('clinic_told', user.language)
        db.update_trip(trip.id, ride_ref=new_ride['ride_id'], status='rebooked',
                       pickup_at=new_pickup,
                       notes=(trip.notes or '') + f' Rebooked after {delay} min delay.')
        messaging.send(user, t('trip_rebooked', user.language, time=f'{new_pickup:%H:%M}',
                               clinic=clinic_note), as_voice=user.prefers_voice)
        db.create_alert(user.id, 'trip', f'Ride {trip.ride_ref} delayed {delay} min; rebooked as '
                                         f'{new_ride["ride_id"]}')
        tell_caregiver(user, f'{_person(user)}\'s taxi to {trip.destination} was delayed, so I booked '
                             f'a new one arriving at {new_pickup:%H:%M}.', 'general')
        return {'result': 'rebooked', 'new_ride': new_ride['ride_id'], 'clinic_notified': bool(clinic_note)}

    if _tell_clinic(trip, delay, 'Taxi running late'):
        clinic_note = t('clinic_told', user.language)
    db.update_trip(trip.id, status='delayed')
    messaging.send(user, t('trip_delay_small', user.language, minutes=delay, clinic=clinic_note),
                   as_voice=user.prefers_voice)
    scheduler.add_job(trip_status_check, 'date', run_date=later(5), args=[trip.id],
                      id=f'trip-check-{trip.id}', replace_existing=True)
    return {'result': 'delayed', 'minutes': delay}


# ---------------------------------------------------------------- emergencies

def schedule_emergency_followup(user_id):
    scheduler.add_job(emergency_followup, 'date', run_date=later(2), args=[user_id],
                      id=f'emergency-followup-{user_id}', replace_existing=True)


def emergency_followup(user_id):
    user = db.get_user(user_id)
    messaging.send(user, t('emergency_followup', user.language), as_voice=True)
