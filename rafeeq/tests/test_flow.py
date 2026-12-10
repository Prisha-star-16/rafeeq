"""Runs the agent loop with a fake Claude to check tools, scheduling and history."""
from types import SimpleNamespace as NS

from app import agent, db, messaging, scheduler, tools


class FakeClaude:
    """First call: asks to save a medication. Second call: replies with text."""
    def __init__(self):
        self.calls = 0
        self.messages = self

    def create(self, **kwargs):
        self.calls += 1
        if self.calls == 1:
            return NS(stop_reason='tool_use', content=[NS(
                type='tool_use', id='t1', name='save_medication',
                input={'name': 'Metformin', 'dose': '500 mg', 'times': ['08:00', '20:00']})])
        assert kwargs['messages'][-1]['content'][0]['type'] == 'tool_result'
        return NS(stop_reason='end_turn', content=[NS(type='text', text='Saved. I will remind you.')])


def test_agent_saves_medication_and_escalates(monkeypatch):
    db.init()
    monkeypatch.setattr(agent, '_client', FakeClaude())
    user = db.get_or_create_user('dev:test')
    db.update_user(user.id, name='Test', consent=True, caregiver_phone='dev:carer',
                   caregiver_level='adherence')
    reply = agent.run(db.get_user(user.id), 'yes save it')
    assert reply == 'Saved. I will remind you.'
    meds = db.active_medications(user.id)
    assert meds and meds[0].times == '08:00,20:00'
    assert any(j.id.startswith(f'med-{meds[0].id}-') for j in scheduler.scheduler.get_jobs())

    # Reminder -> no answer x3 -> missed + caregiver told
    log_id = scheduler.dose_reminder(meds[0].id)
    assert 'Metformin' in db.profile_summary(db.get_user(user.id))
    for _ in range(3):
        result = scheduler.check_dose(log_id)
    assert result == 'missed'
    assert any(m['to'] == 'dev:carer' and 'Metformin' in m['text'] for m in messaging.OUTBOX)

    # Next reminder, user confirms via the tool
    log2 = scheduler.dose_reminder(meds[0].id)
    out = tools.execute('log_dose', {'status': 'taken'}, db.get_user(user.id))
    assert out['recorded'] == 'taken' and db.get_dose_log(log2).status == 'taken'

    history = db.recent_messages(user.id)
    assert history[0]['role'] == 'user'
    assert all(a['role'] != b['role'] for a, b in zip(history, history[1:]))
