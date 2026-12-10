"""Creates the demo personas. Run from the project root:  python -m scripts.seed_demo

Then start the server; reminders for these medications are scheduled automatically.
"""
from app import config, db

db.init()

PERSONAS = [
    dict(phone='dev:umm-ahmed', name='Umm Ahmed', language='ar', prefers_voice=True, consent=True,
         needs={'max_walk_m': 150, 'other': 'uses a walking frame, tires easily'},
         home={'label': 'Al Mizhar, Dubai', 'lat': 25.2400, 'lng': 55.5000},
         caregiver_name='Ahmed (son)', caregiver_phone=config.DEMO_CAREGIVER_PHONE,
         caregiver_level='adherence', checkin_time='09:00'),
    dict(phone='dev:rajesh', name='Rajesh', language='en', prefers_voice=False, consent=True,
         needs={'wheelchair': True, 'max_walk_m': 0},
         home={'label': 'Al Nahda, Sharjah', 'lat': 25.3000, 'lng': 55.3720},
         caregiver_name='Priya (sister)', caregiver_phone=config.DEMO_CAREGIVER_PHONE,
         caregiver_level='alerts', checkin_time=None),
    dict(phone='dev:maria', name='Maria', language='en', prefers_voice=True, consent=True,
         needs={'max_walk_m': 300, 'other': 'low vision, cannot read small print'},
         home={'label': 'Al Majaz, Sharjah', 'lat': 25.3260, 'lng': 55.3850},
         caregiver_name='Ana (daughter, in Manila)', caregiver_phone=config.DEMO_CAREGIVER_PHONE,
         caregiver_level='full', checkin_time='10:00'),
]

MEDS = {
    'dev:umm-ahmed': [
        ('Metformin', '1 tablet, 500 mg', ['08:00', '20:00'], 'Take with food, twice daily.', 40),
        ('Amlodipine', '1 tablet, 5 mg', ['08:00'], 'Once daily in the morning.', 4),
    ],
    'dev:maria': [
        ('Levothyroxine', '1 tablet, 50 mcg', ['07:00'], 'On an empty stomach, 30 minutes before breakfast.', 25),
    ],
}

for p in PERSONAS:
    if db.get_user_by_phone(p['phone']):
        print('exists:', p['name'])
        continue
    user = db.get_or_create_user(p['phone'])
    db.update_user(user.id, **{k: v for k, v in p.items() if k != 'phone'})
    for name, dose, times, instructions, left in MEDS.get(p['phone'], []):
        db.add_medication(user.id, name, dose, times, instructions, left)
    print('created:', p['name'], 'user id', user.id)

print('\nMedications:')
for m in db.active_medications():
    print(f'  med id {m.id}: {m.name} for user {m.user_id} at {m.times}')
