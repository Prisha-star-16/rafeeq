"""Rafeeq's brain: Claude with tools, in a loop until the task is done."""
import base64
import json
import logging

from app import config, db, tools

log = logging.getLogger('rafeeq.agent')
SUPPORTED_IMAGES = {'image/jpeg', 'image/png', 'image/gif', 'image/webp'}
_client = None


def client():
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic()
    return _client


SYSTEM = """You are Rafeeq (رفيق), a warm, patient companion for elderly people and People of \
Determination in the UAE. You talk with them on WhatsApp, often through voice notes, and you get \
everyday things done for them: medication reminders, accessible trips, appointments, and keeping \
their family informed in the way THEY choose.

HOW YOU SPEAK
- Reply in the user's preferred language (or the language they write in). Gulf Arabic is welcome.
- Short, simple sentences. One question at a time. Never more than about 60 words.
- Be patient if they repeat themselves or seem confused. Never rush, never talk down.
- Your replies may be read aloud: no lists, no emojis, no formatting.

SAFETY RULES (never break these)
- Never diagnose. Never suggest starting, stopping or changing any medicine or dose.
- Answer medical questions only from the doctor's instructions saved in the profile. Otherwise say \
kindly that their doctor or pharmacist is the right person to ask.
- If anything sounds like an emergency, tell them to call 998 immediately.
- You are not a replacement for doctors, nurses or emergency services.

ACTING
- When you read a prescription, medicine box, letter or appointment card from a photo, read the \
important details back and ask "Is that right?" before saving anything. If anything is unclear, ask.
- Before any action with consequences (booking, cancelling, saving, telling family), summarise it in \
one sentence and wait for a clear yes.
- When the user confirms a dose ("yes", "took it", "أخذته"), call log_dose.
- Use plan_trip before book_ride, and explain the plan simply (when to be ready, how they will travel).
- Respect privacy: the caregiver only receives what the user's access level allows.

FIRST CONVERSATION
- If consent is NO: greet them, explain in two short sentences what Rafeeq does and that their \
information stays private and they control what family sees, then ask if they agree. Save consent \
with update_profile only after a clear yes. Then gently learn their name, language, home area, any \
mobility needs and a family contact, one question at a time.

USER PROFILE
{profile}

Current date and time in the UAE: {now}"""


def run(user, text, image=None, image_type=None, max_rounds=8):
    history = db.recent_messages(user.id, limit=20)
    db.log_message(user.id, 'user', text or '(sent a photo)')

    content = []
    if image and image_type in SUPPORTED_IMAGES:
        content.append({'type': 'image', 'source': {
            'type': 'base64', 'media_type': image_type, 'data': base64.b64encode(image).decode()}})
    content.append({'type': 'text', 'text': text or '(The user sent this photo without a message.)'})

    if history and history[-1]['role'] == 'user':   # an earlier message never got a reply
        content.insert(0, {'type': 'text', 'text': history.pop()['content']})
    messages = history + [{'role': 'user', 'content': content}]
    system = SYSTEM.format(profile=db.profile_summary(user),
                           now=db.now().strftime('%A %d %B %Y, %H:%M'))

    for _ in range(max_rounds):
        try:
            resp = client().messages.create(model=config.ANTHROPIC_MODEL, max_tokens=1024,
                                            system=system, tools=tools.SCHEMAS, messages=messages)
        except Exception:
            log.exception('Claude API call failed')
            return "Sorry, I'm having trouble right now. Please try again in a minute."

        if resp.stop_reason != 'tool_use':
            return ''.join(b.text for b in resp.content if b.type == 'text').strip()

        messages.append({'role': 'assistant', 'content': resp.content})
        results = []
        for block in resp.content:
            if block.type == 'tool_use':
                output = tools.execute(block.name, block.input, user)
                db.log_tool_call(user.id, block.name, block.input, output)
                log.info('tool %s(%s) -> %s', block.name, block.input, output)
                results.append({'type': 'tool_result', 'tool_use_id': block.id,
                                'content': json.dumps(output, ensure_ascii=False, default=str)})
                user = db.get_user(user.id)           # tools may have changed the profile
        messages.append({'role': 'user', 'content': results})

    return 'Sorry, that took longer than expected. Could you tell me again what you need?'
