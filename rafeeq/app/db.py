"""Database models and helper functions."""
from contextlib import contextmanager
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import (JSON, Boolean, Column, DateTime, ForeignKey, Integer,
                        String, Text, create_engine)
from sqlalchemy.orm import declarative_base, sessionmaker

from app import config

_sqlite = config.DATABASE_URL.startswith('sqlite')
engine = create_engine(config.DATABASE_URL,
                       connect_args={'check_same_thread': False} if _sqlite else {})
Session = sessionmaker(bind=engine, expire_on_commit=False)
Base = declarative_base()
TZ = ZoneInfo(config.TIMEZONE)


def now():
    """Current Dubai time, stored without timezone info."""
    return datetime.now(TZ).replace(tzinfo=None)


@contextmanager
def session():
    s = Session()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


# ---------------------------------------------------------------- models

class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)
    phone = Column(String, unique=True, nullable=False)
    name = Column(String)
    language = Column(String, default='en')          # en | ar | hi | ur | ml | tl
    prefers_voice = Column(Boolean, default=False)
    needs = Column(JSON, default=dict)               # {'wheelchair': True, 'max_walk_m': 100, ...}
    home = Column(JSON)                              # {'label': ..., 'lat': ..., 'lng': ...}
    caregiver_name = Column(String)
    caregiver_phone = Column(String)
    caregiver_level = Column(String, default='alerts')  # alerts | adherence | full
    checkin_time = Column(String)                    # 'HH:MM' or None
    consent = Column(Boolean, default=False)
    created_at = Column(DateTime, default=now)


class Medication(Base):
    __tablename__ = 'medications'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    name = Column(String, nullable=False)
    dose = Column(String, nullable=False)
    times = Column(String, nullable=False)           # '08:00,20:00'
    instructions = Column(Text, default='')          # exactly as the doctor wrote it
    pills_left = Column(Integer)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=now)


class DoseLog(Base):
    __tablename__ = 'dose_logs'
    id = Column(Integer, primary_key=True)
    medication_id = Column(Integer, ForeignKey('medications.id'), nullable=False)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    scheduled_at = Column(DateTime, default=now)
    status = Column(String, default='pending')       # pending | taken | missed
    attempts = Column(Integer, default=0)
    responded_at = Column(DateTime)


class CheckIn(Base):
    __tablename__ = 'checkins'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    sent_at = Column(DateTime, default=now)
    status = Column(String, default='pending')       # pending | answered | missed
    attempts = Column(Integer, default=0)


class Trip(Base):
    __tablename__ = 'trips'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    origin = Column(String)
    destination = Column(String)
    pickup_at = Column(DateTime)
    arrive_by = Column(DateTime)
    mode = Column(String)                            # taxi | accessible_taxi | transit
    ride_ref = Column(String)
    appointment_ref = Column(String)
    status = Column(String, default='booked')        # booked | delayed | rebooked | cancelled | done
    notes = Column(Text, default='')
    created_at = Column(DateTime, default=now)


class Alert(Base):
    __tablename__ = 'alerts'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    kind = Column(String)                            # emergency | missed_dose | missed_checkin | trip | refill | info
    detail = Column(Text)
    created_at = Column(DateTime, default=now)


class Message(Base):
    __tablename__ = 'messages'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    role = Column(String)                            # user | assistant
    content = Column(Text)
    created_at = Column(DateTime, default=now)


class ToolCall(Base):
    __tablename__ = 'tool_calls'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    name = Column(String)
    input = Column(JSON)
    output = Column(JSON)
    created_at = Column(DateTime, default=now)


def init():
    Base.metadata.create_all(engine)


# ---------------------------------------------------------------- users

def get_user(user_id):
    with session() as s:
        return s.get(User, user_id)


def get_user_by_phone(phone):
    with session() as s:
        return s.query(User).filter_by(phone=phone).first()


def get_or_create_user(phone):
    user = get_user_by_phone(phone)
    if user:
        return user
    with session() as s:
        user = User(phone=phone, needs={})
        s.add(user)
    return user


def update_user(user_id, **fields):
    with session() as s:
        user = s.get(User, user_id)
        for key, value in fields.items():
            setattr(user, key, value)
    return get_user(user_id)


def all_users():
    with session() as s:
        return s.query(User).all()


# ---------------------------------------------------------------- messages

def log_message(user_id, role, content):
    with session() as s:
        s.add(Message(user_id=user_id, role=role, content=content or ''))


def recent_messages(user_id, limit=20):
    """History in the shape Claude expects: alternating roles, starting with the user."""
    with session() as s:
        rows = (s.query(Message).filter_by(user_id=user_id)
                .order_by(Message.id.desc()).limit(limit).all())
    merged = []
    for row in reversed(rows):
        if not row.content:
            continue
        if merged and merged[-1]['role'] == row.role:
            merged[-1]['content'] += '\n' + row.content
        else:
            merged.append({'role': row.role, 'content': row.content})
    while merged and merged[0]['role'] != 'user':
        merged.pop(0)
    return merged


def log_tool_call(user_id, name, tool_input, output):
    with session() as s:
        s.add(ToolCall(user_id=user_id, name=name, input=tool_input, output=output))


# ---------------------------------------------------------------- medications

def add_medication(user_id, name, dose, times, instructions='', pills_left=None):
    with session() as s:
        med = Medication(user_id=user_id, name=name, dose=dose, times=','.join(times),
                         instructions=instructions or '', pills_left=pills_left)
        s.add(med)
    return med


def get_medication(med_id):
    with session() as s:
        return s.get(Medication, med_id)


def active_medications(user_id=None):
    with session() as s:
        q = s.query(Medication).filter_by(active=True)
        if user_id:
            q = q.filter_by(user_id=user_id)
        return q.all()


def deactivate_medication(med_id):
    with session() as s:
        s.get(Medication, med_id).active = False


def create_dose_log(med):
    with session() as s:
        log = DoseLog(medication_id=med.id, user_id=med.user_id)
        s.add(log)
    return log


def get_dose_log(log_id):
    with session() as s:
        return s.get(DoseLog, log_id)


def pending_doses(user_id, hours=6):
    since = now() - timedelta(hours=hours)
    with session() as s:
        rows = (s.query(DoseLog, Medication)
                .join(Medication, Medication.id == DoseLog.medication_id)
                .filter(DoseLog.user_id == user_id, DoseLog.status == 'pending',
                        DoseLog.scheduled_at >= since)
                .order_by(DoseLog.scheduled_at.desc()).all())
    return rows


def set_dose_status(log_id, status):
    with session() as s:
        log = s.get(DoseLog, log_id)
        log.status = status
        log.responded_at = now()
        med = s.get(Medication, log.medication_id)
        if status == 'taken' and med.pills_left is not None:
            med.pills_left = max(0, med.pills_left - 1)
        return log, med


def bump_dose_attempt(log_id):
    with session() as s:
        log = s.get(DoseLog, log_id)
        log.attempts += 1
        return log


# ---------------------------------------------------------------- check-ins

def create_checkin(user_id):
    with session() as s:
        c = CheckIn(user_id=user_id)
        s.add(c)
    return c


def get_checkin(checkin_id):
    with session() as s:
        return s.get(CheckIn, checkin_id)


def bump_checkin(checkin_id, status=None):
    with session() as s:
        c = s.get(CheckIn, checkin_id)
        c.attempts += 1
        if status:
            c.status = status
        return c


def answer_pending_checkins(user_id):
    with session() as s:
        for c in s.query(CheckIn).filter_by(user_id=user_id, status='pending'):
            c.status = 'answered'


# ---------------------------------------------------------------- trips

def add_trip(**fields):
    with session() as s:
        trip = Trip(**fields)
        s.add(trip)
    return trip


def get_trip(trip_id):
    with session() as s:
        return s.get(Trip, trip_id)


def update_trip(trip_id, **fields):
    with session() as s:
        trip = s.get(Trip, trip_id)
        for key, value in fields.items():
            setattr(trip, key, value)
        return trip


def upcoming_trips(user_id=None):
    with session() as s:
        q = s.query(Trip).filter(Trip.pickup_at >= now() - timedelta(hours=1),
                                 Trip.status.in_(['booked', 'delayed', 'rebooked']))
        if user_id:
            q = q.filter_by(user_id=user_id)
        return q.order_by(Trip.pickup_at).all()


# ---------------------------------------------------------------- alerts

def create_alert(user_id, kind, detail):
    with session() as s:
        s.add(Alert(user_id=user_id, kind=kind, detail=detail))


# ---------------------------------------------------------------- profile for the agent

def profile_summary(user):
    needs = user.needs or {}
    lines = [
        f'Name: {user.name or "unknown (ask politely)"}',
        f'Preferred language: {user.language}',
        f'Voice replies: {"yes" if user.prefers_voice else "no"}',
        f'Consent to use Rafeeq given: {"yes" if user.consent else "NO"}',
        f'Needs: {needs if needs else "not recorded yet"}',
        f'Home: {(user.home or {}).get("label", "not recorded yet")}',
        f'Caregiver: {user.caregiver_name or "none"} '
        f'(access level: {user.caregiver_level})' if user.caregiver_phone else 'Caregiver: none',
        f'Daily check-in time: {user.checkin_time or "not set"}',
    ]
    meds = active_medications(user.id)
    if meds:
        lines.append('Medications (from the doctor, confirmed by the user):')
        for m in meds:
            left = f', {m.pills_left} left' if m.pills_left is not None else ''
            lines.append(f'  - [id {m.id}] {m.name} {m.dose} at {m.times}{left}. '
                         f'Doctor instructions: {m.instructions or "none recorded"}')
    else:
        lines.append('Medications: none saved yet')
    pending = pending_doses(user.id)
    if pending:
        lines.append('Doses WAITING for the user to confirm (a "yes" likely refers to these):')
        for log, med in pending:
            lines.append(f'  - dose_log_id {log.id}: {med.name} {med.dose}, '
                         f'reminded at {log.scheduled_at:%H:%M}')
    trips = upcoming_trips(user.id)
    if trips:
        lines.append('Upcoming trips:')
        for t in trips:
            lines.append(f'  - [trip {t.id}] to {t.destination}, pickup {t.pickup_at:%a %d %b %H:%M}, '
                         f'{t.mode}, status {t.status}')
    return '\n'.join(lines)
