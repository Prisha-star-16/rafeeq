"""Rafeeq web server: WhatsApp webhook, local dev chat and demo controls.

Run:  uvicorn app.main:app --reload --port 8000
"""
import base64
import os
import logging
import threading
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.background import BackgroundTasks
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import agent, config, db, messaging, partners, safety, scheduler, voice
from app.texts import t

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(levelname)s %(message)s')
log = logging.getLogger('rafeeq')
_locks = defaultdict(threading.Lock)     # one conversation turn at a time per person


@asynccontextmanager
async def lifespan(_app):
    db.init()
    scheduler.start()
    log.info('Rafeeq started. WhatsApp: %s, voice: %s', config.TWILIO_ENABLED, config.VOICE_ENABLED)
    yield
    scheduler.scheduler.shutdown(wait=False)


app = FastAPI(title='Rafeeq', lifespan=lifespan)
os.makedirs(config.AUDIO_DIR, exist_ok=True)
app.mount('/static', StaticFiles(directory=os.path.dirname(config.AUDIO_DIR)), name='static')


def handle_inbound(phone, text='', image=None, image_type=None, audio=None):
    """One incoming message from a user, from WhatsApp or the dev chat."""
    with _locks[phone]:
        user = db.get_or_create_user(phone)
        db.answer_pending_checkins(user.id)
        was_voice = False
        if audio:
            try:
                text = voice.transcribe(audio)
            except Exception:
                log.exception('Transcription failed')
                text = ''
            if not text:
                messaging.send(user, t('voice_unavailable', user.language))
                return
            was_voice = True

        if safety.is_emergency(text):
            safety.handle_emergency(user, text)
            return

        reply = agent.run(user, text, image, image_type)
        messaging.send(user, reply, as_voice=was_voice or user.prefers_voice)


# ---------------------------------------------------------------- WhatsApp (Twilio)

@app.post('/whatsapp')
async def whatsapp_webhook(request: Request, background: BackgroundTasks):
    form = await request.form()
    params = {k: v for k, v in form.items()}
    if config.TWILIO_ENABLED and config.VALIDATE_TWILIO_SIGNATURE:
        from twilio.request_validator import RequestValidator
        valid = RequestValidator(config.TWILIO_AUTH_TOKEN).validate(
            f'{config.PUBLIC_BASE_URL}/whatsapp', params, request.headers.get('X-Twilio-Signature', ''))
        if not valid:
            raise HTTPException(403, 'Invalid Twilio signature')
    background.add_task(_process_whatsapp, params)
    return Response('<Response></Response>', media_type='application/xml')


def _process_whatsapp(params):
    phone, text = params.get('From', ''), params.get('Body', '')
    media_url, media_type = params.get('MediaUrl0'), params.get('MediaContentType0', '')
    image = audio = None
    try:
        if media_url and media_type.startswith('audio'):
            audio = messaging.download_media(media_url)
        elif media_url and media_type.startswith('image'):
            image = messaging.download_media(media_url)
    except Exception:
        log.exception('Media download failed')
    try:
        handle_inbound(phone, text, image, media_type or None, audio)
    except Exception:
        log.exception('Failed to handle message from %s', phone)


# ---------------------------------------------------------------- dev chat (no WhatsApp needed)

class DevMessage(BaseModel):
    phone: str = 'dev:umm-ahmed'
    text: str = ''
    image_base64: Optional[str] = None
    image_type: Optional[str] = 'image/jpeg'


@app.post('/dev/chat')
def dev_chat(msg: DevMessage):
    if not msg.phone.startswith('dev:'):
        raise HTTPException(400, 'Dev chat phones must start with dev:')
    start = len(messaging.OUTBOX)
    image = base64.b64decode(msg.image_base64) if msg.image_base64 else None
    handle_inbound(msg.phone, msg.text, image, msg.image_type if image else None)
    return {'replies': list(messaging.OUTBOX)[start:]}


@app.get('/dev/outbox')
def dev_outbox(since: int = 0):
    items = list(messaging.OUTBOX)
    return {'next': len(items), 'messages': items[since:]}


@app.get('/dev/users')
def dev_users():
    return [{'id': u.id, 'phone': u.phone, 'name': u.name} for u in db.all_users()]


# ---------------------------------------------------------------- demo controls
# Trigger proactive behaviour now instead of waiting for the clock.

@app.post('/dev/trigger/dose/{med_id}')
def trigger_dose(med_id: int):
    return {'dose_log_id': scheduler.dose_reminder(med_id)}


@app.post('/dev/trigger/dose-check/{dose_log_id}')
def trigger_dose_check(dose_log_id: int):
    return {'result': scheduler.check_dose(dose_log_id)}


@app.post('/dev/trigger/checkin/{user_id}')
def trigger_checkin(user_id: int):
    return {'checkin_id': scheduler.daily_checkin(user_id)}


@app.post('/dev/trigger/checkin-check/{checkin_id}')
def trigger_checkin_check(checkin_id: int):
    return {'result': scheduler.check_checkin(checkin_id)}


@app.post('/dev/trigger/delay/{trip_id}')
def trigger_delay(trip_id: int, minutes: int = 25):
    trip = db.get_trip(trip_id)
    if not trip:
        raise HTTPException(404, 'Trip not found')
    partners.delay_ride(trip.ride_ref, minutes)
    return scheduler.trip_status_check(trip_id)


@app.get('/health')
def health():
    return {'ok': True, 'whatsapp': config.TWILIO_ENABLED, 'voice': config.VOICE_ENABLED,
            'maps': bool(config.GOOGLE_MAPS_API_KEY), 'jobs': len(scheduler.scheduler.get_jobs())}


@app.get('/', response_class=HTMLResponse)
def home():
    return ('<h1>Rafeeq is running</h1><p>See <a href="/docs">/docs</a> for the API and demo controls.</p>')
