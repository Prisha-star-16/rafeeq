"""Emergency detection. Runs BEFORE the agent sees a message.

Stage 1: instant keyword check in several languages.
Stage 2: a quick AI check for paraphrases the keywords miss.
Have a doctor or nurse review these phrases and rules.
"""
import logging
import re

from app import config, db, messaging, scheduler
from app.texts import t

log = logging.getLogger('rafeeq.safety')

PHRASES = [
    # English
    'i fell', 'i have fallen', "i've fallen", 'fell down', 'cant get up', "can't get up",
    'cant breathe', "can't breathe", 'cannot breathe', 'chest pain', 'pain in my chest',
    'call ambulance', 'call an ambulance', 'heart attack', 'bleeding a lot',
    'i am dying', "i'm dying", 'help me please',
    # Arabic (MSA and Gulf)
    'طحت', 'سقطت', 'وقعت', 'ما اقدر اقوم', 'لا أستطيع النهوض', 'ما اقدر اتنفس', 'لا أستطيع التنفس',
    'ألم في صدري', 'الم في صدري', 'صدري يوجعني', 'اسعاف', 'إسعاف', 'ساعدوني',
    # Hindi / Urdu
    'गिर गया', 'गिर गई', 'सांस नहीं', 'सीने में दर्द', 'मदद करो', 'گر گیا', 'سانس نہیں',
    # Tagalog
    'nahulog ako', 'hindi makahinga', 'sakit ng dibdib', 'tulong',
]
SAFE_SHORT = {'yes', 'no', 'ok', 'okay', 'thanks', 'thank you', 'نعم', 'لا', 'ايه', 'اي', 'تمام',
              'شكرا', 'شكراً', 'haan', 'nahi', 'oo', 'hindi', 'took it', 'done'}


def _normalise(text):
    return re.sub(r'\s+', ' ', (text or '').lower().replace('’', "'")).strip()


def keyword_match(text):
    t_ = _normalise(text)
    return any(p in t_ for p in PHRASES)


def ai_check(text):
    import anthropic
    resp = anthropic.Anthropic().messages.create(
        model=config.SAFETY_MODEL, max_tokens=5,
        system='You screen messages from elderly people and people with disabilities. Reply with '
               'exactly one word: EMERGENCY if the message suggests a possible medical emergency '
               'or danger happening now (fall, cannot get up, chest pain, trouble breathing, stroke '
               'signs, heavy bleeding, fainting, threat to safety). Otherwise reply OK. Past events, '
               'questions about other people and general health questions are OK.',
        messages=[{'role': 'user', 'content': text}])
    return 'EMERGENCY' in resp.content[0].text.upper()


def is_emergency(text):
    if not text:
        return False
    if keyword_match(text):
        return True
    if not config.SAFETY_LLM or _normalise(text).strip('.!?') in SAFE_SHORT:
        return False
    try:
        return ai_check(text)
    except Exception:
        log.exception('AI safety check failed; relying on keywords only')
        return False


def handle_emergency(user, text):
    db.log_message(user.id, 'user', text)
    messaging.send(user, t('emergency', user.language), as_voice=True)
    db.create_alert(user.id, 'emergency', text)
    if user.caregiver_phone:
        where = ''
        home = user.home or {}
        if 'lat' in home:
            where = (f" Home: {home.get('label', '')} "
                     f"https://maps.google.com/?q={home['lat']},{home['lng']}")
        messaging.send_to_number(
            user.caregiver_phone,
            f'URGENT from Rafeeq: {user.name or "your family member"} may need help right now. '
            f'They said: "{text}". I told them to call 998. Please call them immediately.{where}')
    scheduler.schedule_emergency_followup(user.id)
