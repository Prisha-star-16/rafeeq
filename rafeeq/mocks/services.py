"""Fake partner services for the prototype: ride booking, clinic appointments, pharmacy.

Run with:  uvicorn mocks.services:app --port 8001
Everything is kept in memory and resets on restart. Replace these endpoints with
real partner integrations after the semi-finals.
"""
import itertools
from datetime import datetime, timedelta

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title='Rafeeq mock partner services')
_ids = itertools.count(1001)
RIDES, APPOINTMENTS, REFILLS = {}, {}, {}


class RideRequest(BaseModel):
    passenger_ref: str
    pickup: str
    destination: str
    pickup_at: datetime
    accessible: bool = False


class Delay(BaseModel):
    minutes: int = 20


class AppointmentRequest(BaseModel):
    patient_ref: str
    clinic: str
    at: datetime


class LateNotice(BaseModel):
    minutes: int
    reason: str = ''


class RefillRequest(BaseModel):
    patient_ref: str
    medication: str


@app.post('/rides')
def book_ride(req: RideRequest):
    ride_id = f'R{next(_ids)}'
    RIDES[ride_id] = {'ride_id': ride_id, **req.model_dump(mode='json'), 'status': 'confirmed',
                      'delay_minutes': 0,
                      'vehicle': 'Wheelchair-accessible van' if req.accessible else 'Sedan taxi',
                      'driver': 'Demo driver'}
    return RIDES[ride_id]


@app.get('/rides/{ride_id}')
def get_ride(ride_id: str):
    if ride_id not in RIDES:
        raise HTTPException(404, 'Ride not found')
    return RIDES[ride_id]


@app.post('/rides/{ride_id}/delay')
def delay_ride(ride_id: str, body: Delay):
    """Demo control: make a ride late."""
    ride = get_ride(ride_id)
    ride.update(status='delayed', delay_minutes=body.minutes)
    return ride


@app.post('/rides/{ride_id}/cancel')
def cancel_ride(ride_id: str):
    ride = get_ride(ride_id)
    ride['status'] = 'cancelled'
    return ride


@app.post('/appointments')
def book_appointment(req: AppointmentRequest):
    appt_id = f'A{next(_ids)}'
    APPOINTMENTS[appt_id] = {'appointment_id': appt_id, **req.model_dump(mode='json'),
                             'status': 'confirmed', 'notes': []}
    return APPOINTMENTS[appt_id]


@app.get('/appointments/{appt_id}')
def get_appointment(appt_id: str):
    if appt_id not in APPOINTMENTS:
        raise HTTPException(404, 'Appointment not found')
    return APPOINTMENTS[appt_id]


@app.post('/appointments/{appt_id}/late')
def notify_late(appt_id: str, body: LateNotice):
    appt = get_appointment(appt_id)
    appt['notes'].append(f'Patient running {body.minutes} min late. {body.reason}'.strip())
    appt['status'] = 'patient_late' if body.minutes <= 30 else 'needs_reschedule'
    return appt


@app.get('/clinics/{clinic}/slots')
def free_slots(clinic: str, date: str):
    day = datetime.fromisoformat(date).replace(hour=9, minute=0, second=0, microsecond=0)
    return {'clinic': clinic, 'slots': [(day + timedelta(minutes=30 * i)).isoformat() for i in range(0, 14, 3)]}


@app.post('/pharmacy/refills')
def request_refill(req: RefillRequest):
    ref = f'P{next(_ids)}'
    REFILLS[ref] = {'refill_id': ref, **req.model_dump(), 'status': 'received',
                    'message': 'Pharmacy will confirm availability and delivery time.'}
    return REFILLS[ref]
