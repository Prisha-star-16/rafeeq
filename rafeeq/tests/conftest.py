import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['DATABASE_URL'] = 'sqlite:///' + os.path.join(tempfile.mkdtemp(), 'test.db')
os.environ['SAFETY_LLM'] = '0'
os.environ['TWILIO_ACCOUNT_SID'] = ''
os.environ['OPENAI_API_KEY'] = ''
os.environ['GOOGLE_MAPS_API_KEY'] = ''
