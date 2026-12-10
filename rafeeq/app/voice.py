"""Speech-to-text for WhatsApp voice notes and text-to-speech for replies."""
import logging
import os
import tempfile
import uuid

from app import config

log = logging.getLogger('rafeeq.voice')
_client = None


def _oa():
    global _client
    if _client is None:
        from openai import OpenAI
        _client = OpenAI(api_key=config.OPENAI_API_KEY)
    return _client


def transcribe(audio_bytes, suffix='.ogg'):
    """WhatsApp voice notes arrive as OGG/Opus, which Whisper accepts."""
    if not config.VOICE_ENABLED:
        return ''
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(audio_bytes)
        path = f.name
    try:
        with open(path, 'rb') as f:
            return _oa().audio.transcriptions.create(model='whisper-1', file=f).text
    finally:
        os.remove(path)


def speak(text):
    """Creates an MP3 reply and returns a public URL that WhatsApp can fetch."""
    os.makedirs(config.AUDIO_DIR, exist_ok=True)
    name = f'{uuid.uuid4().hex}.mp3'
    audio = _oa().audio.speech.create(model='tts-1', voice='nova', input=text[:4000])
    with open(os.path.join(config.AUDIO_DIR, name), 'wb') as f:
        f.write(audio.content)
    return f'{config.PUBLIC_BASE_URL}/static/audio/{name}'


def cleanup_old_audio(max_age_hours=24):
    """Privacy: generated audio is deleted after a day."""
    import time
    if not os.path.isdir(config.AUDIO_DIR):
        return 0
    cutoff = time.time() - max_age_hours * 3600
    removed = 0
    for name in os.listdir(config.AUDIO_DIR):
        path = os.path.join(config.AUDIO_DIR, name)
        if name.endswith('.mp3') and os.path.getmtime(path) < cutoff:
            os.remove(path)
            removed += 1
    return removed
