"""Fixed messages sent by the scheduler and safety layer, per language.

Add more languages by adding keys. Anything missing falls back to English.
Caregiver messages are in English by default; translate as needed.
"""
TEXTS = {
    'dose_reminder': {
        'en': "It's time for your {name} ({dose}). Have you taken it?",
        'ar': 'حان وقت دواء {name} ({dose}). هل أخذته؟',
    },
    'dose_nudge': {
        'en': 'Just checking: did you take your {name}?',
        'ar': 'أردت أن أتأكد: هل أخذت دواء {name}؟',
    },
    'dose_call': {
        'en': 'Hello, this is Rafeeq. It is time for your {name}. Please check your WhatsApp.',
    },
    'checkin': {
        'en': 'Hello {first}, how are you today? Did you sleep well?',
        'ar': 'مرحباً {first}، كيف حالك اليوم؟ هل نمت جيداً؟',
    },
    'checkin_nudge': {
        'en': "Are you there, {first}? Just reply with anything so I know you're okay.",
        'ar': 'هل أنت هنا يا {first}؟ أرسل أي رد حتى أطمئن عليك.',
    },
    'checkin_call': {
        'en': 'Hello, this is Rafeeq checking on you. Please reply on WhatsApp so your family knows you are okay.',
    },
    'trip_reminder': {
        'en': 'Your taxi to {dest} comes at {time}. Please start getting ready.',
        'ar': 'سيارتك إلى {dest} ستصل الساعة {time}. من فضلك ابدأ بالاستعداد.',
    },
    'trip_delay_small': {
        'en': 'Your taxi is running about {minutes} minutes late.{clinic}',
        'ar': 'سيارتك متأخرة حوالي {minutes} دقيقة.{clinic}',
    },
    'trip_rebooked': {
        'en': 'Your taxi was badly delayed, so I booked a new one. It arrives at {time}.{clinic}',
        'ar': 'تأخرت سيارتك كثيراً، لذلك حجزت سيارة جديدة. ستصل الساعة {time}.{clinic}',
    },
    'clinic_told': {
        'en': " I've let the clinic know you may be a little late.",
        'ar': ' وأبلغت العيادة أنك قد تتأخر قليلاً.',
    },
    'emergency': {
        'en': 'Please call 998 now for an ambulance. I am alerting your family at the same time.',
        'ar': 'من فضلك اتصل بالرقم 998 الآن لطلب الإسعاف. وأنا أبلغ عائلتك الآن.',
        'hi': 'कृपया अभी 998 पर एम्बुलेंस के लिए कॉल करें। मैं आपके परिवार को भी सूचित कर रहा हूँ।',
    },
    'emergency_followup': {
        'en': 'Are you safe now? Has help arrived? Please reply so I know you are okay.',
        'ar': 'هل أنت بأمان الآن؟ هل وصلت المساعدة؟ من فضلك رد حتى أطمئن عليك.',
    },
    'voice_unavailable': {
        'en': "Sorry, I couldn't understand that voice note. Could you try again or type your message?",
        'ar': 'عذراً، لم أفهم الرسالة الصوتية. هل يمكنك المحاولة مرة أخرى أو كتابة رسالتك؟',
    },
}


def t(key, language='en', **values):
    options = TEXTS[key]
    template = options.get(language) or options['en']
    return template.format(**values)


def first_name(user):
    return user.name or ('صديقي' if user.language == 'ar' else 'there')
