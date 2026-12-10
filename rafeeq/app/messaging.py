"""Sending messages to users and caregivers.

Phones that start with 'dev:' are local test users: their messages are kept in
the OUTBOX (visible through /dev/outbox and the chat tool) instead of WhatsApp.
"""
import logging
from collections import deque

import httpx

from app import config, db, voice

log = logging.getLogger('rafeeq.messaging')
OUTBOX = deque(maxlen=500)
_client = None


def _twilio():
    global _client
    if _client is None:
        from twilio.rest import Client
        _client = Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)
    return _client


def _is_dev(phone):
    return not phone or phone.startswith('dev:')


def _wa(phone):
    return phone if phone.startswith('whatsapp:') else f'whatsapp:{phone}'


def download_media(url):
    auth = (config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN) if config.TWILIO_ENABLED else None
    return httpx.get(url, auth=auth, follow_redirects=True, timeout=30).content


def _deliver(phone, text, media_url=None):
    OUTBOX.append({'to': phone, 'text': text, 'media_url': media_url,
                   'at': db.now().isoformat(timespec='seconds')})
    if _is_dev(phone) or not config.TWILIO_ENABLED:
        print(f'\n[Rafeeq -> {phone}] {text}' + (f' (audio: {media_url})' if media_url else ''))
        return
    try:
        kwargs = {'from_': config.TWILIO_WHATSAPP_FROM, 'to': _wa(phone)}
        if media_url:
            kwargs['media_url'] = [media_url]
        else:
            kwargs['body'] = text
        _twilio().messages.create(**kwargs)
    except Exception:
        log.exception('WhatsApp send failed to %s', phone)


def send(user, text, as_voice=False):
    """Send to a Rafeeq user and record it in their conversation history."""
    if not text:
        return
    db.log_message(user.id, 'assistant', text)
    _deliver(user.phone, text)
    if as_voice and config.VOICE_ENABLED and not _is_dev(user.phone):
        try:
            _deliver(user.phone, '(voice reply)', media_url=voice.speak(text))
        except Exception:
            log.exception('Voice reply failed')


def send_to_number(phone, text):
    """Send to someone who is not the user (a caregiver). Not added to user history."""
    if phone:
        _deliver(phone, text)


def place_call(phone, spoken_text):
    """Escalation step: a short phone call. Needs TWILIO_VOICE_FROM."""
    clean = phone.replace('whatsapp:', '') if phone else ''
    if _is_dev(phone) or not (config.TWILIO_ENABLED and config.TWILIO_VOICE_FROM):
        _deliver(phone, f'(phone call) {spoken_text}')
        return
    safe = spoken_text.replace('&', 'and').replace('<', '').replace('>', '')
    try:
        _twilio().calls.create(to=clean, from_=config.TWILIO_VOICE_FROM,
                               twiml=f'<Response><Say>{safe}</Say></Response>')
    except Exception:
        log.exception('Phone call failed')
