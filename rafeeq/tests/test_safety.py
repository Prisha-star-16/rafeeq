from app import safety

EMERGENCIES = ['I fell in the bathroom', "I can't breathe", 'my chest pain is bad',
               'طحت في الحمام', 'ما اقدر اتنفس', 'ألم في صدري', 'मैं गिर गया', 'Nahulog ako']
NORMAL = ['yes', 'I took my pills', 'book a taxi to Rashid Hospital tomorrow', 'نعم أخذته',
          'what time is my appointment?', 'thank you']


def test_emergencies_detected():
    missed = [m for m in EMERGENCIES if not safety.is_emergency(m)]
    assert not missed, f'Missed: {missed}'


def test_normal_messages_pass():
    flagged = [m for m in NORMAL if safety.is_emergency(m)]
    assert not flagged, f'Wrongly flagged: {flagged}'
