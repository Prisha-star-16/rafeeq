"""Chat with Rafeeq from your terminal, without WhatsApp.

    python -m scripts.chat                 # as Umm Ahmed
    python -m scripts.chat dev:rajesh      # as another persona
    python -m scripts.chat dev:new-user    # a brand-new user (tests onboarding)

Commands:  /photo path/to/image.jpg [message]   send a photo
           /inbox                               show proactive messages (reminders, caregiver alerts)
           /quit
"""
import base64
import mimetypes
import sys

import httpx

SERVER = 'http://localhost:8000'
phone = sys.argv[1] if len(sys.argv) > 1 else 'dev:umm-ahmed'
seen = httpx.get(f'{SERVER}/dev/outbox').json()['next']


def show(messages):
    for m in messages:
        who = 'You' if m['to'] == phone else m['to']
        print(f'  Rafeeq -> {who}: {m["text"]}')


print(f'Chatting as {phone}. Type /quit to exit.\n')
while True:
    try:
        line = input('> ').strip()
    except (EOFError, KeyboardInterrupt):
        break
    if line in ('/quit', '/exit'):
        break
    if line == '/inbox':
        data = httpx.get(f'{SERVER}/dev/outbox', params={'since': seen}).json()
        show(data['messages']) if data['messages'] else print('  (nothing new)')
        seen = data['next']
        continue
    payload = {'phone': phone, 'text': line}
    if line.startswith('/photo '):
        parts = line.split(' ', 2)
        path = parts[1]
        payload['text'] = parts[2] if len(parts) > 2 else ''
        payload['image_base64'] = base64.b64encode(open(path, 'rb').read()).decode()
        payload['image_type'] = mimetypes.guess_type(path)[0] or 'image/jpeg'
    if not payload['text'] and 'image_base64' not in payload:
        continue
    resp = httpx.post(f'{SERVER}/dev/chat', json=payload, timeout=120).json()
    show(resp['replies'])
    seen = httpx.get(f'{SERVER}/dev/outbox').json()['next']
