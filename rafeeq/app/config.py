"""Central settings, read from the .env file."""
import os
from dotenv import load_dotenv

load_dotenv()


def env(key, default=None):
    value = os.getenv(key)
    return value if value not in (None, '') else default


ANTHROPIC_MODEL = env('ANTHROPIC_MODEL', 'claude-sonnet-5-5')
SAFETY_MODEL = env('SAFETY_MODEL', 'claude-haiku-5-5')
SAFETY_LLM = env('SAFETY_LLM', '1') == '1'

OPENAI_API_KEY = env('OPENAI_API_KEY')
VOICE_ENABLED = bool(OPENAI_API_KEY)

TWILIO_ACCOUNT_SID = env('TWILIO_ACCOUNT_SID')
TWILIO_AUTH_TOKEN = env('TWILIO_AUTH_TOKEN')
TWILIO_WHATSAPP_FROM = env('TWILIO_WHATSAPP_FROM')
TWILIO_VOICE_FROM = env('TWILIO_VOICE_FROM')
TWILIO_ENABLED = bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_WHATSAPP_FROM)
VALIDATE_TWILIO_SIGNATURE = env('VALIDATE_TWILIO_SIGNATURE', 'true').lower() == 'true'

PUBLIC_BASE_URL = env('PUBLIC_BASE_URL', 'http://localhost:8000').rstrip('/')
GOOGLE_MAPS_API_KEY = env('GOOGLE_MAPS_API_KEY')
MOCK_SERVICES_URL = env('MOCK_SERVICES_URL', 'http://localhost:8001').rstrip('/')
DATABASE_URL = env('DATABASE_URL', 'sqlite:///rafeeq.db')
TIMEZONE = 'Asia/Dubai'
ESCALATION_MINUTES = float(env('ESCALATION_MINUTES', '15'))
DEMO_CAREGIVER_PHONE = env('DEMO_CAREGIVER_PHONE', 'dev:caregiver')

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUDIO_DIR = os.path.join(BASE_DIR, 'static', 'audio')
DATA_DIR = os.path.join(BASE_DIR, 'data')
