# Rafeeq (رفيق)

An AI companion agent for elderly residents and People of Determination in the UAE.
It works through WhatsApp (text, voice notes and photos) and gets everyday things done:
medication reminders with escalation, accessible heat-aware trips, clinic appointments,
daily check-ins, emergency alerts, and a family view that respects the user's privacy choices.

Built for the Create AI Agents Championship, Best Societal AI Agent category.

---

## 1. What's in the project

```
app/
  main.py        Web server: WhatsApp webhook, local dev chat, demo controls
  agent.py       Claude + tools in a loop (the agent's brain)
  tools.py       Everything the agent can do (save medication, plan/book trips, notify family...)
  safety.py      Emergency detection, runs BEFORE the agent sees a message
  scheduler.py   Proactive behaviour: reminders, check-ins, trip monitoring, escalation
  trips.py       Accessible, heat-aware trip planning
  partners.py    Calls to ride, clinic and pharmacy services
  messaging.py   Sending to WhatsApp (or the local outbox for dev users)
  voice.py       Voice notes to text, text to voice replies
  texts.py       Fixed messages in English and Arabic
  db.py          Database models and helpers
  config.py      Settings from .env
mocks/services.py   Fake ride, clinic and pharmacy partners (port 8001)
dashboard/app.py    Family view (Streamlit)
scripts/seed_demo.py  Creates 3 demo personas with medications
scripts/chat.py       Chat with Rafeeq from your terminal, no WhatsApp needed
data/accessible_places.json   Demo places with access notes (verify before real use)
tests/              Safety, trip and agent-flow tests
```

## 2. Setup (about 10 minutes)

You need Python 3.11 or newer and an Anthropic API key. Everything else is optional.

```bash
cd rafeeq
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # then open .env and add ANTHROPIC_API_KEY
python -m scripts.seed_demo       # creates Umm Ahmed, Rajesh and Maria
python -m pytest -q tests         # should say 7 passed
```

## 3. Run it (three terminals)

```bash
# Terminal 1: fake partner services (rides, clinic, pharmacy)
uvicorn mocks.services:app --port 8001

# Terminal 2: Rafeeq
uvicorn app.main:app --reload --port 8000

# Terminal 3: talk to Rafeeq
python -m scripts.chat                  # as Umm Ahmed (Arabic, voice preference)
python -m scripts.chat dev:rajesh       # wheelchair user
python -m scripts.chat dev:new-person   # brand-new user, tests onboarding and consent
```

Family dashboard (a fourth terminal): `streamlit run dashboard/app.py`

All demo controls are listed at http://localhost:8000/docs

## 4. Connect real WhatsApp (Twilio sandbox)

1. Create a Twilio account and open **Messaging > Try it out > Send a WhatsApp message**.
   Send the join code from your phone (and from each tester's phone).
2. Install ngrok and run `ngrok http 8000`. Copy the https address.
3. In `.env` set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM`
   (the sandbox number, e.g. `whatsapp:+14155238886`) and `PUBLIC_BASE_URL` (your ngrok address).
4. In the sandbox settings, set "When a message comes in" to `https://YOUR-NGROK/whatsapp` (POST).
5. Restart Rafeeq and send a WhatsApp message. A new user goes through consent and onboarding.

To make a demo persona receive real WhatsApp messages, put your number in the database
instead of `dev:...`, and set `DEMO_CAREGIVER_PHONE=whatsapp:+9715XXXXXXXX` so caregiver
alerts arrive on a real phone.

**WhatsApp's 24-hour rule:** businesses can only send free-form messages within 24 hours
of the user's last message. In the sandbox, keep test chats active. For production, register
reminder and check-in message templates with the WhatsApp Business Platform.

Add `OPENAI_API_KEY` to enable voice notes (Whisper) and spoken replies. Voice replies need
`PUBLIC_BASE_URL` to be reachable from the internet. Test Gulf Arabic accuracy early; if it is
weak, swap `voice.py` to Azure Speech (Arabic UAE locale).

Add `GOOGLE_MAPS_API_KEY` (Directions + Geocoding APIs enabled) for real travel times.
Without it, Rafeeq estimates times from distance.

## 5. Demo script (for the video and the stage)

Set `ESCALATION_MINUTES=1` in `.env` so escalation happens quickly, and restart.
Open the dashboard with "Show what Rafeeq did" switched on, so judges see the agent's tool calls.

1. **New prescription.** As Umm Ahmed: `/photo sample_prescription.jpg هذه وصفتي الجديدة`
   (use a made-up prescription). Rafeeq reads it back and asks for confirmation. Reply "نعم".
   It saves the medication and schedules reminders.
2. **Proactive reminder and escalation.** `POST /dev/trigger/dose/{med_id}` sends the reminder.
   Don't answer. Call `POST /dev/trigger/dose-check/{dose_log_id}` three times (or wait):
   nudge, then a phone call, then the son is alerted. Type `/inbox` in the chat to see it all.
3. **Trip with a problem.** As Rajesh: "I have an orthopaedics appointment at University Hospital
   Sharjah tomorrow at 10. Can you book it and get me there?" Rafeeq books the appointment, plans an
   accessible taxi and books it after he agrees. Then `POST /dev/trigger/delay/{trip_id}?minutes=25`:
   Rafeeq cancels the late ride, books a new one, and tells the clinic.
4. **Emergency.** As Umm Ahmed: "طحت في المطبخ". Instant instruction to call 998, urgent alert
   to her son with her home location, and a follow-up check two minutes later.
5. **Family view.** Show the dashboard: adherence, alerts and trips, limited by her privacy choice.

## 6. How it works

```
WhatsApp / dev chat
      |
  main.py ── voice.py (voice note -> text)
      |
  safety.py ── emergency? -> 998 instruction + family alert + follow-up
      |
  agent.py  <-->  Claude (reasoning)  <-->  tools.py  ->  db.py, scheduler.py, trips.py, partners.py
      |
  messaging.py -> WhatsApp (text + optional voice reply)

scheduler.py runs on its own: dose reminders -> nudge -> call -> caregiver,
daily check-ins -> nudge -> call -> caregiver, trip reminders and delay handling.
```

**Safety rules** live in two places: `safety.py` (emergencies, checked before the agent) and the
system prompt in `agent.py` (no diagnosis, no dose changes, confirm before acting). Ask a doctor,
nurse or pharmacist to review both. Run `tests/test_safety.py` after every change.

**Privacy:** caregivers only receive what the user's level allows (`alerts`, `adherence`, `full`).
Generated audio is deleted after 24 hours. Use only made-up personas and sample prescriptions:
never put real patient data in this prototype.

## 7. Known limits of the prototype (say this openly to judges)

- Ride booking, clinic appointments and pharmacy refills are **mocks** (`mocks/services.py`).
  Real partner integrations are the accelerator-stage plan; only `partners.py` needs to change.
- Places and access notes in `data/accessible_places.json` are approximate demo data.
- Scheduled jobs live in memory and are rebuilt from the database on restart; short escalation
  timers in progress are lost on restart. Use Celery or Temporal in production.
- SQLite is for development. Use Postgres with field encryption, hosted in the UAE, for real users.
- Escalation phone calls speak English only (Twilio `<Say>`); add Arabic voices for production.
- The dashboard has no login yet. Add authentication before any real caregiver uses it.

## 8. Next steps toward the Grand Final

Verified WhatsApp Business number with approved templates; Postgres + encryption in a UAE region;
production job queue; better Gulf Arabic speech and more languages (Hindi, Urdu, Malayalam, Tagalog);
real integrations with an accessible taxi provider, one clinic and one pharmacy; caregiver login;
a supervised pilot with proper ethics approval; and a clinical safety review.
