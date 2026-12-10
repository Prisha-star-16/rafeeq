"""Family view for caregivers.  Run:  streamlit run dashboard/app.py

Shows only what the user's privacy setting allows:
  alerts     -> safety alerts and trips
  adherence  -> + medication history
  full       -> + conversation summary
"""
import os
import sys
from datetime import timedelta

import pandas as pd
import streamlit as st
from sqlalchemy import text

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import db  # noqa: E402

st.set_page_config(page_title='Rafeeq family view', page_icon='🤝', layout='wide')
st.markdown("""<style>
html, body, [class*="css"] { font-size: 18px; }
h1 { font-weight: 700; letter-spacing: -0.5px; }
.alert-urgent { background:#FBE9E7; border-left:6px solid #B23A2B; padding:0.8rem 1rem; margin:0.4rem 0; border-radius:4px; }
.alert-normal { background:#E4EEEE; border-left:6px solid #1F6F78; padding:0.8rem 1rem; margin:0.4rem 0; border-radius:4px; }
</style>""", unsafe_allow_html=True)

db.init()


def q(sql, **params):
    df = pd.read_sql(text(sql), db.engine, params=params)
    for col in df.columns:
        if col.endswith('_at'):
            df[col] = pd.to_datetime(df[col])
    return df


users = q('select id, name, caregiver_level from users where name is not null order by name')
if users.empty:
    st.title('Rafeeq family view')
    st.info('No one is using Rafeeq yet. Run  python -m scripts.seed_demo  to add the demo personas.')
    st.stop()

with st.sidebar:
    name = st.selectbox('Family member', users['name'])
    row = users[users['name'] == name].iloc[0]
    uid, level = int(row['id']), row['caregiver_level']
    st.caption(f'{name} has chosen to share: **{level}**')
    show_agent = st.toggle('Show what Rafeeq did (demo)', value=False)
    st.button('Refresh')

st.title(f'How {name} is doing')
since = db.now() - timedelta(days=7)

# ---- alerts (always visible)
alerts = q('select created_at, kind, detail from alerts where user_id = :u and created_at >= :s '
           'order by created_at desc', u=uid, s=since)
urgent = alerts[alerts['kind'].isin(['emergency', 'missed_checkin'])]

c1, c2, c3 = st.columns(3)
c1.metric('Urgent alerts this week', len(urgent))
trips = q("select pickup_at, destination, mode, status, notes from trips where user_id = :u "
          "and pickup_at >= :s order by pickup_at", u=uid, s=db.now() - timedelta(hours=2))
c2.metric('Upcoming trips', len(trips))

if level in ('adherence', 'full'):
    doses = q('select m.name as medicine, m.dose, d.scheduled_at, d.status from dose_logs d '
              'join medications m on m.id = d.medication_id where d.user_id = :u and d.scheduled_at >= :s '
              'order by d.scheduled_at desc', u=uid, s=since)
    done = doses[doses['status'] != 'pending']
    taken = int((done['status'] == 'taken').sum())
    c3.metric('Doses taken this week', f'{taken} of {len(done)}' if len(done) else 'No doses yet')
else:
    c3.metric('Medication details', 'Not shared')

st.subheader('Alerts')
if alerts.empty:
    st.write('Nothing to worry about this week.')
for _, a in alerts.head(15).iterrows():
    css = 'alert-urgent' if a['kind'] in ('emergency', 'missed_checkin') else 'alert-normal'
    label = a['kind'].replace('_', ' ').capitalize()
    st.markdown(f"<div class='{css}'><strong>{label}</strong> · {a['created_at']:%a %d %b, %H:%M}"
                f"<br>{a['detail']}</div>", unsafe_allow_html=True)

st.subheader('Trips')
if trips.empty:
    st.write('No trips booked.')
else:
    trips['pickup_at'] = pd.to_datetime(trips['pickup_at']).dt.strftime('%a %d %b, %H:%M')
    st.dataframe(trips.rename(columns=str.capitalize), hide_index=True, width='stretch')

if level in ('adherence', 'full'):
    st.subheader('Medicines')
    meds = q('select name, dose, times, pills_left, instructions from medications '
             'where user_id = :u and active = 1', u=uid)
    st.dataframe(meds.rename(columns={'name': 'Medicine', 'dose': 'Dose', 'times': 'Times',
                                      'pills_left': 'Pills left', 'instructions': "Doctor's instructions"}),
                 hide_index=True, width='stretch')
    if not doses.empty:
        doses['scheduled_at'] = pd.to_datetime(doses['scheduled_at']).dt.strftime('%a %d %b, %H:%M')
        st.dataframe(doses.rename(columns=str.capitalize), hide_index=True, width='stretch')

if level == 'full':
    st.subheader('Recent conversation')
    msgs = q('select created_at, role, content from messages where user_id = :u '
             'order by id desc limit 20', u=uid)
    for _, m in msgs.iloc[::-1].iterrows():
        who = name if m['role'] == 'user' else 'Rafeeq'
        st.markdown(f"**{who}** · {m['created_at']:%H:%M}  \n{m['content']}")

if show_agent:
    st.divider()
    st.subheader('What Rafeeq did')
    st.caption('Every tool the agent used, with what it sent and what came back. For demos and audits.')
    calls = q('select created_at, name, input, output from tool_calls where user_id = :u '
              'order by id desc limit 30', u=uid)
    st.dataframe(calls, hide_index=True, width='stretch')
