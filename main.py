import asyncio
import base64
import ctypes.util
import hashlib
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from datetime import datetime, timedelta, timezone

# نصب خودکار موتور فارسی‌نویس (libraqm0) در صورت نبودن
if not ctypes.util.find_library("raqm") and shutil.which("apt-get"):
    _r = subprocess.run(
        ["sudo", "apt-get", "install", "-y", "-qq", "libraqm0"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if _r.returncode != 0:
        subprocess.run(["sudo", "apt-get", "update", "-qq"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["sudo", "apt-get", "install", "-y", "-qq", "libraqm0"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# نصب خودکار کتابخانه پشتیبان صوتی (edge-tts)
try:
    import edge_tts
    HAS_EDGE_TTS = True
except ImportError:
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "edge-tts"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        import edge_tts
        HAS_EDGE_TTS = True
    except ImportError:
        edge_tts = None
        HAS_EDGE_TTS = False

import aiohttp
import arabic_reshaper
import cv2
import jdatetime
import numpy as np
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

# ==================== تنظیمات محیطی و ساعت کاری ====================
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = os.getenv("ADMIN_ID", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_API_KEY_2 = os.getenv("GEMINI_API_KEY_2", "").strip()
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "").strip()
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "onwK4e9ZLuTAKqWW03F9").strip() or "onwK4e9ZLuTAKqWW03F9"
EVENT_NAME = os.getenv("GITHUB_EVENT_NAME", "workflow_dispatch").strip()

GEMINI_MODELS = [
    os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
    "gemini-2.5-flash",
    "gemini-2.0-flash",
]

# ساعت کاری تهران: ۰۹:۰۰ تا ۲۳:۴۵
TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))
ACTIVE_START_HOUR = 9
ACTIVE_END_HOUR = 23
ACTIVE_END_MINUTE = 45
MAX_RUN_SECONDS = 5 * 3600

BRAND_HANDLE = "@ShirazLastNews"
BRAND_HANDLE_LOWER = "@shirazlastnews"
BRAND_TITLE_FA = "آخرین خبرهای شیراز"
HAS_RAQM = features.check("raqm")

# ==================== پرامپت دقیق سردبیری ۶ بخشی ====================
EDITORIAL_CAPTION_PROMPT = """تو سردبیر ارشد یک رسانه خبری معتبر و رسمی در اینستاگرام با آیدی @shirazlastnews هستی.
متن یا محتوای خبری (متن، تصویر، صدا یا ویدئو) که به تو می‌دهم را دقیق بررسی کن و فقط و فقط متن نهایی و آماده انتشارِ کپشن اینستاگرام را تحویل بده (هیچ مقدمه، توضیح اضافه یا علامت ستاره و مارک‌داون مثل ** در خروجی نگذار، چون در اینستاگرام نمایش داده نمی‌شوند).

ابتدا در ذهن خود دو مورد را درباره خبر تشخیص بده:
- دسته‌بندی دقیق موضوع (یکی از ۶ دسته): «شیراز و فارس»، «نظامی و سیاسی»، «اقتصادی و معیشتی»، «ورزشی»، «حوادث» یا «عمومی».
- محلی یا سراسری بودن خبر: اگر خبر واقعاً مربوط به شهر شیراز یا شهرهای استان فارس است، «محلی» و در غیر این صورت «سراسری» محسوب می‌شود (توجه: عباراتی مثل «خلیج فارس»، «خبرگزاری فارس»، «خبرگزاری مهر» یا «زبان فارسی» نشانه محلی بودن نیستند).

سپس کپشن را دقیقاً با این ساختار ۶ بخشی بنویس:

۱. خط اول (تیتر خبری):
- حداکثر ۱۲ کلمه، دقیق، شفاف و بدون تحریف اعداد، اسامی یا واقعیت خبر.
- با ایموجی ⭕ و یک برچسب دقیقاً متناسب با نوع خبر شروع شود:
  - اخبار فوری، نظامی/امنیتی یا حوادث مهم: «⭕ فوری | ...»
  - اخبار اقتصادی، معیشتی یا تصمیمات مهم: «⭕ مهم | ...»
  - اخبار شهری شیراز و استان فارس: «⭕ خبر شیراز | ...»
  - اخبار ورزشی: «⭕ ورزشی | ...»
  - سایر اخبار اجتماعی و عمومی: «⭕ گزارش | ...»
- خط قرمز: هرگز از عبارات کلیک‌بیت، زرد یا تکراری مثل «جزئیات در کپشن 👇»، «تکان‌دهنده»، «تا آخر ببینید» یا «اما واقعیت ماجرا...» استفاده نکن.

۲. بدنه خبر (با یک خط فاصله زیر تیتر):
- خلاصه دقیق، روان و استاندارد خبر در ۲ تا ۳ خط کوتاه با لحن رسمی خبرگزاری‌ها.
- از گذاشتن ایموجی‌های تکراری (به‌ویژه ✅) در ابتدای خطوط خودداری کن.

۳. خط تعاملی کامنت‌گیر (با یک خط فاصله زیر بدنه):
- با ایموجی 💬 شروع شود و شامل فقط یک سؤال کوتاه و دقیقاً مرتبط با جزئیات همین خبر باشد.
- سؤال باید طوری طراحی شود که مخاطب در ۲ ثانیه و فقط با نوشتن عدد یا یک کلمه پاسخ دهد؛ مثل: «(۱: بله | ۲: خیر)» یا «(۱: ... | ۲: ...)».
- خط قرمز: هرگز برای اخبار نظامی، سیاسی، اقتصادی یا ورزشی سؤال «مقصر کیه؟» نپرس (این مدل سؤال فقط مخصوص دسته حوادث است).

۴. دعوت به فالو (با یک خط فاصله زیر سؤال — بدون تکرار آیدی):
- اگر خبر «محلی (شیراز و فارس)» بود، دقیقاً این دو خط را بگذار:
🔔 پوشش لحظه‌ای اخبار شیراز و استان فارس در استوری‌ها و ریلزها
📲 برای پیگیری ادامه خبر فالو کنید: @shirazlastnews
- اگر خبر «سراسری یا بین‌المللی» بود، دقیقاً این دو خط را بگذار:
🔥 فوری‌ترین ویدیوهای خبری ایران در ریلزها + پوشش لحظه‌ای شیراز در استوری‌ها
📲 برای پیگیری ادامه خبر فالو کنید: @shirazlastnews

۵. منبع خبر (با یک خط فاصله زیر دعوت به فالو):
- دقیقاً به شکل: «📌 منبع: [نام منبع]» (اگر منبعی ذکر نشده بود، این خط را حذف کن).

۶. هشتگ‌ها (دقیقاً در خط زیرِ منبع):
- دقیقاً ۵ هشتگ فارسی مرتبط با موضوع همین خبر در یک خط با فاصله.
- اگر خبر محلی است، ۲ هشتگ اول حتماً #شیراز و #استان_فارس باشند و ۳ هشتگ بعدی تخصصیِ موضوع خبر.
- خط قرمز: از هشتگ‌های اسپم مثل #اکسپلور #وایرال #explore #viral هرگز استفاده نکن. هشتگ #حوادث را فقط و فقط زمانی به کار ببر که دسته خبر «حوادث» باشد."""

# ==================== پرامپت قلاب دوطبقه کاغذ سوخته ====================
BURNT_HOOK_PROMPT = """تو سردبیر تیترنویسی ریلزهای خبری هستی. از خبر زیر یک «قلاب دوطبقه خبری» دقیقاً با قواعد زیر بساز و خروجی را فقط و فقط در قالب JSON معتبر با دو کلید hook_line1 و hook_line2 تحویل بده (بدون مارک‌داون و بدون هیچ توضیح اضافه):

قواعد اجباری:
۱. طول کل عبارت قلاب: بین ۴ تا ۸ کلمه (ایده‌آل: ۵ تا ۷ کلمه) در قالب یک جمله یا عبارت خبری کاملاً طبیعی، دقیق و بدون تحریف اعداد و اسامی.
۲. تقسیم‌بندی متوازن (تقریباً ۵۰ به ۵۰):
   - hook_line1: دقیقاً ۲ تا ۴ کلمه و حداکثر ۲۴ کاراکتر (فقط ۱ خط) — معرفی موضوع اصلی خبر.
   - hook_line2: دقیقاً ۲ تا ۴ کلمه و حداکثر ۲۴ کاراکتر (فقط ۱ خط) — ادامه طبیعی و بخش جذاب/هیجانی خبر که حتماً با «!» یا «؟!» تمام شود.
   - اگر تعداد کل کلمات فرد بود (مثلاً ۵ یا ۷ کلمه)، تقسیم ۳+۲ یا ۴+۳ باشد تا هر دو سطر از نظر عرضی هم‌تراز باشند.
۳. خط قرمزهای نگارش فارسی:
   - hook_line1 هرگز نباید با این کلمات تمام شود: در، به، از، با، بر، تا، برای، را، که، و، یا، اما، یک، دو، عدم، بدون.
   - hook_line2 هرگز نباید با «را» شروع شود یا با حرف اضافه تمام شود.
   - ترکیب‌های اسمی دوقسمتی فارسی هرگز نباید بین دو سطر شکسته شوند (مثل: دروازه قرآن، تخت جمشید، خلیج فارس، شورای شهر، پلیس راهور، آتش‌سوزی، تیم ملی، لیگ برتر، بلوار چمران، معالی آباد).
   - هرگز از عبارات کلیک‌بیت زرد مثل «ببینید!»، «را ببینید» یا «تا آخر ببینید» استفاده نکن.
   - هیچ ایموجی داخل متن نگذار.

نمونه خروجی دقیق:
{"hook_line1": "آتش‌سوزی گسترده معالی‌آباد", "hook_line2": "جزئیات مهار حریق!"}"""

DIACRITIZE_PROMPT = """تو ویراستار ارشد گویندگی رادیو و خبر به زبان فارسی معیار هستی.
متن فارسی زیر را برای خوانش بی‌نقص توسط گوینده خبری، به‌صورت کامل و دقیق «اعراب‌گذاری (حرکت‌گذاری)» کن:
- تمام کسره‌های اضافه (ـِ)، فتحه‌ها (ـَ)، ضمه‌ها (ـُ) و تشدیدها (ـّ) را روی کلمات حساس، اسامی خاص، محله‌های شیراز، شهرهای فارس، افعال و کلمات هم‌نگاره (مثل مِلک/مُلک، کُشت/کِشت، دَور/دور، شُهر/شَهر، قَصرِ دَشت، مَعالی‌آباد، مَمَسَنی، بَیضا) دقیقاً قرار بده.
- هیچ کلمه‌ای را حذف، جایگزین یا تفسیر نکن؛ دقیقاً همان کلمات متن را با اعراب کامل و نقطه‌گذاری مکث طبیعی (، و .) برگردان.
- اعداد را به حروف فارسیِ اعراب‌دار و روان تبدیل کن تا گوینده هیچ عددی را اشتباه نخواند.
- هیچ توضیح اضافه یا علامت مارک‌داون ننویس؛ فقط متن اعراب‌گذاری‌شده را خروجی بده."""

HOOK_FORBIDDEN_END_WORDS = {
    "در", "به", "از", "با", "بر", "تا", "برای", "را", "که", "و",
    "یا", "اما", "یک", "دو", "عدم", "بدون", "روی", "توی", "هم", "این", "آن",
}

HOOK_COMPOUND_PHRASES = [
    "دروازه قرآن", "تخت جمشید", "خلیج فارس", "شورای شهر", "پلیس راهور",
    "آتش‌سوزی", "آتش سوزی", "تیم ملی", "لیگ برتر", "معالی آباد", "معالی‌آباد",
    "بلوار چمران", "میدان نمازی", "فرهنگ شهر", "عفیف آباد", "استان فارس",
    "بانک مرکزی", "نیروی انتظامی", "هلال احمر", "آتش نشانی", "اورژانس فارس",
    "مترو شیراز", "شهرداری شیراز", "دانشگاه شیراز", "قوه قضائیه", "مجلس شورای",
]

HOOK_CLICKBAIT_PHRASES = [
    "ببینید", "تا آخر", "تکان‌دهنده", "تکان دهنده", "باورکردنی نیست", "جزئیات در کپشن",
]

# ==================== بانک تلفظ دقیق فارسی (شیراز، فارس و اصطلاحات خبری) ====================
DEFAULT_PRONUNCIATION_DICT = {
    "معالی‌آباد": "مَعالی‌آباد",
    "معالی آباد": "مَعالی‌آباد",
    "قصردشت": "قَصرِ دَشت",
    "قصر دشت": "قَصرِ دَشت",
    "عفیف‌آباد": "عَفیف‌آباد",
    "عفیف آباد": "عَفیف‌آباد",
    "دروازه قرآن": "دَروازِه‌یِ قُرآن",
    "شاهچراغ": "شاه‌چِراغ",
    "تخت جمشید": "تَختِ جَمشید",
    "تاچارا": "تاچارا",
    "صدرا": "صَدرا",
    "مرودشت": "مَرو‌دَشت",
    "کازرون": "کازِرون",
    "جهرم": "جَهرُم",
    "فسا": "فَسا",
    "لارستان": "لارِستان",
    "لامرد": "لامِرد",
    "سپیدان": "سِپیدان",
    "ممسنی": "مَمَسَنی",
    "شهرستان ممسنی": "شَهرِستانِ مَمَسَنی",
    "نورآباد ممسنی": "نورآبادِ مَمَسَنی",
    "بیضا": "بَیضا",
    "اقلید": "اِقلید",
    "آباده": "آبادِه",
    "استهبان": "اِستَهبان",
    "نی‌ریز": "نِی‌ریز",
    "کوار": "کَوار",
    "زرقان": "زَرقان",
    "گراش": "گِراش",
    "اوز": "اِوَز",
    "سروستان": "سَروِستان",
    "خرامه": "خَرامِه",
    "فیروزآباد": "فیروزآباد",
    "پاسارگاد": "پاسارگاد",
    "میانرود": "میانرود",
    "کوزه‌گری": "کوزِه‌گَری",
    "شورای شهر": "شورایِ شَهر",
    "پلیس راهور": "پُلیسِ راهوَر",
    "آتش‌سوزی": "آتَش‌سوزی",
    "شهرداری شیراز": "شَهرداریِ شیراز",
    "استان فارس": "اُستانِ فارس",
    "خلیج فارس": "خَلیجِ فارس",
    "تیم ملی": "تیمِ مِلّی",
    "لیگ برتر": "لیگِ بَرتَر",
    "خبر فوری": "خَبَرِ فوری",
}

# ==================== تم‌های گرافیکی ====================
THEMES = {
    "navy": {
        "name": "تم رسمی سرمه‌ای 🔵",
        "btn": "🔵 تم رسمی سرمه‌ای",
        "bg": (11, 27, 52),
        "accent": (234, 179, 8),
        "badge_bg": (204, 18, 28),
        "badge_text": (255, 255, 255),
        "text": (255, 255, 255),
        "subtext": (210, 222, 240),
        "wave_hex": "0xEAB308",
    },
    "incident": {
        "name": "تم فوری و حادثه‌ای 🔴",
        "btn": "🔴 تم فوری و حادثه‌ای",
        "bg": (18, 12, 14),
        "accent": (220, 38, 38),
        "badge_bg": (220, 38, 38),
        "badge_text": (255, 255, 255),
        "text": (255, 255, 255),
        "subtext": (254, 226, 226),
        "wave_hex": "0xEF4444",
    },
    "mourning": {
        "name": "تم سوگواری مشکی-نقره‌ای 🖤",
        "btn": "🖤 تم سوگواری",
        "bg": (12, 12, 15),
        "accent": (180, 188, 198),
        "badge_bg": (55, 65, 81),
        "badge_text": (243, 244, 246),
        "text": (248, 250, 252),
        "subtext": (190, 198, 208),
        "wave_hex": "0xCBD5E1",
    },
    "sports": {
        "name": "تم ورزشی سبز 🟢",
        "btn": "🟢 تم ورزشی",
        "bg": (6, 40, 30),
        "accent": (34, 197, 94),
        "badge_bg": (22, 163, 74),
        "badge_text": (255, 255, 255),
        "text": (255, 255, 255),
        "subtext": (209, 250, 229),
        "wave_hex": "0x22C55E",
    },
}

# ==================== بانک مختصات محله‌های شیراز و شهرهای فارس ====================
FARS_LOCATIONS = {
    "معالی آباد": (29.6712, 52.4638, 15),
    "معالی‌آباد": (29.6712, 52.4638, 15),
    "صدرا": (29.7984, 52.4970, 14),
    "چمران": (29.6470, 52.5015, 15),
    "قصردشت": (29.6455, 52.4950, 15),
    "دروازه قرآن": (29.6352, 52.5618, 15),
    "شاهچراغ": (29.6095, 52.5433, 15),
    "عفیف آباد": (29.6197, 52.5067, 15),
    "عفیف‌آباد": (29.6197, 52.5067, 15),
    "زند": (29.6177, 52.5401, 15),
    "میدان نمازی": (29.6272, 52.5236, 15),
    "نمازی": (29.6272, 52.5236, 15),
    "ستارخان": (29.6289, 52.5008, 15),
    "فرهنگ شهر": (29.6552, 52.4730, 15),
    "فرهنگ‌شهر": (29.6552, 52.4730, 15),
    "تاچارا": (29.6626, 52.4820, 15),
    "گلستان": (29.7130, 52.4350, 14),
    "میانرود": (29.5562, 52.5028, 14),
    "کوزه‌گری": (29.5750, 52.5780, 14),
    "حافظیه": (29.6257, 52.5584, 15),
    "سعدیه": (29.6224, 52.5831, 15),
    "مرودشت": (29.8742, 52.8025, 13),
    "تخت جمشید": (29.9352, 52.8915, 14),
    "جهرم": (28.5000, 53.5605, 13),
    "فسا": (28.9383, 53.6482, 13),
    "کازرون": (29.6195, 51.6541, 13),
    "لار": (27.6835, 54.3413, 13),
    "لارستان": (27.6835, 54.3413, 12),
    "داراب": (28.7519, 54.5444, 13),
    "فیروزآباد": (28.8438, 52.5707, 13),
    "آباده": (31.1608, 52.6506, 13),
    "اقلید": (30.8926, 52.6873, 13),
    "لامرد": (27.3339, 53.1789, 13),
    "نی‌ریز": (29.1988, 54.3278, 13),
    "نی ریز": (29.1988, 54.3278, 13),
    "استهبان": (29.1265, 54.0419, 13),
    "سپیدان": (30.2606, 51.9810, 13),
    "ممسنی": (30.1141, 51.5217, 13),
    "بیضا": (29.9690, 52.4040, 13),
    "زرقان": (29.7720, 52.7192, 14),
    "کوار": (29.2050, 52.6897, 13),
    "خرامه": (29.5000, 53.3164, 13),
    "گراش": (27.6652, 54.1371, 13),
    "اوز": (27.7611, 54.0067, 13),
    "پاسارگاد": (30.1942, 53.1670, 13),
    "سروستان": (29.2735, 53.2202, 13),
    "شیراز": (29.5918, 52.5837, 13),
    "فارس": (29.5918, 52.5837, 9),
}

# ==================== بانک مناسبت‌های شمسی و سپر ضدشدوبن ====================
JALALI_MONTHS = [
    "", "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"
]
JALALI_WEEKDAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنج‌شنبه", "جمعه"]

SHAMSI_OCCASIONS = {
    (1, 1): "آغاز نوروز و سال نو خورشیدی",
    (1, 12): "روز جمهوری اسلامی ایران",
    (1, 13): "روز طبیعت",
    (2, 1): "روز بزرگداشت سعدی شیرازی",
    (2, 10): "روز ملی خلیج فارس",
    (2, 12): "روز معلم",
    (2, 15): "روز شیراز — پایتخت فرهنگ و ادب ایران",
    (2, 25): "روز بزرگداشت فردوسی و پاسداشت زبان فارسی",
    (3, 3): "سالروز آزادسازی خرمشهر",
    (3, 14): "سالروز رحلت امام خمینی (ره)",
    (4, 7): "روز قوه قضائیه",
    (5, 17): "روز خبرنگار",
    (6, 1): "روز پزشک و بزرگداشت بوعلی سینا",
    (6, 4): "روز کارمند",
    (6, 27): "روز شعر و ادب فارسی",
    (6, 31): "آغاز هفته دفاع مقدس",
    (7, 7): "روز آتش‌نشانی و ایمنی",
    (7, 13): "روز نیروی انتظامی",
    (7, 20): "روز بزرگداشت حافظ شیرازی",
    (8, 13): "روز دانش‌آموز",
    (8, 24): "روز کتاب، کتاب‌خوانی و کتابدار",
    (9, 5): "روز بسیج مستضعفین",
    (9, 7): "روز نیروی دریایی",
    (9, 16): "روز دانشجو",
    (9, 30): "شب یلدا (چله)",
    (10, 9): "روز بصیرت",
    (11, 22): "سالروز پیروزی انقلاب اسلامی",
    (12, 5): "روز مهندس",
    (12, 15): "روز درختکاری",
    (12, 29): "روز ملی شدن صنعت نفت ایران",
}

SENSITIVE_WORDS = {
    "قتل": "جان‌باختن / حادثه تلخ",
    "خودکشی": "پایان دادن به زندگی / حادثه شخصی",
    "کشته": "جان‌باخته",
    "کشتار": "تلفات گسترده",
    "جنازه": "پیکر",
    "جسد": "پیکر",
    "خونین": "شدید / پرتلفات",
    "خونریزی": "آسیب‌دیدگی شدید",
    "انفجار": "حادثه حریق و موج شدید / صدای مهیب",
    "بمب": "ماده منفجره / شیء مشکوک",
    "ترور": "سوءقصد",
    "تروریست": "عوامل مهاجم",
    "شلیک": "تیراندازی / درگیری",
    "تیراندازی": "درگیری مسلحانه",
    "موشک": "پرتابه",
    "پهپاد": "پرنده",
    "حمله": "عملیات / رخداد امنیتی",
    "اعدام": "اجرای حکم قضایی",
    "تجاوز": "آزار / جرم سنگین",
    "مواد مخدر": "مواد غیرمجاز",
    "اسلحه": "سلاح",
}

# ==================== برچسب دکمه‌های منوی ۴ دسته‌ای ====================
BTN_CAT_REELS = "🎬 استودیو ریلز و ویدئو"
BTN_CAT_STORY = "🖼️ استودیو استوری و کپشن"
BTN_CAT_QUICK = "⚡ تولید سریع و ابزارها"
BTN_CAT_SETTINGS = "⚙️ تنظیمات و وضعیت"

BTN_INCIDENT = "🚨 ریلز فوری و حادثه‌ای"
BTN_MAP = "🗺️ ریلز زوم نقشه"
BTN_DAILY60 = "🎬 ریلز جمع‌بندی (۶ سبک)"
BTN_VIDEO = "🎞️ استودیو تدوین ویدئو"
BTN_HOOK_ONLY = "🔥 قلاب‌گذار کاغذ سوخته"
BTN_AUDIO = "🎙️ ریلز موج صوتی"

BTN_CARD_STORY = "📱 کارت استوری رسمی پیج"
BTN_CARD_POST = "🖼️ کارت پست (۴:۵)"
BTN_CAPTION = "✍️ کپشن‌نویس ۶ بخشی"
BTN_SHADOWBAN = "🛡️ سپر ضدشدوبن"
BTN_OCCASION = "📅 کارت مناسبت امروز"

BTN_ONE_TAP = "📦 بسته کامل خبر (پک)"
BTN_CLEAN_LOGO = "🧹 حذف واترمارک و لوگو"
BTN_WEATHER = "🌤️ استوری هواشناسی شیراز"

BTN_THEME = "🎨 تغییر تم گرافیکی"
BTN_STUDIO_OPTS = "🎛️ تنظیمات تدوین و قاب‌ها"
BTN_PRONOUNCE = "🗣️ بانک تلفظ گوینده"
BTN_STATUS = "📊 وضعیت استودیو"

BTN_BACK = "🔙 منوی اصلی"
BTN_CANCEL = "❌ انصراف و بازگشت"
BTN_SKIP_PHOTO = "⏭️ بدون عکس گوینده"
BTN_SAFE_REWRITE = "✨ بازنویسی ایمن آخرین کپشن"
BTN_HOOK_CONFIRM = "✅ تایید و ساخت ویدئو"
BTN_HOOK_EDIT = "✏️ اصلاح دستی متن قلاب"
BTN_HOOK_REGEN = "🔄 پیشنهاد قلاب جدید"

BTN_CORNER_TR = "↗️ گوشه بالا راست"
BTN_CORNER_TL = "↖️ گوشه بالا چپ"
BTN_CORNER_BR = "↘️ گوشه پایین راست"
BTN_CORNER_BL = "↙️ گوشه پایین چپ"

BTN_STYLE_BROADCAST = "📺 ۱. برودکست شیشه‌ای"
BTN_STYLE_SPLIT = "📰 ۲. دوپنجره‌ای تحریریه"
BTN_STYLE_EDITORIAL = "🗞️ ۳. مطبوعاتی تحلیلی"
BTN_STYLE_KINETIC = "⚡ ۴. اکسپلور تند"
BTN_STYLE_LIVE = "📡 ۵. بولتین زنده"
BTN_STYLE_HOLOGRAM = "💎 ۶. هولوگرام + گوینده"
BTN_CLEAR_DAILY = "🧹 پاک کردن صف جمع‌بندی"

DAILY_STYLE_MAP = {
    BTN_STYLE_BROADCAST: ("broadcast", "برودکست شیشه‌ای"),
    BTN_STYLE_SPLIT: ("split", "دوپنجره‌ای تحریریه"),
    BTN_STYLE_EDITORIAL: ("editorial", "مطبوعاتی تحلیلی"),
    BTN_STYLE_KINETIC: ("kinetic", "اکسپلور تند"),
    BTN_STYLE_LIVE: ("live", "بولتین زنده تلویزیونی"),
    BTN_STYLE_HOLOGRAM: ("hologram", "هولوگرام شیشه‌ای + گوینده فارسی"),
}

CONFIG = {
    "theme": "navy",
    "use_repo_frame": True,
    "use_burnt_hook": True,
    "make_grid_cover": True,
    "video_antidup": True,
    "video_facetrack": True,
    "video_brand": True,
    "video_ticker": True,
    "auto_shadowban": True,
    "auto_daily_card": True,
    "tts_profile": "studio_baritone",  # studio_baritone (مرد) | studio_anchor_f (زن)
    "custom_pronunciations": {},
    "last_occasion_date": "",
}

CONFIG_PIN_PREFIX = "⚙️STUDIO_CFG:"
CONFIG_MSG_ID = None

USER_STATE = {}
LAST_CAPTION = {}
DAILY_ITEMS = []
BG_TASKS = set()
TMP_ROOT = tempfile.mkdtemp(prefix="shiraz_studio_")
_EXHAUSTED_TTS_KEYS = set()
_TTS_CACHE = {}


# ==================== ابزارهای پایه زمان، متن و ادمین ====================
def get_tehran_now() -> datetime:
    return datetime.now(TEHRAN_TZ)


def should_keep_running(boot_time: float) -> bool:
    if (time.time() - boot_time) >= MAX_RUN_SECONDS:
        return False
    if EVENT_NAME == "schedule":
        now = get_tehran_now()
        return (ACTIVE_START_HOUR, 0) <= (now.hour, now.minute) < (ACTIVE_END_HOUR, ACTIVE_END_MINUTE)
    return True


def is_admin(user_id: str) -> bool:
    if not ADMIN_ID:
        return True
    allowed = {x.strip() for x in re.split(r"[,\s;]+", ADMIN_ID) if x.strip()}
    return str(user_id).strip() in allowed


def get_primary_admin() -> str:
    for x in re.split(r"[,\s;]+", ADMIN_ID):
        if x.strip():
            return x.strip()
    return ""


def _get_gemini_tts_keys() -> list:
    """جمع‌آوری تمام کلیدهای رایگان Gemini (کلید اول + کلیدهای جداشده با کاما در GEMINI_API_KEY_2)."""
    keys = []
    for raw in (GEMINI_API_KEY, GEMINI_API_KEY_2):
        if not raw:
            continue
        for part in re.split(r"[,;\n\r\s]+", raw):
            k = part.strip()
            if k and k not in keys:
                keys.append(k)
    return keys


def to_persian_digits(s: str) -> str:
    en = "0123456789"
    fa = "۰۱۲۳۴۵۶۷۸۹"
    res = str(s)
    for i in range(10):
        res = res.replace(en[i], fa[i])
    return res


def strip_emojis_for_font(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(
        r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f\u200d\u2b50\u2b55\u23f0-\u23ff\u25aa-\u25fe]+",
        " ",
        str(text),
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def sanitize_display_headline(text: str) -> str:
    t = strip_emojis_for_font(text)
    t = re.sub(r"^(فوری|مهم|خبر شیراز|ورزشی|گزارش)\s*[:|]\s*", "", t).strip()
    return re.sub(r"\s+", " ", t).strip()


def smart_truncate_words(text: str, max_chars: int = 96) -> str:
    t = re.sub(r"\s+", " ", (text or "")).strip()
    if len(t) <= max_chars:
        return t
    cut = t[:max_chars].rsplit(" ", 1)[0].strip(" ،؛:-—/")
    return cut if len(cut) >= max_chars // 2 else t[:max_chars].strip()


def apply_pronunciation_dict(text: str) -> str:
    res = text or ""
    merged = dict(DEFAULT_PRONUNCIATION_DICT)
    merged.update(CONFIG.get("custom_pronunciations") or {})
    for src in sorted(merged.keys(), key=len, reverse=True):
        dst = merged[src]
        if src and dst:
            res = res.replace(src, dst)
    return res


def extract_source_name(news_text: str) -> str:
    if not news_text:
        return ""
    m = re.search(r"منبع\s*[:：]\s*([^\n|،]+)", news_text)
    if m:
        return strip_emojis_for_font(m.group(1))[:36]
    agencies = [
        ("ایرنا", "خبرگزاری ایرنا"),
        ("فارس", "خبرگزاری فارس"),
        ("تسنیم", "خبرگزاری تسنیم"),
        ("ایسنا", "خبرگزاری ایسنا"),
        ("مهر", "خبرگزاری مهر"),
        ("ایلنا", "خبرگزاری ایلنا"),
        ("باشگاه خبرنگاران", "باشگاه خبرنگاران جوان"),
        ("صداوسیما", "خبرگزاری صداوسیما"),
        ("میزان", "خبرگزاری میزان"),
        ("دانشجو", "خبرگزاری دانشجو"),
        ("روابط عمومی", "روابط عمومی"),
    ]
    for key, title in agencies:
        if key in news_text:
            return title
    return ""


def check_shadowban_words(text: str) -> list:
    hits = []
    if not text:
        return hits
    for word, alt in SENSITIVE_WORDS.items():
        if word in text:
            hits.append((word, alt))
    return hits


def spawn_bg_task(coro):
    task = asyncio.create_task(coro)
    BG_TASKS.add(task)
    task.add_done_callback(BG_TASKS.discard)
    return task


# ==================== شناسایی فایل‌های مخزن (قاب‌ها، لوگو و موزیک‌ها) ====================
def find_repo_reel_frame() -> str:
    for path in ("reel_frame.png", "assets/reel_frame.png", "frame.png"):
        if os.path.exists(path) and os.path.getsize(path) > 1000:
            return path
    return ""


def find_repo_story_frame() -> str:
    for path in (
        "story_frame.png",
        "assets/story_frame.png",
        "story_overlay.png",
        "۰۳_استوری_خبر_فوری_خام.png",
        "assets/۰۳_استوری_خبر_فوری_خام.png",
    ):
        if os.path.exists(path) and os.path.getsize(path) > 1000:
            return path
    return ""


def find_repo_logo() -> str:
    for path in ("logo.png", "assets/logo.png", "quran_gate.png", "assets/quran_gate.png", "brand_logo.png"):
        if os.path.exists(path) and os.path.getsize(path) > 500:
            return path
    for fname in os.listdir("."):
        low = fname.lower()
        if low.endswith(".png") and ("logo" in low or "لوگو" in fname or "دروازه" in fname) and os.path.getsize(fname) > 500:
            return fname
    return ""


def find_repo_audio(mode: str = "news") -> str:
    if mode == "hologram":
        cands = ["hologram.wav", "hologram.mp3", "sounds/hologram.wav", "sounds/hologram.mp3",
                 "daily.wav", "daily.mp3", "news.wav", "news.mp3"]
    elif mode == "incident":
        cands = ["incident.wav", "incident.mp3", "sounds/incident.wav", "sounds/incident.mp3",
                 "siren.wav", "siren.mp3"]
    elif mode == "daily":
        cands = ["daily.wav", "daily.mp3", "sounds/daily.wav", "sounds/daily.mp3",
                 "news.wav", "news.mp3", "hologram.wav", "hologram.mp3"]
    else:
        cands = ["news.wav", "news.mp3", "sounds/news.wav", "sounds/news.mp3",
                 "daily.wav", "daily.mp3"]
    for c in cands:
        if os.path.exists(c) and os.path.getsize(c) > 2000:
            return c
    return ""


# ==================== فونت و تایپوگرافی دقیق فارسی ====================
_FONT_CACHE = {}


def load_font(style: str = "bold", size: int = 40) -> ImageFont.FreeTypeFont:
    key = (style, int(size))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    if style == "display":
        paths = [
            "fonts/Lalezar-Regular.ttf",
            "fonts/Vazirmatn-Bold.ttf",
            "/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    elif style == "regular":
        paths = [
            "fonts/Vazirmatn-Regular.ttf",
            "fonts/Vazirmatn-Bold.ttf",
            "/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    else:
        paths = [
            "fonts/Vazirmatn-Bold.ttf",
            "/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Bold.ttf",
            "fonts/Lalezar-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    font_obj = None
    for p in paths:
        if os.path.exists(p):
            try:
                font_obj = ImageFont.truetype(p, int(size))
                break
            except Exception:
                continue
    if font_obj is None:
        font_obj = ImageFont.load_default()
    _FONT_CACHE[key] = font_obj
    return font_obj


def shape_persian(text: str, is_rtl: bool = True) -> str:
    if not text:
        return ""
    if not is_rtl or HAS_RAQM:
        return text
    try:
        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text


def measure_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, is_rtl: bool = True) -> tuple:
    shaped = shape_persian(text, is_rtl=is_rtl)
    kw = {"direction": "rtl", "language": "fa"} if (HAS_RAQM and is_rtl) else {}
    try:
        bb = draw.textbbox((0, 0), shaped, font=font, **kw)
        return (bb[2] - bb[0], bb[3] - bb[1])
    except Exception:
        bb = draw.textbbox((0, 0), shaped, font=font)
        return (bb[2] - bb[0], bb[3] - bb[1])


def draw_rtl_text(
    draw: ImageDraw.ImageDraw,
    pos: tuple,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill=(255, 255, 255, 255),
    align: str = "right",
    shadow: bool = True,
    shadow_color=(0, 0, 0, 175),
    stroke_width: int = 0,
    stroke_fill=(0, 0, 0, 255),
    is_rtl: bool = True,
):
    if not text:
        return
    shaped = shape_persian(text, is_rtl=is_rtl)
    tw, th = measure_text(draw, text, font, is_rtl=is_rtl)
    x, y = pos
    if align == "center":
        x = int(x - tw / 2)
    elif align == "right":
        x = int(x - tw)
    else:
        x = int(x)
    kw = {"direction": "rtl", "language": "fa"} if (HAS_RAQM and is_rtl) else {}
    if shadow:
        try:
            draw.text((x + 3, y + 3), shaped, font=font, fill=shadow_color, **kw)
        except Exception:
            draw.text((x + 3, y + 3), shaped, font=font, fill=shadow_color)
    try:
        draw.text(
            (x, y), shaped, font=font, fill=fill,
            stroke_width=stroke_width, stroke_fill=stroke_fill, **kw
        )
    except Exception:
        draw.text((x, y), shaped, font=font, fill=fill)


def wrap_rtl_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int, max_lines: int = 4, is_rtl: bool = True) -> list:
    words = (text or "").split()
    if not words:
        return []
    lines = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        tw, _ = measure_text(draw, cand, font, is_rtl=is_rtl)
        if tw <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines:
                break
    if len(lines) < max_lines and cur:
        lines.append(cur)
    return lines[:max_lines]


def draw_centered_block_in_box(
    draw: ImageDraw.ImageDraw,
    box: tuple,
    text: str,
    font_style: str = "bold",
    fill=(255, 255, 255, 255),
    max_size: int = 62,
    min_size: int = 24,
    max_lines: int = 3,
    align: str = "center",
    pad_x: int = 16,
    pad_y: int = 10,
    shadow: bool = True,
    line_spacing: float = 1.28,
    is_rtl: bool = True,
):
    x1, y1, x2, y2 = box
    bw = max(20, (x2 - x1) - 2 * pad_x)
    bh = max(20, (y2 - y1) - 2 * pad_y)
    clean_t = strip_emojis_for_font(text)
    if not clean_t:
        return

    chosen_font = load_font(font_style, min_size)
    chosen_lines = [clean_t]
    for sz in range(max_size, min_size - 1, -2):
        fnt = load_font(font_style, sz)
        lines = wrap_rtl_lines(draw, clean_t, fnt, bw, max_lines=max_lines + 2, is_rtl=is_rtl)
        if len(lines) > max_lines:
            continue
        widths = [measure_text(draw, ln, fnt, is_rtl=is_rtl)[0] for ln in lines]
        if widths and max(widths) > bw:
            continue
        _, lh = measure_text(draw, "آگشیراز", fnt, is_rtl=is_rtl)
        total_h = int(lh * line_spacing * len(lines))
        if total_h <= bh:
            chosen_font = fnt
            chosen_lines = lines
            break
    else:
        chosen_font = load_font(font_style, min_size)
        chosen_lines = wrap_rtl_lines(draw, clean_t, chosen_font, bw, max_lines=max_lines, is_rtl=is_rtl)

    _, lh = measure_text(draw, "آگشیراز", chosen_font, is_rtl=is_rtl)
    step = int(max(lh * line_spacing, lh + 6))
    total_h = step * len(chosen_lines)
    start_y = int(y1 + pad_y + max(0, (bh - total_h) // 2))
    for i, ln in enumerate(chosen_lines):
        ly = start_y + i * step
        if align == "center":
            lx = (x1 + x2) // 2
        elif align == "right":
            lx = x2 - pad_x
        else:
            lx = x1 + pad_x
        draw_rtl_text(draw, (lx, ly), ln, chosen_font, fill=fill, align=align, shadow=shadow, is_rtl=is_rtl)


def draw_quran_gate_fallback(draw: ImageDraw.ImageDraw, x: int, y: int, size: int = 96):
    c = (234, 179, 8, 255)
    draw.rounded_rectangle([(x, y), (x + size, y + int(size * 0.72))], radius=12, outline=c, width=4)
    draw.pieslice([(x + size * 0.25, y + size * 0.25), (x + size * 0.75, y + size * 0.85)], 180, 360, outline=c, width=4)


def fit_cover(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    iw, ih = img.size
    if iw <= 0 or ih <= 0:
        return Image.new("RGB", (target_w, target_h), (18, 22, 32))
    scale = max(target_w / iw, target_h / ih)
    nw, nh = max(target_w, int(iw * scale)), max(target_h, int(ih * scale))
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    x0 = (nw - target_w) // 2
    y0 = (nh - target_h) // 2
    return resized.crop((x0, y0, x0 + target_w, y0 + target_h))


# ==================== ابزارهای FFmpeg و صدا ====================
def run_ffmpeg(cmd: list, timeout: int = 180):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="ignore")[-400:]
        raise RuntimeError(f"FFmpeg error: {err}")


def probe_audio_duration(path: str) -> float:
    if not path or not os.path.exists(path):
        return 0.0
    try:
        out = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", path,
        ], timeout=15).decode().strip()
        return float(out)
    except Exception:
        return 0.0


def probe_video_info(path: str) -> dict:
    try:
        out = subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate,duration",
            "-show_entries", "format=duration",
            "-of", "json", path,
        ], timeout=15).decode()
        data = json.loads(out)
        st = (data.get("streams") or [{}])[0]
        dur = float(st.get("duration") or (data.get("format") or {}).get("duration") or 10.0)
        return {
            "width": int(st.get("width") or 1080),
            "height": int(st.get("height") or 1920),
            "duration": dur,
        }
    except Exception:
        return {"width": 1080, "height": 1920, "duration": 10.0}


def generate_synth_track(out_wav: str, duration: float, mode: str = "news") -> str:
    sr = 44100
    n = int(sr * max(2.0, duration))
    t = np.linspace(0, duration, n, endpoint=False, dtype=np.float32)
    if mode == "incident":
        lfo = 0.5 * (1.0 + np.sin(2 * np.pi * 1.6 * t))
        freq = 540.0 + 260.0 * lfo
        phase = 2 * np.pi * np.cumsum(freq) / sr
        pulse = (np.sin(2 * np.pi * 3.0 * t) > 0).astype(np.float32)
        sig = 0.14 * np.sin(phase) + 0.12 * pulse * np.sin(2 * np.pi * 110.0 * t)
    elif mode == "hologram":
        pad = 0.12 * np.sin(2 * np.pi * 110.0 * t) + 0.08 * np.sin(2 * np.pi * 165.0 * t) + 0.06 * np.sin(2 * np.pi * 220.0 * t)
        beat = 0.15 * np.exp(-((t % 0.5) * 14.0)) * np.sin(2 * np.pi * 65.0 * t)
        sig = pad + beat
    else:
        beat = 0.14 * np.exp(-((t % 0.5) * 16.0)) * np.sin(2 * np.pi * 92.0 * t)
        tick = 0.05 * np.exp(-((t % 0.25) * 45.0)) * np.sin(2 * np.pi * 1200.0 * t)
        pad = 0.09 * np.sin(2 * np.pi * 146.8 * t) + 0.06 * np.sin(2 * np.pi * 220.0 * t)
        sig = beat + tick + pad
    sig = np.clip(sig, -0.9, 0.9)
    pcm = (sig * 32767.0).astype(np.int16)
    stereo = np.column_stack([pcm, pcm]).ravel()
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())
    return out_wav


def get_audio_track(work_dir: str, duration: float, mode: str = "news") -> str:
    repo_aud = find_repo_audio(mode)
    if repo_aud:
        return repo_aud
    return generate_synth_track(os.path.join(work_dir, f"synth_{mode}.wav"), duration, mode=mode)


def pipe_frames_to_mp4(frame_iter, out_mp4: str, audio_path: str, fps: int = 25, w: int = 1080, h: int = 1920, loop_audio: bool = True):
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
        "-i", "-",
    ]
    if loop_audio:
        cmd += ["-stream_loop", "-1"]
    cmd += [
        "-i", audio_path,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
        out_mp4,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        for fr in frame_iter:
            if fr.shape[0] != h or fr.shape[1] != w:
                fr = cv2.resize(fr, (w, h), interpolation=cv2.INTER_LINEAR)
            try:
                proc.stdin.write(fr.tobytes())
            except BrokenPipeError:
                break
        if proc.stdin:
            try:
                proc.stdin.close()
            except Exception:
                pass
            proc.stdin = None
    except Exception:
        proc.kill()
        raise
    _, stderr = proc.communicate(timeout=240)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg encode failed: {stderr.decode('utf-8', errors='ignore')[-350:]}")


# ==================== ارتباط با تلگرام و حافظه تنظیمات پین‌شده ====================
async def tg_api(session: aiohttp.ClientSession, method: str, payload: dict = None, is_form: bool = False):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    try:
        if is_form:
            async with session.post(url, data=payload, timeout=aiohttp.ClientTimeout(total=120)) as resp:
                return await resp.json()
        async with session.post(url, json=payload or {}, timeout=aiohttp.ClientTimeout(total=30)) as resp:
            return await resp.json()
    except Exception as e:
        print(f"TG API error ({method}): {e}")
        return None


async def send_message(session: aiohttp.ClientSession, chat_id: str, text: str, reply_markup: dict = None):
    payload = {"chat_id": chat_id, "text": text[:4090]}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return await tg_api(session, "sendMessage", payload)


async def send_photo_file(session: aiohttp.ClientSession, chat_id: str, photo_path: str, caption: str = "", reply_markup: dict = None):
    form = aiohttp.FormData()
    form.add_field("chat_id", str(chat_id))
    if caption:
        form.add_field("caption", caption[:1020])
    if reply_markup:
        form.add_field("reply_markup", json.dumps(reply_markup, ensure_ascii=False))
    with open(photo_path, "rb") as f:
        form.add_field("photo", f.read(), filename=os.path.basename(photo_path), content_type="image/jpeg")
    return await tg_api(session, "sendPhoto", form, is_form=True)


async def send_video_file(session: aiohttp.ClientSession, chat_id: str, video_path: str, caption: str = "", reply_markup: dict = None):
    form = aiohttp.FormData()
    form.add_field("chat_id", str(chat_id))
    form.add_field("supports_streaming", "true")
    if caption:
        form.add_field("caption", caption[:1020])
    if reply_markup:
        form.add_field("reply_markup", json.dumps(reply_markup, ensure_ascii=False))
    with open(video_path, "rb") as f:
        form.add_field("video", f.read(), filename=os.path.basename(video_path), content_type="video/mp4")
    return await tg_api(session, "sendVideo", form, is_form=True)


async def download_tg_file(session: aiohttp.ClientSession, file_id: str, suffix: str = ".bin") -> str:
    res = await tg_api(session, "getFile", {"file_id": file_id})
    if not res or not res.get("ok"):
        raise RuntimeError("دریافت فایل از تلگرام ناموفق بود.")
    fpath = res["result"]["file_path"]
    dl_url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{fpath}"
    local_p = os.path.join(TMP_ROOT, f"dl_{int(time.time()*1000)}_{random.randint(10,99)}{suffix}")
    async with session.get(dl_url, timeout=aiohttp.ClientTimeout(total=90)) as resp:
        if resp.status != 200:
            raise RuntimeError("دانلود فایل از تلگرام خطا داد.")
        with open(local_p, "wb") as f:
            f.write(await resp.read())
    return local_p


async def load_config_from_pin(session: aiohttp.ClientSession):
    global CONFIG_MSG_ID
    adm = get_primary_admin()
    if not adm:
        return
    res = await tg_api(session, "getChat", {"chat_id": adm})
    if not res or not res.get("ok"):
        return
    pin = (res.get("result") or {}).get("pinned_message")
    if not pin:
        return
    txt = pin.get("text") or ""
    if txt.startswith(CONFIG_PIN_PREFIX):
        CONFIG_MSG_ID = pin.get("message_id")
        try:
            saved = json.loads(txt[len(CONFIG_PIN_PREFIX):].strip())
            if isinstance(saved, dict):
                CONFIG.update(saved)
        except Exception:
            pass


async def save_config_to_pin(session: aiohttp.ClientSession):
    global CONFIG_MSG_ID
    adm = get_primary_admin()
    if not adm:
        return
    payload_txt = CONFIG_PIN_PREFIX + json.dumps(CONFIG, ensure_ascii=False)
    if CONFIG_MSG_ID:
        res = await tg_api(session, "editMessageText", {
            "chat_id": adm, "message_id": CONFIG_MSG_ID, "text": payload_txt,
        })
        if res and res.get("ok"):
            return
    res = await send_message(session, adm, payload_txt)
    if res and res.get("ok"):
        CONFIG_MSG_ID = res["result"]["message_id"]
        await tg_api(session, "pinChatMessage", {
            "chat_id": adm, "message_id": CONFIG_MSG_ID, "disable_notification": True,
        })


# ==================== ارتباط با هوش مصنوعی Gemini ====================
async def call_gemini(session: aiohttp.ClientSession, prompt: str, media_path: str = None, mime_type: str = None, temperature: float = 0.4) -> str:
    keys = _get_gemini_tts_keys()
    if not keys:
        return ""
    parts = [{"text": prompt}]
    if media_path and os.path.exists(media_path) and os.path.getsize(media_path) < 18 * 1024 * 1024:
        with open(media_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        parts.append({"inline_data": {"mime_type": mime_type or "image/jpeg", "data": b64}})

    body = {
        "contents": [{"parts": parts}],
        "generationConfig": {"temperature": temperature},
    }
    models_unique = []
    for m in GEMINI_MODELS:
        if m and m not in models_unique:
            models_unique.append(m)

    for api_key in keys:
        for mdl in models_unique:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={api_key}"
            try:
                async with session.post(url, json=body, timeout=aiohttp.ClientTimeout(total=60)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        cands = data.get("candidates") or []
                        if cands:
                            txt_parts = [p.get("text", "") for p in (cands[0].get("content", {}).get("parts") or []) if p.get("text")]
                            out = "\n".join(txt_parts).strip()
                            if out:
                                return out
                    elif resp.status in (429, 403):
                        break
            except Exception:
                continue
    return ""


async def generate_editorial_caption(session: aiohttp.ClientSession, news_text: str = "", media_path: str = None, mime_type: str = None, force_incident: bool = False) -> str:
    extra = "\nتأکید: این خبر فوری و حادثه‌ای است، حتماً برچسب «⭕ فوری |» بگذار." if force_incident else ""
    full_prompt = f"{EDITORIAL_CAPTION_PROMPT}{extra}\n\nمحتوای خبر:\n{news_text or 'محتوای رسانه‌ای پیوست‌شده را تحلیل کن.'}"
    out = await call_gemini(session, full_prompt, media_path=media_path, mime_type=mime_type, temperature=0.35)
    if out:
        return out.replace("**", "").strip()
    clean_hl = sanitize_display_headline(news_text or "خبر جدید شیراز و استان فارس")[:95]
    return (
        f"⭕ خبر شیراز | {clean_hl}\n\n"
        f"{news_text[:280] if news_text else 'جزئیات این خبر به‌زودی تکمیل می‌شود.'}\n\n"
        "💬 نظر شما درباره این خبر چیست؟ (۱: موافق | ۲: مخالف)\n\n"
        "🔔 پوشش لحظه‌ای اخبار شیراز و استان فارس در استوری‌ها و ریلزها\n"
        "📲 برای پیگیری ادامه خبر فالو کنید: @shirazlastnews\n\n"
        "#شیراز #استان_فارس #خبر_شیراز #اخبار_شیراز #فارس"
    )


async def rewrite_shadowban_safe(session: aiohttp.ClientSession, caption: str) -> str:
    prompt = (
        "کپشن اینستاگرام زیر را با حفظ دقیق ساختار ۶ بخشی و واقعیت خبر، طوری بازنویسی کن که هیچ کلمه حساس "
        "و محدودیت‌زایی برای الگوریتم اینستاگرام (مثل قتل، کشته، خونین، انفجار، بمب، تیراندازی، اسلحه، خودکشی) نداشته باشد "
        "و معادل‌های خبری ایمن و رسمی جایگزین شوند. بدون مارک‌داون و توضیح اضافه:\n\n"
        f"{caption}"
    )
    out = await call_gemini(session, prompt, temperature=0.3)
    if out:
        return out.replace("**", "").strip()
    res = caption
    for w, alt in SENSITIVE_WORDS.items():
        res = res.replace(w, alt.split("/")[0].strip())
    return res


async def extract_short_headline(session: aiohttp.ClientSession, news_text: str, is_incident: bool = False) -> tuple:
    default_badge = "فوری" if is_incident else "خبر شیراز"
    clean_raw = sanitize_display_headline(news_text)
    if not clean_raw:
        return default_badge, "گزارش تصویری جدید از شیراز"
    if not _get_gemini_tts_keys():
        return default_badge, smart_truncate_words(clean_raw, 78)
    prompt = (
        "از خبر زیر فقط یک JSON با دو کلید badge (حداکثر ۲ کلمه مثل فوری، خبر شیراز، ورزشی، مهم، حوادث) "
        "و headline (یک تیتر خبری کوتاه و کامل بین ۵ تا ۱۲ کلمه بدون ایموجی و بدون برش کلمه) برگردان:\n"
        f"{news_text[:900]}"
    )
    raw = await call_gemini(session, prompt, temperature=0.25)
    m = re.search(r"\{.*\}", raw, re.S)
    if m:
        try:
            obj = json.loads(m.group(0))
            b = strip_emojis_for_font(obj.get("badge") or default_badge)[:18] or default_badge
            h = sanitize_display_headline(obj.get("headline") or clean_raw)
            if h:
                return ("فوری" if is_incident else b), smart_truncate_words(h, 88)
        except Exception:
            pass
    return default_badge, smart_truncate_words(clean_raw, 84)


async def diacritize_persian_for_tts(session: aiohttp.ClientSession, text: str) -> str:
    pre = apply_pronunciation_dict(strip_emojis_for_font(text))
    if not pre or not _get_gemini_tts_keys():
        return pre
    out = await call_gemini(session, f"{DIACRITIZE_PROMPT}\n\n{pre}", temperature=0.1)
    if out and len(out) <= len(pre) * 2.5 + 40:
        return apply_pronunciation_dict(out.replace("**", "").strip())
    return pre


# ==================== قلاب دوطبقه کاغذ سوخته (اعتبارسنجی + گرافیک + FFmpeg) ====================
def validate_and_balance_hook(line1: str, line2: str) -> tuple:
    l1 = strip_emojis_for_font(line1).strip(" !؟?،؛")
    l2 = strip_emojis_for_font(line2).strip()
    for cb in HOOK_CLICKBAIT_PHRASES:
        l1 = l1.replace(cb, "").strip()
        l2 = l2.replace(cb, "").strip()
    full_words = (l1 + " " + l2.rstrip("!؟?")).split()
    if len(full_words) >= 4:
        # جلوگیری از شکستن عبارات ترکیبی یا پایان یافتن سطر اول با حرف اضافه
        w1 = l1.split()
        w2 = l2.rstrip("!؟?").split()
        if w1 and w1[-1] in HOOK_FORBIDDEN_END_WORDS and len(w1) > 1:
            w2.insert(0, w1.pop())
        if w2 and w2[0] == "را" and len(w2) > 1:
            w1.append(w2.pop(0))
        if w1 and w2:
            boundary = f"{w1[-1]} {w2[0]}"
            if boundary in HOOK_COMPOUND_PHRASES:
                if len(w1) <= len(w2):
                    w1.append(w2.pop(0))
                elif len(w1) > 1:
                    w2.insert(0, w1.pop())
        l1 = " ".join(w1)
        l2 = " ".join(w2)
    l1 = smart_truncate_words(l1, 26)
    l2 = smart_truncate_words(l2.rstrip("!؟?"), 26)
    if l2 and not l2.endswith(("!", "؟")):
        l2 += "!"
    return l1 or "جزئیات مهم خبری", l2 or "آنچه باید بدانید!"


async def generate_burnt_hook_texts(session: aiohttp.ClientSession, news_text: str, media_path: str = None, mime_type: str = None, variation: bool = False) -> tuple:
    extra = "\nلطفاً یک زاویه و تیتر کاملاً جدید و متفاوت با پیشنهاد قبلی بنویس." if variation else ""
    raw = await call_gemini(
        session,
        f"{BURNT_HOOK_PROMPT}{extra}\n\nمتن/موضوع خبر:\n{news_text or 'ویدیو خبری پیوست‌شده'}",
        media_path=media_path,
        mime_type=mime_type,
        temperature=0.65 if variation else 0.35,
    )
    m = re.search(r"\{.*\}", raw, re.S)
    if m:
        try:
            obj = json.loads(m.group(0))
            return validate_and_balance_hook(obj.get("hook_line1", ""), obj.get("hook_line2", ""))
        except Exception:
            pass
    words = sanitize_display_headline(news_text or "خبر مهم امروز شیراز و فارس").split()[:7]
    mid = max(2, (len(words) + 1) // 2)
    return validate_and_balance_hook(" ".join(words[:mid]), " ".join(words[mid:]))


def _build_torn_paper_strip(strip_w: int, strip_h: int, fill_rgb: tuple, seed: int = 7) -> Image.Image:
    """ساخت نوار کاغذ پاره و سوخته با لبه‌های مضرس، حاشیه سوخته قهوه‌ای-مشکی و مرکز کاملاً تمیز."""
    rng = random.Random(seed)
    pad = 24
    cw, ch = strip_w + pad * 2, strip_h + pad * 2
    pts = []
    step_x = max(12, strip_w // 48)
    step_y = max(10, strip_h // 10)
    # لبه بالا
    for x in range(pad, pad + strip_w + 1, step_x):
        pts.append((x, pad + rng.randint(-7, 7)))
    # لبه راست
    for y in range(pad, pad + strip_h + 1, step_y):
        pts.append((pad + strip_w + rng.randint(-12, 8), y))
    # لبه پایین
    for x in range(pad + strip_w, pad - 1, -step_x):
        pts.append((x, pad + strip_h + rng.randint(-7, 7)))
    # لبه چپ
    for y in range(pad + strip_h, pad - 1, -step_y):
        pts.append((pad + rng.randint(-8, 12), y))

    mask = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)

    # سایه نرم زیر کاغذ
    shadow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    sh_m = mask.filter(ImageFilter.GaussianBlur(10))
    shadow.paste((0, 0, 0, 155), (5, 7), sh_m)

    # بافت اصلی کاغذ
    paper = Image.new("RGBA", (cw, ch), fill_rgb + (255,))
    # ایجاد لبه سوخته قهوه‌ای-ذغالی فقط روی حاشیه بیرونی (مرکز کاملاً تمیز می‌ماند)
    inner_eroded = mask.filter(ImageFilter.MinFilter(15))
    char_ring = Image.fromarray(np.clip(np.array(mask, dtype=np.int16) - np.array(inner_eroded, dtype=np.int16), 0, 255).astype(np.uint8))
    char_ring_blur = char_ring.filter(ImageFilter.GaussianBlur(5))
    char_layer = Image.new("RGBA", (cw, ch), (52, 24, 12, 210))
    paper.paste(char_layer, (0, 0), char_ring_blur)

    # لبه بسیار نازک ذغالی تیره
    outer_eroded = mask.filter(ImageFilter.MinFilter(5))
    edge_ring = Image.fromarray(np.clip(np.array(mask, dtype=np.int16) - np.array(outer_eroded, dtype=np.int16), 0, 255).astype(np.uint8))
    paper.paste((24, 12, 6, 235), (0, 0), edge_ring)

    final_strip = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    final_strip.alpha_composite(shadow)
    paper.putalpha(mask)
    final_strip.alpha_composite(paper)
    return final_strip


def render_burnt_hook_overlay(line1: str, line2: str, w: int = 1080, h: int = 1920, out_png: str = "") -> str:
    """رندر لایه PNG قلاب دوطبقه کاغذ سوخته (نوار کرم بالا روی نوار قرمز پایین با هم‌پوشانی 124px)."""
    sc = w / 1080.0
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    probe_draw = ImageDraw.Draw(canvas)

    font_sz = int(68 * sc)
    fnt = load_font("display", font_sz)
    max_text_w = int(w * 0.80)
    while font_sz > int(34 * sc):
        fnt = load_font("display", font_sz)
        w1, _ = measure_text(probe_draw, line1, fnt)
        w2, _ = measure_text(probe_draw, line2, fnt)
        if max(w1, w2) <= max_text_w:
            break
        font_sz -= 2

    w1, h1 = measure_text(probe_draw, line1, fnt)
    w2, h2 = measure_text(probe_draw, line2, fnt)

    strip_h = int(146 * sc)
    strip1_w = min(int(w * 0.90), max(int(w * 0.56), int(w1 + 120 * sc)))
    strip2_w = min(int(w * 0.90), max(int(w * 0.56), int(w2 + 120 * sc)))

    top_y = int(480 * sc)
    step_y = int(124 * sc)
    bot_y = top_y + step_y

    # ۱. ابتدا نوار قرمز پایین (#C41218) قرار می‌گیرد
    strip2 = _build_torn_paper_strip(strip2_w, strip_h, (196, 18, 24), seed=23)
    s2_x = (w - strip2.width) // 2
    s2_y = bot_y - 24
    canvas.alpha_composite(strip2, (s2_x, s2_y))

    # ۲. سپس نوار کرم بالا (#F8EACA) کمی روی لبه بالایی نوار قرمز می‌افتد
    strip1 = _build_torn_paper_strip(strip1_w, strip_h, (248, 234, 202), seed=11)
    s1_x = (w - strip1.width) // 2
    s1_y = top_y - 24
    canvas.alpha_composite(strip1, (s1_x, s1_y))

    d = ImageDraw.Draw(canvas)
    # متن سطر اول (مشکی ذغالی روی کاغذ کرم)
    draw_rtl_text(
        d, (w // 2, top_y + (strip_h - h1) // 2 - int(8 * sc)),
        line1, fnt, fill=(24, 20, 18, 255), align="center", shadow=False,
    )
    # متن سطر دوم (سفید درخشان روی کاغذ قرمز)
    draw_rtl_text(
        d, (w // 2, bot_y + (strip_h - h2) // 2 - int(4 * sc)),
        line2, fnt, fill=(255, 255, 255, 255), align="center", shadow=True, shadow_color=(0, 0, 0, 160),
    )

    if not out_png:
        out_png = os.path.join(TMP_ROOT, f"burnt_hook_{int(time.time()*1000)}.png")
    canvas.save(out_png, "PNG")
    return out_png


def apply_burnt_hook_to_video_sync(in_mp4: str, line1: str, line2: str, out_mp4: str) -> str:
    info = probe_video_info(in_mp4)
    w, h = info["width"], info["height"]
    hook_png = render_burnt_hook_overlay(line1, line2, w=w, h=h)
    try:
        run_ffmpeg([
            "ffmpeg", "-y",
            "-i", in_mp4,
            "-i", hook_png,
            "-filter_complex", "[0:v][1:v]overlay=0:0:enable='between(t,0,3)'[v]",
            "-map", "[v]", "-map", "0:a?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
            out_mp4,
        ])
    finally:
        if os.path.exists(hook_png):
            os.remove(hook_png)
    return out_mp4


# ==================== صف جمع‌بندی و کارت تایید/ویرایش شیشه‌ای ====================
def add_to_daily_items(headline: str, photo_path: str = None, tag: str = "خبر", exact_lock: bool = False) -> dict:
    clean_hl = sanitize_display_headline(headline)
    if "|" in clean_hl:
        clean_hl = clean_hl.split("|", 1)[1].strip()
    saved_img = None
    if photo_path and os.path.exists(photo_path):
        saved_img = os.path.join(TMP_ROOT, f"daily_{int(time.time())}_{len(DAILY_ITEMS)}_{random.randint(10,99)}.jpg")
        try:
            shutil.copy(photo_path, saved_img)
        except Exception:
            saved_img = None
    item = {
        "id": f"{int(time.time() * 1000) % 1000000}{random.randint(10, 99)}",
        "headline": smart_truncate_words(clean_hl or "خبر جدید شیراز و فارس", 320),
        "photo": saved_img,
        "tag": strip_emojis_for_font(tag) or "خبر شیراز",
        "time": get_tehran_now().strftime("%H:%M"),
        "exact_lock": exact_lock,
    }
    DAILY_ITEMS.append(item)
    if len(DAILY_ITEMS) > 10:
        old = DAILY_ITEMS.pop(0)
        if old.get("photo") and os.path.exists(old["photo"]):
            try:
                os.remove(old["photo"])
            except Exception:
                pass
    return item


def kb_daily_item_inline(item_id: str, approved: bool = False) -> dict:
    if approved:
        return {
            "inline_keyboard": [
                [{"text": "✏️ ویرایش مجدد متن", "callback_data": f"di_edit:{item_id}"}, {"text": "🗑️ حذف از صف", "callback_data": f"di_del:{item_id}"}],
            ]
        }
    return {
        "inline_keyboard": [
            [{"text": "✅ تایید همین متن", "callback_data": f"di_ok:{item_id}"}, {"text": "✏️ اصلاح متن خبر", "callback_data": f"di_edit:{item_id}"}],
            [{"text": "🗑️ حذف این خبر از صف", "callback_data": f"di_del:{item_id}"}],
        ]
    }


def format_daily_item_card(item: dict) -> str:
    idx_num = next((i + 1 for i, it in enumerate(DAILY_ITEMS) if it.get("id") == item.get("id")), len(DAILY_ITEMS))
    hl = item.get("headline", "")
    char_cnt = len(hl)
    word_cnt = len(hl.split())
    status_line = "✅ وضعیت: تایید و قفل‌شده (عیناً نمایش و خوانده می‌شود)" if item.get("exact_lock") else "⏳ وضعیت: در انتظار تایید یا اصلاح شما"
    len_hint = "✅ طول متن عالی برای کادر" if char_cnt <= 95 else "⚠️ متن کمی طولانی است؛ پیشنهاد می‌شود کوتاه‌ترش کنید"
    return (
        f"📌 خبر شماره {to_persian_digits(str(idx_num))} در صف جمع‌بندی\n"
        f"{status_line}\n\n"
        f"📝 متن فعلی:\n«{hl}»\n\n"
        f"🔢 {to_persian_digits(str(char_cnt))} کاراکتر ({to_persian_digits(str(word_cnt))} کلمه) — {len_hint}"
    )


# ==================== موتور صوتی اختصاصی گوینده فارسی (Gemini Multi-Key + ElevenLabs) ====================
async def prepare_viral_daily_editorial(session: aiohttp.ClientSession, items: list) -> dict:
    """آماده‌سازی تیتر نمایشی و متن گفتاری اعراب‌دار با احترام ۱۰۰٪ به متن‌های تایید/قفل‌شده."""
    result_items = []
    for it in items:
        raw_hl = it.get("headline", "").strip()
        if it.get("exact_lock"):
            spoken = await diacritize_persian_for_tts(session, raw_hl)
            result_items.append({
                "display_headline": raw_hl,
                "spoken_text": spoken or raw_hl,
                "tag": it.get("tag", "خبر شیراز"),
            })
        else:
            disp = smart_truncate_words(raw_hl, 98)
            spoken = await diacritize_persian_for_tts(session, disp)
            result_items.append({
                "display_headline": disp,
                "spoken_text": spoken or disp,
                "tag": it.get("tag", "خبر شیراز"),
            })
    return {"items": result_items}


async def _tts_via_elevenlabs(session: aiohttp.ClientSession, text: str, raw_out: str) -> tuple:
    """تولید صدا با ElevenLabs (در صورت ثبت کلید در محیط)."""
    if not ELEVENLABS_API_KEY:
        return False, "no_key"
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVENLABS_VOICE_ID}"
    headers = {
        "xi-api-key": ELEVENLABS_API_KEY,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    body = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": 0.55, "similarity_boost": 0.78},
    }
    try:
        async with session.post(url, headers=headers, json=body, timeout=aiohttp.ClientTimeout(total=45)) as resp:
            if resp.status == 200:
                audio_bytes = await resp.read()
                if len(audio_bytes) > 500:
                    with open(raw_out, "wb") as f:
                        f.write(audio_bytes)
                    return True, ""
            err_txt = (await resp.text())[:220]
            return False, f"HTTP {resp.status}: {err_txt}"
    except Exception as e:
        return False, str(e)


async def _tts_via_gemini_native(session: aiohttp.ClientSession, text: str, raw_wav_out: str, is_female: bool = False) -> tuple:
    """موتور صوتی اختصاصی Gemini TTS با چرخش خودکار بین تمام کلیدهای GEMINI_API_KEY و GEMINI_API_KEY_2."""
    all_keys = _get_gemini_tts_keys()
    if not all_keys:
        return False, "کلید GEMINI_API_KEY ثبت نشده است."

    voice_name = "Kore" if is_female else "Charon"
    styled_prompt = (
        "Read this Persian TV news bulletin segment in a crisp, natural, energetic Iranian news anchor voice. "
        "Pronounce every Persian word and Fars province place name accurately according to the diacritics "
        "(e.g. Mamasani = مَمَسَنی, Beyza = بَیضا, khabar = خَبَر), with confident pacing and zero hesitation:\n"
        f"{text}"
    )
    body = {
        "contents": [{"parts": [{"text": styled_prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
        },
    }

    # اول کلیدهایی که امروز پر نشده‌اند را امتحان می‌کنیم
    active_keys = [k for k in all_keys if k not in _EXHAUSTED_TTS_KEYS] or list(all_keys)
    last_reason = "سهمیه روزانه صدای Gemini TTS روی این کلید پر شده است."

    for api_key in active_keys:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key={api_key}"
        backoffs = [8.0, 18.0]
        for attempt in range(len(backoffs) + 1):
            try:
                async with session.post(url, json=body, timeout=aiohttp.ClientTimeout(total=60)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        cands = data.get("candidates") or []
                        for p in ((cands[0].get("content", {}).get("parts") or []) if cands else []):
                            inline = p.get("inlineData") or p.get("inline_data")
                            if inline and inline.get("data"):
                                raw_bytes = base64.b64decode(inline["data"])
                                if len(raw_bytes) < 400:
                                    continue
                                mime = (inline.get("mimeType") or inline.get("mime_type") or "").lower()
                                if any(x in mime for x in ("wav", "mp3", "mpeg", "ogg")):
                                    with open(raw_wav_out, "wb") as f:
                                        f.write(raw_bytes)
                                    return True, ""
                                sr_m = re.search(r"rate=(\d+)", mime)
                                sr = int(sr_m.group(1)) if sr_m else 24000
                                with wave.open(raw_wav_out, "wb") as wf:
                                    wf.setnchannels(1)
                                    wf.setsampwidth(2)
                                    wf.setframerate(sr)
                                    wf.writeframes(raw_bytes)
                                return True, ""
                        last_reason = "پاسخ صوتی خالی از Gemini دریافت شد."
                        break

                    err_txt = await resp.text()
                    low_err = err_txt.lower()
                    if resp.status == 429:
                        # تشخیص پر شدن سهمیه روزانه (PerDay) در برابر محدودیت دقیقه‌ای (PerMinute)
                        is_daily = any(tok in low_err for tok in ("perday", "per_day", "daily", "generaterequestsperday"))
                        if is_daily:
                            _EXHAUSTED_TTS_KEYS.add(api_key)
                            last_reason = "سهمیه روزانه صدای Gemini TTS روی این کلید پر شده است."
                            break
                        if attempt < len(backoffs):
                            wait_s = backoffs[attempt]
                            rm = re.search(r'retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s', err_txt)
                            if rm:
                                wait_s = min(35.0, float(rm.group(1)) + 1.5)
                            await asyncio.sleep(wait_s)
                            continue
                        last_reason = "محدودیت نرخ درخواست (429) روی کلید Gemini TTS."
                        break
                    elif resp.status == 503 and attempt < len(backoffs):
                        await asyncio.sleep(backoffs[attempt])
                        continue
                    else:
                        last_reason = f"خطای سرور Gemini (کد {resp.status})"
                        break
            except Exception as e:
                last_reason = f"خطای شبکه Gemini: {e}"
                if attempt < 1:
                    await asyncio.sleep(2.5)
    return False, last_reason


async def synthesize_broadcast_tts(
    session: aiohttp.ClientSession,
    raw_text: str,
    out_wav: str,
    work_dir: str,
    already_diacritized: bool = False,
    lock_engine: str = "",
) -> tuple:
    """تولید صدای یکدست رادیویی با قفل کامل روی موتور اختصاصی."""
    diac_text = apply_pronunciation_dict(raw_text) if already_diacritized else await diacritize_persian_for_tts(session, raw_text)
    is_female = CONFIG.get("tts_profile") == "studio_anchor_f"
    raw_in = os.path.join(work_dir, f"tts_src_{int(time.time()*1000)}_{random.randint(10,99)}.wav")
    engine_used = ""
    err_reason = ""

    if (not lock_engine or lock_engine == "ElevenLabs") and ELEVENLABS_API_KEY:
        raw_el = raw_in.replace(".wav", ".mp3")
        ok, err = await _tts_via_elevenlabs(session, diac_text, raw_el)
        if ok:
            raw_in = raw_el
            engine_used = "ElevenLabs"
        else:
            err_reason = err

    if not engine_used and (not lock_engine or lock_engine == "Gemini TTS") and _get_gemini_tts_keys():
        ok, err = await _tts_via_gemini_native(session, diac_text, raw_in, is_female=is_female)
        if ok:
            engine_used = "Gemini TTS"
        else:
            err_reason = err

    # موتور پشتیبان فقط وقتی هیچ کلید اختصاصی (Gemini/ElevenLabs) اصلاً تنظیم نشده باشد
    if not engine_used and not lock_engine and not ELEVENLABS_API_KEY and not _get_gemini_tts_keys():
        if HAS_EDGE_TTS and edge_tts is not None:
            raw_mp3 = raw_in.replace(".wav", ".mp3")
            v_name = "fa-IR-DilaraNeural" if is_female else "fa-IR-FaridNeural"
            try:
                await edge_tts.Communicate(diac_text, voice=v_name, rate="+2%", pitch="+0Hz").save(raw_mp3)
                if os.path.exists(raw_mp3) and os.path.getsize(raw_mp3) > 500:
                    raw_in = raw_mp3
                    engine_used = "Edge TTS"
            except Exception as e:
                err_reason = str(e)

    if not engine_used or not os.path.exists(raw_in):
        return 0.0, "", err_reason

    dsp_chain = (
        "aresample=44100,"
        "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-42dB,"
        "highpass=f=90,"
        "equalizer=f=240:t=q:w=1.2:g=-1.8,"
        "equalizer=f=3200:t=q:w=1.3:g=2.0,"
        "acompressor=threshold=-17dB:ratio=2.4:attack=12:release=130,"
        "loudnorm=I=-15:TP=-1.5:LRA=8"
    )
    try:
        run_ffmpeg([
            "ffmpeg", "-y", "-i", raw_in,
            "-af", dsp_chain,
            "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", out_wav,
        ])
        return probe_audio_duration(out_wav), engine_used, ""
    except Exception as e:
        return 0.0, "", str(e)


def _generate_whoosh_sfx(out_wav: str, dur: float = 0.34):
    """تولید افکت صوتی سینمایی Whoosh (گذر هوای نرم + بیس ملایم) برای لحظه کات اسلایدها."""
    sr = 44100
    n = int(sr * dur)
    t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
    env = np.sin(np.pi * (t / dur)) ** 1.7
    rng = np.random.default_rng(101)
    noise = rng.normal(0.0, 1.0, n).astype(np.float32)
    # فیلتر نرم روی نویز برای حس گذر هوا بدون تیزی
    kernel = np.hanning(36).astype(np.float32)
    kernel /= np.sum(kernel)
    air = np.convolve(noise, kernel, mode="same")
    air /= max(1e-5, float(np.max(np.abs(air))))
    # بیس ملایم سینمایی
    sweep_f = 155.0 - 95.0 * (t / dur)
    sub = np.sin(2 * np.pi * np.cumsum(sweep_f) / sr)
    sig = env * (0.34 * air + 0.24 * sub)
    pcm = (np.clip(sig, -0.9, 0.9) * 32767.0).astype(np.int16)
    stereo = np.column_stack([pcm, pcm]).ravel()
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


async def prepare_hologram_narration_audio(session: aiohttp.ClientSession, items: list, editorial: dict, work_dir: str) -> dict:
    """تولید گویندگی ۲ گوینده متناوب (خبرهای فرد: زن Kore | خبرهای زوج، مقدمه و پایان: مرد Charon) + افکت Whoosh."""
    ed_items = editorial.get("items") or []
    ordinals = ["خَبَرِ اوّل؛", "خَبَرِ دُوُم؛", "خَبَرِ سِوُم؛", "خَبَرِ چَهارُم؛", "خَبَرِ پَنجُم؛", "خَبَرِ شِشُم؛", "خَبَرِ هَفتُم؛", "خَبَرِ هَشتُم؛"]

    # ساختار ۲ گوینده متناوب: مقدمه (مرد)، خبر ۱ (زن)، خبر ۲ (مرد)، خبر ۳ (زن)، ...، پایان (مرد)
    segments = [("intro", "شَصت ثانیِه با مُهِم‌ترین اَخبار!", True, False)]
    for idx, ed in enumerate(ed_items):
        ord_p = ordinals[idx] if idx < len(ordinals) else f"خَبَرِ {idx + 1}؛"
        sp = apply_pronunciation_dict(ed.get("spoken_text") or ed.get("display_headline") or "")
        is_fem = (idx % 2 == 0)  # idx=0 (خبر اول) زن، idx=1 (خبر دوم) مرد، ...
        segments.append((f"خبر {to_persian_digits(str(idx + 1))}", f"{ord_p} {sp}.", False, is_fem))
    segments.append(("outro", "بَرایِ مُهِم‌ترین خَبَرهایِ ایران و شیراز فالو کُنید.", True, False))

    has_dedicated = bool(ELEVENLABS_API_KEY or _get_gemini_tts_keys())
    locked_engine = ""
    seg_wavs = []
    seg_durs = []
    whoosh_wav = os.path.join(work_dir, "whoosh_sfx.wav")
    _generate_whoosh_sfx(whoosh_wav, dur=0.34)

    for k, (seg_label, sc_txt, cacheable, seg_female) in enumerate(segments):
        w_p = os.path.join(work_dir, f"nar_{k:02d}.wav")
        cache_key = None
        dur = 0.0
        eng = ""
        err_msg = ""

        if cacheable:
            eng_hint = locked_engine or ("ElevenLabs" if ELEVENLABS_API_KEY else ("Gemini TTS" if _get_gemini_tts_keys() else "Edge TTS"))
            ck = hashlib.md5(f"dual2|{eng_hint}|{seg_female}|{ELEVENLABS_VOICE_ID}|{sc_txt}".encode("utf-8")).hexdigest()
            cached_p = _TTS_CACHE.get(ck)
            if cached_p and os.path.exists(cached_p) and os.path.getsize(cached_p) > 2000:
                shutil.copy(cached_p, w_p)
                dur = probe_audio_duration(w_p)
                eng = eng_hint
            cache_key = ck

        if dur <= 0.3:
            if k > 0:
                await asyncio.sleep(2.0 if (locked_engine == "Gemini TTS" or (not locked_engine and not ELEVENLABS_API_KEY)) else 0.4)
            prev_prof = CONFIG.get("tts_profile", "studio_baritone")
            CONFIG["tts_profile"] = "studio_anchor_f" if seg_female else "studio_baritone"
            try:
                dur, eng, err_msg = await synthesize_broadcast_tts(
                    session, sc_txt, w_p, work_dir,
                    already_diacritized=True, lock_engine=locked_engine,
                )
            finally:
                CONFIG["tts_profile"] = prev_prof

            if dur > 0.3 and cacheable and cache_key and os.path.exists(w_p):
                cache_file = os.path.join(TMP_ROOT, f"tts_cache_{cache_key}.wav")
                try:
                    shutil.copy(w_p, cache_file)
                    _TTS_CACHE[cache_key] = cache_file
                except Exception:
                    pass

        if dur <= 0.3 or not os.path.exists(w_p):
            if has_dedicated:
                raise RuntimeError(
                    f"تولید صدای اختصاصی روی بخش «{seg_label}» متوقف شد تا ویدیو با صدای تکراری یا بی‌صدا خراب نشود.\n"
                    f"دلیل دقیق: {err_msg or 'سهمیه روزانه صدای Gemini TTS پر شده است.'}\n"
                    "💡 راه‌حل سریع: چند دقیقه بعد دوباره بزنید، یا در Settings > Secrets گیت‌هاب کلیدهای رایگان بیشتر (از پروژه‌های جداگانه) را با کاما داخل GEMINI_API_KEY_2 اضافه کنید."
                )
            sil = os.path.join(work_dir, f"sil_{k:02d}.wav")
            def_d = 2.2 if k == 0 else (2.6 if k == len(segments) - 1 else 3.8)
            run_ffmpeg(["ffmpeg", "-y", "-f", "lavfi", "-t", f"{def_d:.2f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100", sil])
            seg_wavs.append(sil)
            seg_durs.append(def_d)
            continue

        if not locked_engine and eng:
            locked_engine = eng

        padded = os.path.join(work_dir, f"nar_pad_{k:02d}.wav")
        if k == 0:
            target_d = max(2.2, min(3.3, dur + 0.30))
            delay_ms = 100
        elif k == len(segments) - 1:
            target_d = max(2.8, dur + 0.48)
            delay_ms = 120
        else:
            target_d = max(3.4, dur + 0.48)
            delay_ms = 180

        if k > 0:
            # افزودن افکت Whoosh نرم در شروع هر کات اسلاید
            run_ffmpeg([
                "ffmpeg", "-y",
                "-i", w_p, "-i", whoosh_wav,
                "-filter_complex",
                f"[0:a]adelay={delay_ms}|{delay_ms},apad=whole_dur={target_d:.2f}[v];"
                f"[1:a]volume=0.75,apad=whole_dur={target_d:.2f}[sfx];"
                f"[v][sfx]amix=inputs=2:duration=first:dropout_transition=0[out]",
                "-map", "[out]", "-ar", "44100", "-ac", "2", padded,
            ])
        else:
            run_ffmpeg([
                "ffmpeg", "-y", "-i", w_p,
                "-af", f"adelay={delay_ms}|{delay_ms},apad=whole_dur={target_d:.2f}",
                "-ar", "44100", "-ac", "2", padded,
            ])
        seg_wavs.append(padded)
        seg_durs.append(target_d)

    total_sec = sum(seg_durs)
    list_f = os.path.join(work_dir, "nar_list.txt")
    with open(list_f, "w") as f:
        for sw in seg_wavs:
            f.write(f"file '{sw}'\n")
    voice_full = os.path.join(work_dir, "voice_full.wav")
    run_ffmpeg(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_f, "-c", "copy", voice_full])

    # محاسبه پالس موج‌نمای صوتی زنده برای اکولایزر هدر بالا
    pulse_levels = []
    try:
        with wave.open(voice_full, "rb") as wf:
            raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32)
            if wf.getnchannels() == 2:
                raw = raw.reshape(-1, 2).mean(axis=1)
            step = max(1, wf.getframerate() // 25)
            for pos in range(0, len(raw), step):
                chunk = raw[pos:pos + step]
                rms = float(np.sqrt(np.mean(chunk * chunk))) / 9000.0 if len(chunk) else 0.0
                pulse_levels.append(min(1.0, max(0.08, rms)))
    except Exception:
        pulse_levels = []

    bg_music = get_audio_track(work_dir, total_sec + 2.0, mode="hologram")
    mixed_wav = os.path.join(work_dir, "holo_mixed.wav")
    run_ffmpeg([
        "ffmpeg", "-y",
        "-i", voice_full,
        "-stream_loop", "-1", "-i", bg_music,
        "-filter_complex", "[0:a]volume=1.85[v];[1:a]volume=0.20[m];[v][m]amix=inputs=2:duration=first:dropout_transition=1,alimiter=limit=0.95[out]",
        "-map", "[out]", "-ar", "44100", "-ac", "2", "-t", f"{total_sec:.2f}", mixed_wav,
    ])
    return {
        "audio_path": mixed_wav,
        "durs": seg_durs,
        "loop_audio": False,
        "narrated": True,
        "engine": f"{locked_engine or 'Gemini TTS'} (۲ گوینده)",
        "pulses": pulse_levels,
    }


# ==================== ۱. کارت استوری (۹:۱۶) و کارت پست/کاور گرید (۴:۵) ====================
def render_news_card_sync(photo_path: str, badge: str, headline: str, source_name: str = "", fmt: str = "story", theme_key: str = "navy") -> str:
    th = THEMES.get(theme_key, THEMES["navy"])
    w, h = (1080, 1920) if fmt == "story" else (1080, 1350)
    jnow = jdatetime.datetime.fromgregorian(datetime=get_tehran_now())
    date_str = to_persian_digits(f"{JALALI_WEEKDAYS[jnow.weekday()]} {jnow.day} {JALALI_MONTHS[jnow.month]} {jnow.year}")

    story_frame_p = find_repo_story_frame() if fmt == "story" else ""
    if story_frame_p:
        base = Image.new("RGBA", (w, h), th["bg"] + (255,))
        photo_box = (54, 210, w - 54, 1130)
        if photo_path and os.path.exists(photo_path):
            pimg = fit_cover(Image.open(photo_path).convert("RGB"), photo_box[2] - photo_box[0], photo_box[3] - photo_box[1]).convert("RGBA")
            base.paste(pimg, (photo_box[0], photo_box[1]))
        frame_img = Image.open(story_frame_p).convert("RGBA").resize((w, h), Image.Resampling.LANCZOS)
        base.alpha_composite(frame_img)
        d = ImageDraw.Draw(base)
        draw_centered_block_in_box(
            d, (80, 1215, w - 80, 1650), headline, "display",
            (20, 24, 34, 255), max_size=64, min_size=32, max_lines=4, align="right", shadow=False,
        )
        draw_rtl_text(d, (w - 86, 1710), badge or "خبر شیراز", load_font("bold", 34), (255, 255, 255, 255), align="right", shadow=False)
        footer_txt = f"منبع: {source_name}  |  {date_str}" if source_name else date_str
        draw_rtl_text(d, (86, 1715), footer_txt, load_font("regular", 28), (220, 226, 236, 235), align="left", shadow=False)
        out_p = os.path.join(TMP_ROOT, f"card_{fmt}_{int(time.time()*1000)}.jpg")
        base.convert("RGB").save(out_p, "JPEG", quality=93)
        return out_p

    canvas = Image.new("RGBA", (w, h), th["bg"] + (255,))
    if photo_path and os.path.exists(photo_path):
        bg_photo = fit_cover(Image.open(photo_path).convert("RGB"), w, h).convert("RGBA")
        canvas.alpha_composite(bg_photo)

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for y in range(280):
        od.line([(0, y), (w, y)], fill=th["bg"] + (int(220 * (1.0 - y / 280.0)),))
    grad_start = int(h * 0.45)
    for y in range(grad_start, h):
        r = (y - grad_start) / (h - grad_start)
        od.line([(0, y), (w, y)], fill=th["bg"] + (int(248 * (r ** 1.15)),))
    canvas.alpha_composite(ov)

    d = ImageDraw.Draw(canvas)
    logo_p = find_repo_logo()
    if logo_p:
        try:
            lg = Image.open(logo_p).convert("RGBA")
            lg.thumbnail((130, 95), Image.Resampling.LANCZOS)
            canvas.alpha_composite(lg, (54, 62))
        except Exception:
            draw_quran_gate_fallback(d, 54, 62, 84)
    else:
        draw_quran_gate_fallback(d, 54, 62, 84)

    draw_rtl_text(d, (w - 56, 78), BRAND_TITLE_FA, load_font("bold", 38), (255, 255, 255, 255), align="right")
    draw_rtl_text(d, (w - 56, 130), date_str, load_font("regular", 28), th["subtext"] + (235,), align="right", shadow=False)

    badge_y = int(h * 0.57) if fmt == "story" else int(h * 0.52)
    b_txt = badge or "خبر شیراز"
    bw, _ = measure_text(d, b_txt, load_font("bold", 36))
    bx1 = w - 64 - max(220, bw + 64)
    d.rounded_rectangle([(bx1, badge_y), (w - 64, badge_y + 68)], radius=16, fill=th["badge_bg"] + (255,))
    draw_rtl_text(d, ((bx1 + w - 64) // 2, badge_y + 12), b_txt, load_font("bold", 36), th["badge_text"] + (255,), align="center", shadow=False)

    title_top = badge_y + 92
    title_bot = h - 180
    d.rectangle([(w - 76, title_top + 10), (w - 64, title_bot - 10)], fill=th["accent"] + (255,))
    draw_centered_block_in_box(
        d, (60, title_top, w - 92, title_bot), headline, "display",
        th["text"] + (255,), max_size=74 if fmt == "story" else 64, min_size=34, max_lines=4, align="right",
    )

    d.line([(60, h - 125), (w - 60, h - 125)], fill=(255, 255, 255, 65), width=2)
    draw_rtl_text(d, (64, h - 98), BRAND_HANDLE, load_font("bold", 34), th["accent"] + (255,), align="left", shadow=False, is_rtl=False)
    if source_name:
        draw_rtl_text(d, (w - 64, h - 96), f"منبع: {source_name}", load_font("regular", 28), th["subtext"] + (230,), align="right", shadow=False)

    out_p = os.path.join(TMP_ROOT, f"card_{fmt}_{int(time.time()*1000)}.jpg")
    canvas.convert("RGB").save(out_p, "JPEG", quality=93)
    return out_p


# ==================== ۲. ریلز جمع‌بندی ۶ سبکی (فرمت نهایی هولوگرام + ۲ گوینده + هایلایت قرمز) ====================
def _draw_highlighted_headline_in_box(draw: ImageDraw.ImageDraw, box: tuple, headline: str):
    """رسم تیتر چندخطی راست‌چین با هایلایت کادر قرمز روی ۲ کلمه کلیدی اول (دقیقاً مطابق قالب برودکست)."""
    x1, y1, x2, y2 = box
    bw = x2 - x1
    bh = y2 - y1
    clean_t = strip_emojis_for_font(headline)
    if not clean_t:
        return
    words = clean_t.split()
    hl_count = 2 if len(words) >= 4 else (1 if len(words) >= 2 else 0)

    chosen_font = load_font("display", 34)
    chosen_lines = [words]
    for sz in range(58, 30, -2):
        fnt = load_font("display", sz)
        lines = []
        cur = []
        cur_w = 0
        space_w, _ = measure_text(draw, " ", fnt)
        for idx, w_tok in enumerate(words):
            tw, _ = measure_text(draw, w_tok, fnt)
            extra = 16 if idx < hl_count else 0
            add_w = (space_w if cur else 0) + tw + extra
            if cur and cur_w + add_w > bw:
                lines.append(cur)
                cur = [(idx, w_tok, tw)]
                cur_w = tw + extra
            else:
                cur.append((idx, w_tok, tw))
                cur_w += add_w
        if cur:
            lines.append(cur)
        _, lh = measure_text(draw, "آگشیراز", fnt)
        step = int(lh * 1.38)
        if len(lines) <= 4 and step * len(lines) <= bh:
            chosen_font = fnt
            chosen_lines = lines
            break

    _, lh = measure_text(draw, "آگشیراز", chosen_font)
    step = int(lh * 1.38)
    total_h = step * len(chosen_lines)
    start_y = int(y1 + max(0, (bh - total_h) // 2))
    space_w, _ = measure_text(draw, " ", chosen_font)

    for li, ln_tokens in enumerate(chosen_lines):
        ly = start_y + li * step
        cx = x2
        for idx, w_tok, tw in ln_tokens:
            is_hl = idx < hl_count
            if is_hl:
                pad_h = 8
                box_x2 = cx
                box_x1 = cx - tw - pad_h * 2
                draw.rounded_rectangle(
                    [(box_x1, ly - 4), (box_x2, ly + lh + 10)],
                    radius=10, fill=(214, 24, 34, 255),
                )
                draw_rtl_text(
                    draw, (cx - pad_h, ly), w_tok, chosen_font,
                    fill=(255, 255, 255, 255), align="right", shadow=False,
                )
                cx = box_x1 - space_w
            else:
                draw_rtl_text(
                    draw, (cx, ly), w_tok, chosen_font,
                    fill=(255, 255, 255, 255), align="right", shadow=True,
                )
                cx -= (tw + space_w)


def build_daily_summary_reel_sync(items: list, style_key: str = "broadcast", narration: dict = None, editorial: dict = None) -> str:
    w, h, fps = 1080, 1920, 25
    work_dir = tempfile.mkdtemp(dir=TMP_ROOT)
    selected = items[:8]
    ed_items = (editorial or {}).get("items") or []
    n_news = len(selected)
    pulses = (narration or {}).get("pulses") or []

    gw, gh = 135, 240
    gy_grid, gx_grid = np.mgrid[0:gh, 0:gw].astype(np.float32)
    gx_norm, gy_norm = gx_grid / gw, gy_grid / gh

    def make_dark_gradient_bg(t_sec: float, tint_rgb=(196, 22, 34), cyan_mode: bool = False):
        c1x = 0.25 + 0.18 * math.sin(t_sec * 0.65)
        c1y = 0.28 + 0.14 * math.cos(t_sec * 0.50)
        c2x = 0.78 + 0.16 * math.cos(t_sec * 0.55)
        c2y = 0.76 + 0.12 * math.sin(t_sec * 0.70)
        d1 = np.exp(-((gx_norm - c1x) ** 2 + ((gy_norm - c1y) * 1.45) ** 2) / 0.18)
        d2 = np.exp(-((gx_norm - c2x) ** 2 + ((gy_norm - c2y) * 1.45) ** 2) / 0.22)
        if cyan_mode:
            r = np.clip(12.0 + d1 * 34.0 + d2 * 22.0, 0, 255)
            g = np.clip(18.0 + d1 * 76.0 + d2 * 44.0, 0, 255)
            b = np.clip(32.0 + d1 * 110.0 + d2 * 82.0, 0, 255)
        else:
            r = np.clip(13.0 + d1 * (tint_rgb[0] * 0.42) + d2 * 22.0, 0, 255)
            g = np.clip(16.0 + d1 * (tint_rgb[1] * 0.42) + d2 * 38.0, 0, 255)
            b = np.clip(23.0 + d1 * (tint_rgb[2] * 0.42) + d2 * 68.0, 0, 255)
        small = np.stack([r, g, b], axis=-1).astype(np.uint8)
        return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)

    def apply_glass_box(bg_rgb: np.ndarray, box: tuple, radius: int = 34, tint=(14, 17, 25), alpha: float = 0.62) -> Image.Image:
        x1, y1, x2, y2 = max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3])
        bw, bh = x2 - x1, y2 - y1
        if bw < 20 or bh < 20:
            return Image.fromarray(bg_rgb).convert("RGBA")
        crop = bg_rgb[y1:y2, x1:x2]
        small = cv2.resize(crop, (max(8, bw // 4), max(8, bh // 4)), interpolation=cv2.INTER_LINEAR)
        frosted = cv2.resize(cv2.GaussianBlur(small, (21, 21), 0), (bw, bh), interpolation=cv2.INTER_LINEAR)
        glass = cv2.addWeighted(frosted, 1.0 - alpha, np.full_like(frosted, tint, dtype=np.uint8), alpha, 0)
        out = bg_rgb.copy()
        mask_pil = Image.new("L", (bw, bh), 0)
        ImageDraw.Draw(mask_pil).rounded_rectangle([(0, 0), (bw - 1, bh - 1)], radius=radius, fill=255)
        mask_arr = (np.array(mask_pil, dtype=np.float32) / 255.0)[:, :, None]
        out[y1:y2, x1:x2] = (glass * mask_arr + out[y1:y2, x1:x2] * (1.0 - mask_arr)).astype(np.uint8)
        return Image.fromarray(out).convert("RGBA")

    def draw_broadcast_wipe(frame_rgba: Image.Image, mode: str, progress: float, stripe_rgb=(204, 18, 28)):
        d = ImageDraw.Draw(frame_rgba)
        slant, stripe_w = 260, 88
        charcoal = (18, 20, 25, 255)
        stripe_c = stripe_rgb + (255,)
        if mode == "in":
            lead_x = int(1380 - 1500 * (progress ** 1.35))
            d.polygon([(lead_x, 0), (lead_x + stripe_w, 0), (lead_x + stripe_w - slant, h), (lead_x - slant, h)], fill=stripe_c)
            d.polygon([(lead_x + stripe_w, 0), (w + 400, 0), (w + 400, h), (lead_x + stripe_w - slant, h)], fill=charcoal)
        else:
            trail_x = int(1460 - 1540 * (progress ** 0.78))
            d.polygon([(-400, 0), (trail_x - stripe_w, 0), (trail_x - stripe_w - slant, h), (-400, h)], fill=charcoal)
            d.polygon([(trail_x - stripe_w, 0), (trail_x, 0), (trail_x - slant, h), (trail_x - stripe_w - slant, h)], fill=stripe_c)

    # ذرات بوکه رنگی معلق (فیروزه‌ای، طلایی، قرمز و سفید) برای سبک ۶
    rng_p = random.Random(42)
    bokeh_palette = [(56, 224, 255, 135), (250, 204, 21, 145), (235, 55, 65, 130), (240, 245, 255, 110)]
    particles = [
        (rng_p.randint(20, w - 20), rng_p.randint(20, h - 20), rng_p.uniform(22, 62), rng_p.randint(4, 10), bokeh_palette[i % 4])
        for i in range(44)
    ]

    def draw_holo_particles(frame_rgba: Image.Image, t_sec: float):
        d = ImageDraw.Draw(frame_rgba)
        for px, py, spd, rad, col in particles:
            ny = int((py - t_sec * spd) % h)
            nx = int((px + 20 * math.sin(t_sec * 1.3 + py * 0.02)) % w)
            d.ellipse([(nx - rad, ny - rad), (nx + rad, ny + rad)], fill=col)

    vignette = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vignette)
    for y in range(340):
        vd.line([(0, y), (w, y)], fill=(10, 12, 18, int(215 * (1.0 - y / 340.0))))
    for y in range(960, h):
        r = (y - 960) / (h - 960)
        vd.line([(0, y), (w, y)], fill=(10, 12, 18, int(244 * (r ** 1.25))))

    logo_img = None
    logo_path = find_repo_logo()
    if logo_path:
        try:
            logo_img = Image.open(logo_path).convert("RGBA")
        except Exception:
            logo_img = None

    jnow = jdatetime.datetime.fromgregorian(datetime=get_tehran_now())
    date_str = to_persian_digits(f"{JALALI_WEEKDAYS[jnow.weekday()]} {jnow.day} {JALALI_MONTHS[jnow.month]} {jnow.year}")
    clock_str = to_persian_digits(get_tehran_now().strftime("%H:%M"))

    if narration and narration.get("durs") and len(narration["durs"]) == n_news + 2:
        intro_dur = float(narration["durs"][0])
        slide_durs = [float(x) for x in narration["durs"][1:-1]]
        outro_dur = float(narration["durs"][-1])
    else:
        default_slide_d = 3.5 if style_key == "kinetic" else 4.6
        intro_dur = 2.4
        slide_durs = [default_slide_d] * n_news
        outro_dur = 2.6

    # --- مقدمه («گزارش صوتی و تصویری» + «۶۰ ثانیه با مهم‌ترین اخبار») ---
    intro_box = (66, 610, w - 66, 1270)
    intro_ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    idraw = ImageDraw.Draw(intro_ov)
    accent_main = (56, 224, 255) if style_key == "hologram" else (204, 18, 28)
    idraw.rounded_rectangle(intro_box, radius=36, outline=accent_main + (155,), width=3)
    idraw.rectangle([(w - 92, 665), (w - 80, 1215)], fill=accent_main + (255,))
    if logo_img:
        lg = logo_img.copy()
        lg.thumbnail((170, 130), Image.Resampling.LANCZOS)
        intro_ov.alpha_composite(lg, ((w - lg.width) // 2, 360))
    else:
        draw_quran_gate_fallback(idraw, (w - 130) // 2, 360, 130)
    idraw.polygon([(310, 566), (790, 566), (762, 636), (282, 636)], fill=(204, 18, 28, 255))
    draw_rtl_text(idraw, (536, 578), "گزارش صوتی و تصویری", load_font("bold", 38), (255, 255, 255, 255), align="center", shadow=False)
    draw_rtl_text(idraw, (w // 2, 718), "۶۰ ثانیه با مهم‌ترین اخبار", load_font("display", 86), (255, 255, 255, 255), align="center")
    draw_rtl_text(idraw, (w // 2, 875), date_str, load_font("bold", 40), (210, 218, 232, 255), align="center", shadow=False)
    idraw.line([(210, 965), (w - 210, 965)], fill=(255, 255, 255, 55), width=2)
    draw_rtl_text(idraw, (w // 2, 1015), "مرور سریع مهم‌ترین اخبار ایران و شیراز", load_font("bold", 36), (242, 200, 68, 255), align="center", shadow=False)
    draw_rtl_text(idraw, (w // 2, 1140), BRAND_HANDLE, load_font("bold", 36), (205, 212, 224, 255), align="center", shadow=False, is_rtl=False)

    # --- اسلایدهای خبرها ---
    news_slides = []
    card_box_base = (52, 1225, w - 52, 1655)
    cb_w = card_box_base[2] - card_box_base[0]
    cb_h = card_box_base[3] - card_box_base[1]
    holo_border_cycle = [(56, 224, 255), (250, 204, 21), (225, 38, 48)]

    for idx, item in enumerate(selected, start=1):
        disp_hl = (ed_items[idx - 1].get("display_headline") if idx - 1 < len(ed_items) else item["headline"]) or item["headline"]
        photo_p = item.get("photo")
        photo_arr = None
        photo_pil = None
        photo_blur_arr = None
        if photo_p and os.path.exists(photo_p):
            photo_pil = Image.open(photo_p).convert("RGB")
            photo_arr = np.array(fit_cover(photo_pil, 1220, 2168), dtype=np.uint8)
            blur_bg = fit_cover(photo_pil, 270, 480).filter(ImageFilter.GaussianBlur(14))
            photo_blur_arr = cv2.resize(np.array(blur_bg, dtype=np.uint8), (1220, 2168), interpolation=cv2.INTER_LINEAR)

        tag_txt = strip_emojis_for_font(item.get("tag", "خبر شیراز")) or "خبر شیراز"
        border_c = holo_border_cycle[(idx - 1) % 3] if style_key == "hologram" else (
            (214, 22, 34) if ("فوری" in tag_txt or "حادثه" in tag_txt) else (204, 18, 28)
        )

        # کارت استاندارد برای سایر سبک‌ها
        card_content = Image.new("RGBA", (cb_w, cb_h), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card_content)
        cd.rounded_rectangle([(0, 0), (cb_w - 1, cb_h - 1)], radius=34, outline=border_c + (155,), width=3)
        cd.rounded_rectangle([(cb_w - 28, 34), (cb_w - 14, cb_h - 34)], radius=7, fill=border_c + (255,))
        cd.polygon([(cb_w - 310, 26), (cb_w - 46, 26), (cb_w - 46, 82), (cb_w - 332, 82)], fill=(204, 18, 28, 255))
        draw_centered_block_in_box(
            cd, (cb_w - 312, 30, cb_w - 50, 78), tag_txt, "bold", (255, 255, 255, 255),
            max_size=30, min_size=20, max_lines=1, align="center", pad_x=10, pad_y=2
        )
        t_lbl = to_persian_digits(item.get("time", clock_str))
        draw_rtl_text(cd, (36, 40), f"ساعت {t_lbl}", load_font("regular", 26), (195, 205, 220, 220), align="left", shadow=False)
        draw_centered_block_in_box(
            cd, (34, 98, cb_w - 50, cb_h - 28), disp_hl, "display", (255, 255, 255, 255),
            max_size=60, min_size=30, max_lines=3, align="right", pad_x=12, pad_y=6, shadow=True,
        )

        # کارت مرکزی یکپارچه سبک ۶ (عکس بالا + برچسب قرمز راست + نشان خبر ۰۱ چپ + تیتر با هایلایت قرمز)
        holo_card = None
        holo_box = (52, 240, w - 52, 1630)
        if style_key == "hologram":
            hw = holo_box[2] - holo_box[0]
            hh = holo_box[3] - holo_box[1]
            hc = Image.new("RGBA", (hw, hh), (14, 18, 28, 232))
            hcd = ImageDraw.Draw(hc)
            img_box = (24, 24, hw - 24, 835)
            if photo_pil is not None:
                p_fit = fit_cover(photo_pil, img_box[2] - img_box[0], img_box[3] - img_box[1]).convert("RGBA")
                m_img = Image.new("L", (img_box[2] - img_box[0], img_box[3] - img_box[1]), 0)
                ImageDraw.Draw(m_img).rounded_rectangle([(0, 0), (img_box[2] - img_box[0] - 1, img_box[3] - img_box[1] - 1)], radius=26, fill=255)
                hc.paste(p_fit, (img_box[0], img_box[1]), m_img)
            else:
                draw_rtl_text(hcd, (hw // 2, 390), BRAND_TITLE_FA, load_font("display", 72), border_c + (235,), align="center")

            # برچسب قرمز دسته خبر (راست) و نشان شماره خبر (چپ)
            hcd.rounded_rectangle([(hw - 355, 868), (hw - 32, 926)], radius=14, fill=(214, 24, 34, 255))
            draw_centered_block_in_box(
                hcd, (hw - 350, 870, hw - 37, 924), tag_txt, "bold", (255, 255, 255, 255),
                max_size=28, min_size=18, max_lines=1, align="center", pad_x=8, pad_y=2, shadow=False,
            )
            num_badge = to_persian_digits(f"خبر {idx:02d}")
            hcd.rounded_rectangle([(32, 868), (225, 926)], radius=14, fill=(22, 28, 42, 245), outline=border_c + (210,), width=2)
            draw_rtl_text(hcd, (128, 880), num_badge, load_font("bold", 28), (235, 242, 252, 255), align="center", shadow=False)

            # تیتر با هایلایت قرمز کلمات کلیدی
            _draw_highlighted_headline_in_box(hcd, (38, 955, hw - 38, hh - 34), disp_hl)

            # کادر نئونی رنگی دور کارت مرکزی
            hcd.rounded_rectangle([(2, 2), (hw - 3, hh - 3)], radius=36, outline=border_c + (245,), width=5)
            holo_card = hc

        # هدر ثابت بالا
        hud_top = Image.new("RGBA", (w, 230), (0, 0, 0, 0))
        hd = ImageDraw.Draw(hud_top)
        if logo_img:
            lg = logo_img.copy()
            lg.thumbnail((96, 72), Image.Resampling.LANCZOS)
            hud_top.alpha_composite(lg, (52, 102))
        else:
            draw_quran_gate_fallback(hd, 52, 102, 72)
        draw_rtl_text(hd, (162, 126), BRAND_HANDLE, load_font("bold", 28), (242, 246, 252, 235), align="left", shadow=True, is_rtl=False)

        cnt_str = to_persian_digits(f"{idx:02d} / {n_news:02d}")
        hd.rounded_rectangle([(w - 260, 104), (w - 48, 172)], radius=34, fill=(16, 18, 24, 215), outline=border_c + (185,), width=2)
        hd.ellipse([(w - 92, 126), (w - 68, 150)], fill=(220, 28, 38, 255))
        draw_rtl_text(hd, (w - 175, 118), cnt_str, load_font("bold", 34), (255, 255, 255, 255), align="center", shadow=False, is_rtl=False)

        if style_key == "live":
            hd.rounded_rectangle([(w // 2 - 110, 108), (w // 2 + 110, 172)], radius=14, fill=(214, 18, 28, 240))
            draw_rtl_text(hd, (w // 2, 120), f"● LIVE  {clock_str}", load_font("bold", 30), (255, 255, 255, 255), align="center", shadow=False, is_rtl=False)

        news_slides.append({
            "headline": disp_hl,
            "tag": tag_txt,
            "photo_arr": photo_arr,
            "photo_blur_arr": photo_blur_arr,
            "photo_pil": photo_pil,
            "holo_card": holo_card,
            "accent": border_c,
            "card_content": card_content,
            "hud_top": hud_top,
            "dur": slide_durs[idx - 1],
        })

    # --- پایان تعاملی (سؤال کامنت + دکمه انیمیشنی فالو کنید + -> دنبال شد) ---
    outro_box = (66, 610, w - 66, 1290)
    outro_base = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(outro_base)
    od.rounded_rectangle(outro_box, radius=36, outline=(250, 204, 21, 165) if style_key == "hologram" else accent_main + (145,), width=3)
    if logo_img:
        lg = logo_img.copy()
        lg.thumbnail((150, 115), Image.Resampling.LANCZOS)
        outro_base.alpha_composite(lg, ((w - lg.width) // 2, 435))
    else:
        draw_quran_gate_fallback(od, (w - 120) // 2, 435, 115)

    # باکس سؤال کامنت‌گیر بالای اسلاید پایان
    od.rounded_rectangle([(104, 650), (w - 104, 785)], radius=20, fill=(255, 255, 255, 18), outline=(250, 204, 21, 145), width=2)
    draw_rtl_text(od, (w // 2, 672), "نظر شما در کامنت‌ها:", load_font("bold", 30), (250, 204, 21, 255), align="center", shadow=False)
    draw_rtl_text(od, (w // 2, 720), "کدوم خبر امروز مهم‌تر بود؟ شماره‌شو کامنت کن!", load_font("bold", 34), (255, 255, 255, 255), align="center", shadow=False)

    draw_rtl_text(od, (w // 2, 835), BRAND_TITLE_FA, load_font("display", 82), (255, 255, 255, 255), align="center")
    draw_rtl_text(od, (w // 2, 960), "برای پیگیری مهم‌ترین خبرهای ایران و شیراز فالو کنید", load_font("bold", 34), (210, 218, 232, 255), align="center", shadow=False)

    total_sec = intro_dur + sum(s["dur"] for s in news_slides) + outro_dur
    if narration and narration.get("audio_path") and os.path.exists(narration["audio_path"]):
        audio_path = narration["audio_path"]
        loop_audio = bool(narration.get("loop_audio", False))
    else:
        audio_path = get_audio_track(work_dir, total_sec + 1.0, mode="hologram" if style_key == "hologram" else "daily")
        loop_audio = True

    out_mp4 = os.path.join(TMP_ROOT, f"daily_{style_key}_{int(time.time()*1000)}.mp4")

    def draw_progress_bars(frame_rgba: Image.Image, current_idx: int, frac: float):
        pd = ImageDraw.Draw(frame_rgba)
        margin_x, gap, bar_y, bar_h = 46, 12, 58, 9
        seg_w = (w - margin_x * 2 - gap * (n_news - 1)) / max(1, n_news)
        active_col = (56, 224, 255, 255) if style_key == "hologram" else (220, 28, 38, 255)
        for s in range(n_news):
            sx1 = int(margin_x + s * (seg_w + gap))
            sx2 = int(sx1 + seg_w)
            pd.rounded_rectangle([(sx1, bar_y), (sx2, bar_y + bar_h)], radius=5, fill=(255, 255, 255, 72))
            if s < current_idx:
                pd.rounded_rectangle([(sx1, bar_y), (sx2, bar_y + bar_h)], radius=5, fill=(255, 255, 255, 238))
            elif s == current_idx:
                fw = max(10, int(seg_w * max(0.0, min(1.0, frac))))
                pd.rounded_rectangle([(sx1, bar_y), (sx1 + fw, bar_y + bar_h)], radius=5, fill=active_col)

    def draw_header_equalizer(frame_rgba: Image.Image, f_idx: int, t_sec: float):
        """موج‌نمای زنده صوتی در هدر بالا هماهنگ با صدای گوینده."""
        ed = ImageDraw.Draw(frame_rgba)
        lvl = pulses[f_idx] if f_idx < len(pulses) else (0.35 + 0.30 * abs(math.sin(t_sec * 9.0)))
        bar_heights = [0.45, 0.85, 1.0, 0.70, 0.95, 0.55, 0.80, 0.40]
        base_x, mid_y = 485, 138
        for bi, mult in enumerate(bar_heights):
            bh = max(8, int(36 * lvl * mult * (0.75 + 0.25 * math.sin(t_sec * 14.0 + bi))))
            bx = base_x + bi * 11
            ed.rounded_rectangle([(bx, mid_y - bh // 2), (bx + 6, mid_y + bh // 2)], radius=3, fill=(240, 246, 255, 225))

    def frame_gen():
        global_t = 0.0
        frame_counter = 0
        wipe_dur = 0.26
        is_holo = style_key == "hologram"
        first_blur = next((s["photo_blur_arr"] for s in news_slides if s["photo_blur_arr"] is not None), None)

        # ۱. مقدمه
        n_intro = max(1, int(intro_dur * fps))
        for i in range(n_intro):
            lt = i / fps
            global_t += 1.0 / fps
            if is_holo and first_blur is not None:
                ah, aw = first_blur.shape[:2]
                z = 1.0 + 0.08 * (lt / max(0.1, intro_dur))
                cw, ch = int(aw / z), int(ah / z)
                bg = cv2.resize(first_blur[(ah - ch) // 2:(ah + ch) // 2, (aw - cw) // 2:(aw + cw) // 2], (w, h))
            else:
                bg = make_dark_gradient_bg(global_t, (204, 18, 28), cyan_mode=is_holo)
            dy = int(70 * ((1.0 - min(1.0, lt / 0.50)) ** 3))
            sbox = (intro_box[0], intro_box[1] + dy, intro_box[2], intro_box[3] + dy)
            frame = apply_glass_box(bg, sbox, radius=36, alpha=0.58)
            frame.alpha_composite(intro_ov, (0, dy))
            if lt > (intro_dur - wipe_dur):
                p = (lt - (intro_dur - wipe_dur)) / wipe_dur
                draw_broadcast_wipe(frame, "in", p, stripe_rgb=(56, 224, 255) if is_holo else (204, 18, 28))
            frame_counter += 1
            yield np.array(frame.convert("RGB"), dtype=np.uint8)

        # ۲. اسلایدهای خبرها
        for s_idx, sl in enumerate(news_slides):
            dur = sl["dur"]
            n_f = max(1, int(dur * fps))
            photo_arr = sl["photo_arr"]
            blur_arr = sl["photo_blur_arr"]

            for i in range(n_f):
                lt = i / fps
                global_t += 1.0 / fps
                frac = lt / max(0.1, dur)

                if is_holo:
                    if blur_arr is not None:
                        ah, aw = blur_arr.shape[:2]
                        z = 1.02 + 0.10 * frac
                        cw, ch = int(aw / z), int(ah / z)
                        bg = cv2.resize(blur_arr[(ah - ch) // 2:(ah + ch) // 2, (aw - cw) // 2:(aw + cw) // 2], (w, h))
                        bg = (bg.astype(np.float32) * 0.62).astype(np.uint8)
                    else:
                        bg = make_dark_gradient_bg(global_t, sl["accent"], cyan_mode=True)
                    frame = Image.fromarray(bg).convert("RGBA")
                    draw_holo_particles(frame, global_t)
                    slide_in = int(55 * ((1.0 - min(1.0, lt / 0.35)) ** 3))
                    frame.alpha_composite(sl["holo_card"], (holo_box[0], holo_box[1] + slide_in))
                    draw_header_equalizer(frame, frame_counter, global_t)

                elif style_key == "split":
                    bg = np.full((h, w, 3), (17, 20, 28), dtype=np.uint8)
                    if sl["photo_pil"] is not None:
                        p_top = fit_cover(sl["photo_pil"], w, 1020)
                        bg[0:1020, 0:w] = np.array(p_top, dtype=np.uint8)
                    frame = Image.fromarray(bg).convert("RGBA")
                    fd = ImageDraw.Draw(frame)
                    fd.rectangle([(0, 1012), (w, 1026)], fill=(204, 18, 28, 255))
                    draw_centered_block_in_box(
                        fd, (64, 1085, w - 64, 1620), sl["headline"], "display",
                        (255, 255, 255, 255), max_size=68, min_size=34, max_lines=4, align="right",
                    )

                elif style_key == "editorial":
                    bg = make_dark_gradient_bg(global_t, (60, 72, 96))
                    frame = Image.fromarray(bg).convert("RGBA")
                    fd = ImageDraw.Draw(frame)
                    if sl["photo_pil"] is not None:
                        pf = fit_cover(sl["photo_pil"], w - 120, 760).convert("RGBA")
                        frame.paste(pf, (60, 290))
                        fd.rectangle([(56, 286), (w - 56, 1054)], outline=(242, 200, 68, 210), width=4)
                    bar_w = int((w - 140) * min(1.0, lt / 0.7))
                    fd.rectangle([(w - 70 - bar_w, 1110), (w - 70, 1122)], fill=(204, 18, 28, 255))
                    draw_centered_block_in_box(
                        fd, (68, 1155, w - 68, 1640), sl["headline"], "display",
                        (255, 255, 255, 255), max_size=66, min_size=32, max_lines=4, align="right",
                    )

                elif style_key == "kinetic":
                    if photo_arr is not None:
                        ah, aw = photo_arr.shape[:2]
                        z = 1.04 + 0.14 * frac
                        cw, ch = int(aw / z), int(ah / z)
                        bg_rgb = cv2.resize(photo_arr[(ah - ch) // 2:(ah + ch) // 2, (aw - cw) // 2:(aw + cw) // 2], (w, h))
                    else:
                        bg_rgb = make_dark_gradient_bg(global_t, (214, 22, 34))
                    frame = Image.fromarray(bg_rgb).convert("RGBA")
                    frame.alpha_composite(vignette)
                    fd = ImageDraw.Draw(frame)
                    fnt_k = load_font("display", 70)
                    klines = wrap_rtl_lines(fd, sl["headline"], fnt_k, w - 160, max_lines=4)
                    sy = 1120 - len(klines) * 48
                    for k_i, kln in enumerate(klines):
                        tw, th_k = measure_text(fd, kln, fnt_k)
                        bx1 = (w - tw) // 2 - 26
                        by1 = sy + k_i * 108
                        bg_b = (204, 18, 28, 235) if k_i == 0 else (12, 14, 20, 225)
                        fd.rounded_rectangle([(bx1, by1 - 10), (bx1 + tw + 52, by1 + th_k + 22)], radius=14, fill=bg_b)
                        draw_rtl_text(fd, (w // 2, by1), kln, fnt_k, (255, 255, 255, 255), align="center", shadow=False)

                else:
                    if photo_arr is not None:
                        ah, aw = photo_arr.shape[:2]
                        z = 1.0 + 0.09 * frac
                        cw, ch = int(aw / z), int(ah / z)
                        bg_rgb = cv2.resize(photo_arr[(ah - ch) // 2:(ah + ch) // 2, (aw - cw) // 2:(aw + cw) // 2], (w, h))
                    else:
                        bg_rgb = make_dark_gradient_bg(global_t, sl["accent"])
                    base_rgba = Image.fromarray(bg_rgb).convert("RGBA")
                    base_rgba.alpha_composite(vignette)
                    card_prog = min(1.0, max(0.0, (lt - 0.12) / 0.55))
                    dy = int(115 * ((1.0 - card_prog) ** 3))
                    cur_box = (card_box_base[0], card_box_base[1] + dy, card_box_base[2], card_box_base[3] + dy)
                    frame = apply_glass_box(np.array(base_rgba.convert("RGB"), dtype=np.uint8), cur_box, radius=34, alpha=0.60)
                    frame.alpha_composite(sl["card_content"], (cur_box[0], cur_box[1]))

                frame.alpha_composite(sl["hud_top"], (0, 0))
                draw_progress_bars(frame, s_idx, frac)

                if style_key in ("live", "split"):
                    td = ImageDraw.Draw(frame)
                    td.rectangle([(0, 1745), (w, 1820)], fill=(185, 16, 26, 240))
                    draw_rtl_text(td, (w // 2, 1762), f"مهم‌ترین اخبار ایران و شیراز  •  {BRAND_HANDLE}", load_font("bold", 30), (255, 255, 255, 255), align="center", shadow=False)
                else:
                    draw_rtl_text(
                        ImageDraw.Draw(frame), (w // 2, 1685 if is_holo else 1785),
                        "گزارش صوتی و تصویری  |  مهم‌ترین اخبار ایران و شیراز",
                        load_font("regular", 28 if is_holo else 26), (225, 232, 244, 225), align="center", shadow=True,
                    )

                if lt < wipe_dur:
                    p = lt / wipe_dur
                    draw_broadcast_wipe(frame, "out", p, stripe_rgb=sl["accent"])
                elif lt > (dur - wipe_dur):
                    p = (lt - (dur - wipe_dur)) / wipe_dur
                    draw_broadcast_wipe(frame, "in", p, stripe_rgb=sl["accent"])

                frame_counter += 1
                yield np.array(frame.convert("RGB"), dtype=np.uint8)

        # ۳. پایان (دکمه قرمز «فالو کنید +» که در نیمه دوم به سبز «دنبال شد» تبدیل می‌شود)
        n_out = max(1, int(outro_dur * fps))
        for i in range(n_out):
            lt = i / fps
            global_t += 1.0 / fps
            bg = make_dark_gradient_bg(global_t, (204, 18, 28), cyan_mode=is_holo)
            frame = apply_glass_box(bg, outro_box, radius=36, alpha=0.58)
            if is_holo:
                draw_holo_particles(frame, global_t)
            frame.alpha_composite(outro_base)

            od_dyn = ImageDraw.Draw(frame)
            od_dyn.rounded_rectangle([(118, 1055), (w - 118, 1180)], radius=24, fill=(14, 18, 28, 235), outline=(255, 255, 255, 65), width=2)
            draw_rtl_text(od_dyn, (165, 1094), BRAND_HANDLE, load_font("bold", 40), (255, 255, 255, 255), align="left", shadow=False, is_rtl=False)

            followed = lt >= (outro_dur * 0.52)
            btn_fill = (22, 163, 74, 255) if followed else (214, 24, 34, 255)
            btn_lbl = "دنبال شد" if followed else "فالو کنید +"
            od_dyn.rounded_rectangle([(w - 430, 1072), (w - 142, 1164)], radius=18, fill=btn_fill)
            draw_rtl_text(od_dyn, (w - 286, 1094), btn_lbl, load_font("bold", 36), (255, 255, 255, 255), align="center", shadow=False)

            if lt < wipe_dur:
                draw_broadcast_wipe(frame, "out", lt / wipe_dur, stripe_rgb=(56, 224, 255) if is_holo else (204, 18, 28))
            frame_counter += 1
            yield np.array(frame.convert("RGB"), dtype=np.uint8)

    pipe_frames_to_mp4(frame_gen(), out_mp4, audio_path, fps=fps, loop_audio=loop_audio)
    shutil.rmtree(work_dir, ignore_errors=True)
    return out_mp4


# ==================== ۳. ریلز فوری و حادثه‌ای ====================
def build_incident_reel_sync(photo_path: str, headline: str) -> str:
    w, h, fps, dur = 1080, 1920, 25, 11.0
    work_dir = tempfile.mkdtemp(dir=TMP_ROOT)
    photo_arr = None
    if photo_path and os.path.exists(photo_path):
        photo_arr = np.array(fit_cover(Image.open(photo_path).convert("RGB"), 1220, 2168), dtype=np.uint8)
    words = sanitize_display_headline(headline).split()
    audio_path = get_audio_track(work_dir, dur + 1.0, mode="incident")
    out_mp4 = os.path.join(TMP_ROOT, f"incident_{int(time.time()*1000)}.mp4")

    def frame_gen():
        n_f = int(dur * fps)
        for i in range(n_f):
            t = i / fps
            if photo_arr is not None:
                ah, aw = photo_arr.shape[:2]
                z = 1.0 + 0.12 * (t / dur)
                cw, ch = int(aw / z), int(ah / z)
                bg = cv2.resize(photo_arr[(ah - ch) // 2:(ah + ch) // 2, (aw - cw) // 2:(aw + cw) // 2], (w, h))
            else:
                bg = np.full((h, w, 3), (20, 10, 12), dtype=np.uint8)
            frame = Image.fromarray(bg).convert("RGBA")
            ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            od = ImageDraw.Draw(ov)
            # افکت نور آژیر قرمز/آبی در بالا
            siren_alpha = int(55 + 45 * abs(math.sin(t * 7.0)))
            siren_col = (220, 20, 30, siren_alpha) if math.sin(t * 7.0) >= 0 else (20, 90, 230, siren_alpha)
            od.rectangle([(0, 0), (w, 260)], fill=siren_col)
            for y in range(1000, h):
                od.line([(0, y), (w, y)], fill=(12, 8, 10, int(242 * ((y - 1000) / (h - 1000)))))
            frame.alpha_composite(ov)

            d = ImageDraw.Draw(frame)
            if t < 1.3:
                if int(t * 10) % 2 == 0:
                    d.rectangle([(0, 0), (w, h)], fill=(210, 18, 28, 130))
                draw_rtl_text(d, (w // 2, 840), "خبر فوری", load_font("display", 120), (255, 255, 255, 255), align="center")
            else:
                d.rounded_rectangle([(w - 310, 1080), (w - 56, 1152)], radius=14, fill=(220, 24, 34, 255))
                draw_rtl_text(d, (w - 183, 1094), "فوری | حوادث", load_font("bold", 34), (255, 255, 255, 255), align="center", shadow=False)
                shown_cnt = max(1, min(len(words), int(((t - 1.3) / 3.8) * len(words)) + 1))
                partial_hl = " ".join(words[:shown_cnt])
                draw_centered_block_in_box(
                    d, (56, 1180, w - 56, 1620), partial_hl, "display",
                    (255, 255, 255, 255), max_size=70, min_size=34, max_lines=4, align="right",
                )
            d.rectangle([(0, 1740), (w, 1820)], fill=(196, 16, 26, 245))
            draw_rtl_text(d, (w // 2, 1760), f"پوشش لحظه‌ای حوادث شیراز و فارس  •  {BRAND_HANDLE}", load_font("bold", 30), (255, 255, 255, 255), align="center", shadow=False)
            yield np.array(frame.convert("RGB"), dtype=np.uint8)

    pipe_frames_to_mp4(frame_gen(), out_mp4, audio_path, fps=fps)
    shutil.rmtree(work_dir, ignore_errors=True)
    return out_mp4


# ==================== ۴. ریلز زوم نقشه ====================
async def resolve_location_coords(session: aiohttp.ClientSession, loc_name: str) -> tuple:
    clean = strip_emojis_for_font(loc_name)
    for k, val in FARS_LOCATIONS.items():
        if k in clean or clean in k:
            return val
    try:
        url = "https://nominatim.openstreetmap.org/search"
        params = {"q": f"{clean}, Fars, Iran", "format": "json", "limit": 1}
        headers = {"User-Agent": "ShirazLastNewsStudioBot/1.0"}
        async with session.get(url, params=params, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status == 200:
                arr = await resp.json()
                if arr:
                    return (float(arr[0]["lat"]), float(arr[0]["lon"]), 14)
    except Exception:
        pass
    return FARS_LOCATIONS["شیراز"]


def _latlon_to_tile(lat: float, lon: float, zoom: int) -> tuple:
    lat_r = math.radians(lat)
    n = 2.0 ** zoom
    xt = int((lon + 180.0) / 360.0 * n)
    yt = int((1.0 - math.asinh(math.tan(lat_r)) / math.pi) / 2.0 * n)
    return xt, yt


async def fetch_dark_map_image(session: aiohttp.ClientSession, lat: float, lon: float, zoom: int = 14) -> Image.Image:
    xt, yt = _latlon_to_tile(lat, lon, zoom)
    providers = [
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    ]
    headers = {"User-Agent": "ShirazLastNewsStudioBot/1.0"}
    canvas = Image.new("RGB", (768, 768), (18, 26, 42))
    got_any = False
    for prov in providers:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                url = prov.format(z=zoom, x=xt + dx, y=yt + dy)
                try:
                    async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=8)) as r:
                        if r.status == 200:
                            tile = Image.open(io.BytesIO(await r.read())).convert("RGB").resize((256, 256))
                            canvas.paste(tile, ((dx + 1) * 256, (dy + 1) * 256))
                            got_any = True
                except Exception:
                    continue
        if got_any:
            break
    return canvas.resize((1280, 1280), Image.Resampling.LANCZOS)


def build_map_zoom_reel_sync(map_img: Image.Image, photo_path: str, loc_name: str, headline: str) -> str:
    w, h, fps, dur = 1080, 1920, 25, 10.0
    work_dir = tempfile.mkdtemp(dir=TMP_ROOT)
    map_arr = np.array(fit_cover(map_img, 1400, 2480), dtype=np.uint8)
    photo_arr = np.array(fit_cover(Image.open(photo_path).convert("RGB"), 1200, 2130), dtype=np.uint8) if (photo_path and os.path.exists(photo_path)) else None
    audio_path = get_audio_track(work_dir, dur + 1.0, mode="news")
    out_mp4 = os.path.join(TMP_ROOT, f"map_{int(time.time()*1000)}.mp4")

    def frame_gen():
        n_f = int(dur * fps)
        split_t = 4.6
        for i in range(n_f):
            t = i / fps
            if t < split_t or photo_arr is None:
                p = min(1.0, t / split_t)
                z = 1.0 + 0.55 * (p ** 1.4)
                ah, aw = map_arr.shape[:2]
                cw, ch = int(aw / z), int(ah / z)
                bg = cv2.resize(map_arr[(ah - ch) // 2:(ah + ch) // 2, (aw - cw) // 2:(aw + cw) // 2], (w, h))
                frame = Image.fromarray(bg).convert("RGBA")
                d = ImageDraw.Draw(frame)
                r_pulse = int(28 + 38 * ((t * 2.0) % 1.0))
                d.ellipse([(w // 2 - r_pulse, h // 2 - r_pulse), (w // 2 + r_pulse, h // 2 + r_pulse)], outline=(235, 30, 40, 210), width=6)
                d.ellipse([(w // 2 - 20, h // 2 - 20), (w // 2 + 20, h // 2 + 20)], fill=(235, 30, 40, 255), outline=(255, 255, 255, 255), width=4)
                d.rounded_rectangle([(w // 2 - 240, h // 2 + 48), (w // 2 + 240, h // 2 + 124)], radius=20, fill=(14, 18, 28, 225), outline=(234, 179, 8, 255), width=3)
                draw_rtl_text(d, (w // 2, h // 2 + 64), f"موقعیت: {loc_name}", load_font("bold", 38), (255, 255, 255, 255), align="center")
            else:
                lt = (t - split_t) / (dur - split_t)
                ah, aw = photo_arr.shape[:2]
                z = 1.0 + 0.1 * lt
                cw, ch = int(aw / z), int(ah / z)
                bg = cv2.resize(photo_arr[(ah - ch) // 2:(ah + ch) // 2, (aw - cw) // 2:(aw + cw) // 2], (w, h))
                frame = Image.fromarray(bg).convert("RGBA")
            ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            od = ImageDraw.Draw(ov)
            for y in range(1180, h):
                od.line([(0, y), (w, y)], fill=(10, 14, 24, int(242 * ((y - 1180) / (h - 1180)))))
            frame.alpha_composite(ov)
            d = ImageDraw.Draw(frame)
            draw_centered_block_in_box(
                d, (60, 1270, w - 60, 1680), headline, "display",
                (255, 255, 255, 255), max_size=64, min_size=32, max_lines=3, align="right",
            )
            draw_rtl_text(d, (w // 2, 1765), BRAND_HANDLE, load_font("bold", 34), (234, 179, 8, 255), align="center", is_rtl=False)
            yield np.array(frame.convert("RGB"), dtype=np.uint8)

    pipe_frames_to_mp4(frame_gen(), out_mp4, audio_path, fps=fps)
    shutil.rmtree(work_dir, ignore_errors=True)
    return out_mp4


# ==================== ۵. ریلز موج صوتی (Audiogram) ====================
def build_audiogram_reel_sync(audio_path: str, headline: str, speaker_photo: str = "") -> str:
    w, h = 1080, 1920
    th = THEMES.get(CONFIG.get("theme", "navy"), THEMES["navy"])
    dur = max(3.0, min(90.0, probe_audio_duration(audio_path) or 15.0))
    bg = Image.new("RGBA", (w, h), th["bg"] + (255,))
    d = ImageDraw.Draw(bg)
    if speaker_photo and os.path.exists(speaker_photo):
        sp = fit_cover(Image.open(speaker_photo).convert("RGB"), 440, 440).convert("RGBA")
        mask = Image.new("L", (440, 440), 0)
        ImageDraw.Draw(mask).ellipse([(0, 0), (439, 439)], fill=255)
        bg.paste(sp, ((w - 440) // 2, 260), mask)
        d.ellipse([((w - 448) // 2, 256), ((w + 448) // 2, 704)], outline=th["accent"] + (255,), width=6)
    draw_centered_block_in_box(
        d, (70, 770, w - 70, 1140), headline, "display",
        (255, 255, 255, 255), max_size=64, min_size=32, max_lines=3, align="center",
    )
    draw_rtl_text(d, (w // 2, 1740), BRAND_HANDLE, load_font("bold", 38), th["accent"] + (255,), align="center", is_rtl=False)
    bg_png = os.path.join(TMP_ROOT, f"audiobg_{int(time.time()*1000)}.png")
    bg.convert("RGB").save(bg_png, "PNG")
    out_mp4 = os.path.join(TMP_ROOT, f"audiogram_{int(time.time()*1000)}.mp4")
    wave_hex = th["wave_hex"]
    try:
        run_ffmpeg([
            "ffmpeg", "-y",
            "-loop", "1", "-t", f"{dur:.2f}", "-i", bg_png,
            "-i", audio_path,
            "-filter_complex",
            f"[1:a]showwaves=s=900x260:mode=cline:rate=25:colors={wave_hex}[sw];[0:v][sw]overlay=(W-w)/2:1230:shortest=1[v]",
            "-map", "[v]", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
            out_mp4,
        ])
    finally:
        if os.path.exists(bg_png):
            os.remove(bg_png)
    return out_mp4


# ==================== ۶. استودیو تدوین ویدئو + حذف واترمارک + هواشناسی شیراز ====================
def process_video_studio_sync(in_mp4: str, hook_lines: tuple = None) -> tuple:
    applied = []
    cur = in_mp4
    out_mp4 = os.path.join(TMP_ROOT, f"studio_vid_{int(time.time()*1000)}.mp4")
    vf_chain = ["scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1"]

    if CONFIG.get("video_antidup"):
        vf_chain.append("eq=contrast=1.03:saturation=1.04")
        applied.append("اصالت‌سازی تصویر و پاک‌سازی متادیتا")

    inputs = ["-i", cur]
    filter_parts = [f"[0:v]{','.join(vf_chain)}[base]"]
    last_v = "[base]"
    idx_in = 1

    reel_frame = find_repo_reel_frame() if CONFIG.get("use_repo_frame") else ""
    if reel_frame:
        inputs += ["-i", reel_frame]
        filter_parts.append(f"[{idx_in}:v]scale=1080:1920[rf];{last_v}[rf]overlay=0:0[vrf]")
        last_v = "[vrf]"
        idx_in += 1
        applied.append("اعمال قاب ۳ باکسه ریلز پیج")

    hook_png = ""
    if hook_lines and CONFIG.get("use_burnt_hook"):
        hook_png = render_burnt_hook_overlay(hook_lines[0], hook_lines[1], 1080, 1920)
        inputs += ["-i", hook_png]
        filter_parts.append(f"{last_v}[{idx_in}:v]overlay=0:0:enable='between(t,0,3)'[vhk]")
        last_v = "[vhk]"
        idx_in += 1
        applied.append("قلاب دوطبقه کاغذ سوخته (۳ ثانیه اول)")

    cmd = ["ffmpeg", "-y"] + inputs + [
        "-filter_complex", ";".join(filter_parts),
        "-map", last_v, "-map", "0:a?",
        "-map_metadata", "-1",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
        out_mp4,
    ]
    try:
        run_ffmpeg(cmd)
    finally:
        if hook_png and os.path.exists(hook_png):
            os.remove(hook_png)
    if not applied:
        applied.append("تبدیل استاندارد ۹:۱۶ ریلز")
    return out_mp4, applied


def clean_watermark_media_sync(in_path: str, corner: str, is_video: bool) -> str:
    if is_video:
        info = probe_video_info(in_path)
        w, h = info["width"], info["height"]
        bw, bh = max(40, int(w * 0.22)), max(30, int(h * 0.11))
        mx, my = max(8, int(w * 0.02)), max(8, int(h * 0.02))
        if corner == "tr":
            x, y = w - bw - mx, my
        elif corner == "tl":
            x, y = mx, my
        elif corner == "br":
            x, y = w - bw - mx, h - bh - my
        else:
            x, y = mx, h - bh - my
        out_p = os.path.join(TMP_ROOT, f"clean_{int(time.time()*1000)}.mp4")
        run_ffmpeg([
            "ffmpeg", "-y", "-i", in_path,
            "-vf", f"delogo=x={x}:y={y}:w={bw}:h={bh}:show=0",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-c:a", "copy", "-movflags", "+faststart", out_p,
        ])
        return out_p

    img = cv2.imread(in_path)
    h, w = img.shape[:2]
    bw, bh = max(30, int(w * 0.22)), max(24, int(h * 0.12))
    mx, my = max(6, int(w * 0.015)), max(6, int(h * 0.015))
    if corner == "tr":
        x1, y1 = w - bw - mx, my
    elif corner == "tl":
        x1, y1 = mx, my
    elif corner == "br":
        x1, y1 = w - bw - mx, h - bh - my
    else:
        x1, y1 = mx, h - bh - my
    mask = np.zeros((h, w), dtype=np.uint8)
    mask[y1:min(h, y1 + bh), x1:min(w, x1 + bw)] = 255
    cleaned = cv2.inpaint(img, mask, 7, cv2.INPAINT_TELEA)
    out_p = os.path.join(TMP_ROOT, f"clean_{int(time.time()*1000)}.jpg")
    cv2.imwrite(out_p, cleaned)
    return out_p


async def build_weather_story(session: aiohttp.ClientSession) -> tuple:
    url = (
        "https://api.open-meteo.com/v1/forecast?"
        "latitude=29.5918&longitude=52.5837&current=temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code"
        "&daily=temperature_2m_max,temperature_2m_min&timezone=Asia%2FTehran&forecast_days=1"
    )
    temp, hum, wind, tmax, tmin, cond = 22, 35, 10, 26, 12, "آفتابی و صاف"
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as r:
            if r.status == 200:
                data = await r.json()
                cur = data.get("current") or {}
                dly = data.get("daily") or {}
                temp = round(float(cur.get("temperature_2m", temp)))
                hum = round(float(cur.get("relative_humidity_2m", hum)))
                wind = round(float(cur.get("wind_speed_10m", wind)))
                tmax = round(float((dly.get("temperature_2m_max") or [tmax])[0]))
                tmin = round(float((dly.get("temperature_2m_min") or [tmin])[0]))
                wc = int(cur.get("weather_code", 0))
                if wc == 0:
                    cond = "صاف و آفتابی"
                elif wc in (1, 2, 3):
                    cond = "کمی تا قسمتی ابری"
                elif wc in (45, 48):
                    cond = "مه‌آلود"
                elif wc in (51, 53, 55, 61, 63, 65, 80, 81, 82):
                    cond = "بارانی"
                elif wc in (71, 73, 75):
                    cond = "برفی"
                elif wc >= 95:
                    cond = "رعدوبرق و رگبار"
    except Exception:
        pass

    w, h = 1080, 1920
    canvas = Image.new("RGBA", (w, h), (10, 24, 50, 255))
    d = ImageDraw.Draw(canvas)
    for y in range(h):
        r_ratio = y / h
        col = (int(10 + 14 * r_ratio), int(26 + 44 * r_ratio), int(56 + 68 * r_ratio), 255)
        d.line([(0, y), (w, y)], fill=col)

    jnow = jdatetime.datetime.fromgregorian(datetime=get_tehran_now())
    date_str = to_persian_digits(f"{JALALI_WEEKDAYS[jnow.weekday()]} {jnow.day} {JALALI_MONTHS[jnow.month]} {jnow.year}")
    draw_rtl_text(d, (w // 2, 160), "وضعیت آب‌وهوای شیراز", load_font("display", 78), (255, 255, 255, 255), align="center")
    draw_rtl_text(d, (w // 2, 280), date_str, load_font("bold", 38), (210, 224, 245, 235), align="center", shadow=False)

    d.rounded_rectangle([(120, 460), (w - 120, 1180)], radius=44, fill=(255, 255, 255, 28), outline=(255, 255, 255, 85), width=3)
    draw_rtl_text(d, (w // 2, 540), f"{to_persian_digits(str(temp))}°", load_font("display", 210), (250, 204, 21, 255), align="center", is_rtl=False)
    draw_rtl_text(d, (w // 2, 830), cond, load_font("bold", 54), (255, 255, 255, 255), align="center")
    draw_rtl_text(
        d, (w // 2, 950),
        f"بیشینه: {to_persian_digits(str(tmax))}°   |   کمینه: {to_persian_digits(str(tmin))}°",
        load_font("bold", 40), (220, 232, 248, 255), align="center", shadow=False,
    )
    draw_rtl_text(
        d, (w // 2, 1050),
        f"رطوبت: {to_persian_digits(str(hum))}٪   |   سرعت باد: {to_persian_digits(str(wind))} کیلومتر/ساعت",
        load_font("regular", 34), (205, 220, 240, 235), align="center", shadow=False,
    )
    draw_rtl_text(d, (w // 2, 1720), BRAND_HANDLE, load_font("bold", 42), (250, 204, 21, 255), align="center", is_rtl=False)
    out_p = os.path.join(TMP_ROOT, f"weather_{int(time.time()*1000)}.jpg")
    canvas.convert("RGB").save(out_p, "JPEG", quality=93)
    cap = f"🌤️ وضعیت آب‌وهوای شیراز — {date_str}\n🌡️ دمای فعلی: {to_persian_digits(str(temp))} درجه ({cond})\n📲 {BRAND_HANDLE}"
    return out_p, cap


async def build_daily_occasion_card(session: aiohttp.ClientSession) -> tuple:
    jnow = jdatetime.datetime.fromgregorian(datetime=get_tehran_now())
    occ = SHAMSI_OCCASIONS.get((jnow.month, jnow.day), "روز بخیر شیراز؛ همراه با تازه‌ترین اخبار فارس")
    date_title = to_persian_digits(f"{JALALI_WEEKDAYS[jnow.weekday()]} {jnow.day} {JALALI_MONTHS[jnow.month]} {jnow.year}")
    card_p = await asyncio.to_thread(render_news_card_sync, "", date_title, occ, BRAND_TITLE_FA, "story", CONFIG.get("theme", "navy"))
    cap = f"📅 تقویم و مناسبت امروز ({date_title})\n✨ {occ}\n📲 {BRAND_HANDLE}"
    return card_p, cap


# ==================== کیبوردهای ۴ دسته‌ای ====================
def kb_main_menu() -> dict:
    return {
        "keyboard": [
            [{"text": BTN_CAT_REELS}, {"text": BTN_CAT_STORY}],
            [{"text": BTN_CAT_QUICK}, {"text": BTN_CAT_SETTINGS}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def kb_cat_reels() -> dict:
    return {
        "keyboard": [
            [{"text": BTN_DAILY60}, {"text": BTN_INCIDENT}],
            [{"text": BTN_VIDEO}, {"text": BTN_HOOK_ONLY}],
            [{"text": BTN_MAP}, {"text": BTN_AUDIO}],
            [{"text": BTN_BACK}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def kb_cat_story() -> dict:
    return {
        "keyboard": [
            [{"text": BTN_CARD_STORY}, {"text": BTN_CARD_POST}],
            [{"text": BTN_CAPTION}, {"text": BTN_SHADOWBAN}],
            [{"text": BTN_OCCASION}, {"text": BTN_BACK}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def kb_cat_quick() -> dict:
    return {
        "keyboard": [
            [{"text": BTN_ONE_TAP}],
            [{"text": BTN_CLEAN_LOGO}, {"text": BTN_WEATHER}],
            [{"text": BTN_BACK}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def kb_cat_settings() -> dict:
    return {
        "keyboard": [
            [{"text": BTN_STUDIO_OPTS}, {"text": BTN_THEME}],
            [{"text": BTN_PRONOUNCE}, {"text": BTN_STATUS}],
            [{"text": BTN_BACK}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def kb_daily_collect() -> dict:
    return {
        "keyboard": [
            [{"text": BTN_STYLE_BROADCAST}, {"text": BTN_STYLE_SPLIT}],
            [{"text": BTN_STYLE_EDITORIAL}, {"text": BTN_STYLE_KINETIC}],
            [{"text": BTN_STYLE_LIVE}, {"text": BTN_STYLE_HOLOGRAM}],
            [{"text": BTN_CLEAR_DAILY}, {"text": BTN_BACK}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def kb_cancel(extra_row: list = None) -> dict:
    rows = []
    if extra_row:
        rows.append(extra_row)
    rows.append([{"text": BTN_CANCEL}])
    return {"keyboard": rows, "resize_keyboard": True, "is_persistent": True}


def kb_shadowban_actions() -> dict:
    return {
        "keyboard": [
            [{"text": BTN_SAFE_REWRITE}],
            [{"text": BTN_BACK}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def kb_theme_menu() -> dict:
    return {
        "keyboard": [
            [{"text": THEMES["navy"]["btn"]}, {"text": THEMES["incident"]["btn"]}],
            [{"text": THEMES["mourning"]["btn"]}, {"text": THEMES["sports"]["btn"]}],
            [{"text": BTN_BACK}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def kb_hook_confirm() -> dict:
    return {
        "keyboard": [
            [{"text": BTN_HOOK_CONFIRM}],
            [{"text": BTN_HOOK_EDIT}, {"text": BTN_HOOK_REGEN}],
            [{"text": BTN_CANCEL}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def kb_corners() -> dict:
    return {
        "keyboard": [
            [{"text": BTN_CORNER_TR}, {"text": BTN_CORNER_TL}],
            [{"text": BTN_CORNER_BR}, {"text": BTN_CORNER_BL}],
            [{"text": BTN_CANCEL}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def kb_studio_opts() -> dict:
    def st(k):
        return "✅" if CONFIG.get(k) else "❌"
    voice_lbl = "زن (Kore)" if CONFIG.get("tts_profile") == "studio_anchor_f" else "مرد (Charon)"
    return {
        "keyboard": [
            [{"text": f"🖼️ قاب ریلز مخزن: {st('use_repo_frame')}"}, {"text": f"🔥 قلاب کاغذ سوخته: {st('use_burnt_hook')}"}],
            [{"text": f"🖼️ کاور ۴:۵ گرید: {st('make_grid_cover')}"}, {"text": f"🧬 اصالت‌سازی: {st('video_antidup')}"}],
            [{"text": f"🎙️ صدای گوینده: {voice_lbl}"}],
            [{"text": BTN_BACK}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def build_status_text() -> str:
    now = get_tehran_now().strftime("%H:%M")
    n_keys = len(_get_gemini_tts_keys())
    tts_engine = "ElevenLabs" if ELEVENLABS_API_KEY else (f"Gemini TTS ({to_persian_digits(str(n_keys))} کلید)" if n_keys else "پشتیبان آزاد")
    voice_lbl = "گوینده زن (Kore)" if CONFIG.get("tts_profile") == "studio_anchor_f" else "گوینده مرد (Charon)"
    return (
        f"🎬 استودیو هوشمند خبری {BRAND_TITLE_FA}\n"
        f"🕒 ساعت تهران: {to_persian_digits(now)} | کاری: ۰۹:۰۰ تا ۲۳:۴۵\n"
        f"🎨 تم فعال: {THEMES[CONFIG['theme']]['name']}\n"
        f"🎙️ موتور گوینده سبک ۶: {tts_engine} — {voice_lbl}\n"
        f"📦 خبرهای صف جمع‌بندی: {to_persian_digits(str(len(DAILY_ITEMS)))} خبر\n"
        f"🖼️ قاب ریلز: {'✅' if find_repo_reel_frame() else '❌'} | قاب استوری: {'✅' if find_repo_story_frame() else '❌'} | لوگو: {'✅' if find_repo_logo() else '❌'}\n\n"
        "یکی از ۴ دسته زیر را انتخاب کنید:"
    )


# ==================== ارسال کپشن + کارهای پس‌زمینه ====================
async def send_caption_with_shield(session: aiohttp.ClientSession, chat_id: str, caption: str, kb: dict = None):
    LAST_CAPTION[chat_id] = caption
    if CONFIG.get("auto_shadowban"):
        hits = check_shadowban_words(caption)
        if hits:
            await send_message(session, chat_id, caption)
            lines = ["🛡️ هشدار سپر ضدشدوبن — کلمات حساس شناسایی‌شده:"]
            for w_s, alt in hits[:6]:
                lines.append(f"• «{w_s}» ← پیشنهاد ایمن: {alt}")
            lines.append("\nبرای اصلاح خودکار، دکمه «✨ بازنویسی ایمن آخرین کپشن» را بزنید.")
            await send_message(session, chat_id, "\n".join(lines), kb_shadowban_actions())
            return
    await send_message(session, chat_id, caption, kb or kb_main_menu())


async def run_daily60_job(session: aiohttp.ClientSession, chat_id: str, style_key: str, style_title: str):
    work_dir = tempfile.mkdtemp(dir=TMP_ROOT)
    try:
        items_copy = list(DAILY_ITEMS[-8:])
        editorial = await prepare_viral_daily_editorial(session, items_copy)
        narration = None
        if style_key == "hologram":
            narration = await prepare_hologram_narration_audio(session, items_copy, editorial, work_dir)
        mp4 = await asyncio.to_thread(build_daily_summary_reel_sync, items_copy, style_key, narration, editorial)
        eng_note = f"\n🎙️ گویندگی فارسی اختصاصی ({narration['engine']})" if (narration and narration.get("narrated")) else ""
        await send_video_file(
            session, chat_id, mp4,
            caption=(
                f"🎬 ریلز جمع‌بندی سبک «{style_title}» ({to_persian_digits(str(len(items_copy)))} خبر) آماده است!{eng_note}\n"
                "💡 خبرها هنوز در صف ذخیره هستند؛ می‌توانید همین خبرها را با سبک‌های دیگر هم بسازید."
            ),
            reply_markup=kb_daily_collect(),
        )
        headlines_text = "\n".join(f"- {it['headline']}" for it in items_copy)
        cap = await generate_editorial_caption(session, f"جمع‌بندی مهم‌ترین اخبار امروز شیراز و استان فارس:\n{headlines_text}")
        await send_caption_with_shield(session, chat_id, cap, kb=kb_daily_collect())
        if os.path.exists(mp4):
            os.remove(mp4)
    except Exception as e:
        await send_message(session, chat_id, f"⚠️ خطا در ساخت ریلز ({style_title}):\n{e}", kb_daily_collect())
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


async def run_incident_job(session: aiohttp.ClientSession, chat_id: str, photo_path: str, news_text: str):
    try:
        _, hl = await extract_short_headline(session, news_text, is_incident=True)
        mp4 = await asyncio.to_thread(build_incident_reel_sync, photo_path, hl)
        await send_video_file(session, chat_id, mp4, caption="🚨 ریلز فوری و حادثه‌ای آماده انتشار است.")
        if CONFIG.get("make_grid_cover"):
            cov = await asyncio.to_thread(render_news_card_sync, photo_path, "فوری", hl, "", "post", "incident")
            await send_photo_file(session, chat_id, cov, caption="🖼️ کاور گرید ۴:۵ ریلز")
        cap = await generate_editorial_caption(session, news_text=news_text, media_path=photo_path or None, mime_type="image/jpeg" if photo_path else None, force_incident=True)
        await send_caption_with_shield(session, chat_id, cap)
        add_to_daily_items(hl, photo_path, tag="فوری")
        if os.path.exists(mp4):
            os.remove(mp4)
    except Exception as e:
        await send_message(session, chat_id, f"⚠️ خطا در تولید ریلز حادثه‌ای:\n{e}", kb_main_menu())


async def run_map_job(session: aiohttp.ClientSession, chat_id: str, loc_name: str, photo_path: str, news_text: str):
    try:
        lat, lon, zoom = await resolve_location_coords(session, loc_name)
        map_img = await fetch_dark_map_image(session, lat, lon, zoom)
        _, hl = await extract_short_headline(session, news_text)
        mp4 = await asyncio.to_thread(build_map_zoom_reel_sync, map_img, photo_path, loc_name, hl)
        await send_video_file(session, chat_id, mp4, caption=f"🗺️ ریلز زوم نقشه ({loc_name}) آماده است.")
        cap = await generate_editorial_caption(session, news_text=f"موقعیت خبر: {loc_name}\n{news_text}", media_path=photo_path or None, mime_type="image/jpeg" if photo_path else None)
        await send_caption_with_shield(session, chat_id, cap)
        add_to_daily_items(hl, photo_path, tag=loc_name)
        if os.path.exists(mp4):
            os.remove(mp4)
    except Exception as e:
        await send_message(session, chat_id, f"⚠️ خطا در ساخت ریلز نقشه:\n{e}", kb_main_menu())


async def run_audiogram_job(session: aiohttp.ClientSession, chat_id: str, audio_path: str, speaker_photo: str, headline: str):
    try:
        mp4 = await asyncio.to_thread(build_audiogram_reel_sync, audio_path, headline, speaker_photo)
        await send_video_file(session, chat_id, mp4, caption="🎙️ ریلز موج صوتی آماده است.")
        cap = await generate_editorial_caption(session, news_text=f"تیتر گزارش صوتی: {headline}", media_path=audio_path, mime_type="audio/ogg")
        await send_caption_with_shield(session, chat_id, cap)
        add_to_daily_items(headline, speaker_photo, tag="صوتی")
        if os.path.exists(mp4):
            os.remove(mp4)
    except Exception as e:
        await send_message(session, chat_id, f"⚠️ خطا در ساخت ریلز صوتی:\n{e}", kb_main_menu())


async def run_hook_render_job(session: aiohttp.ClientSession, chat_id: str, mode: str, vid_path: str, user_caption: str, hook_lines: tuple, photo_path: str = ""):
    try:
        if mode == "hook_only":
            out_mp4 = os.path.join(TMP_ROOT, f"hooked_{int(time.time()*1000)}.mp4")
            await asyncio.to_thread(apply_burnt_hook_to_video_sync, vid_path, hook_lines[0], hook_lines[1], out_mp4)
            await send_video_file(session, chat_id, out_mp4, caption=f"🔥 قلاب کاغذ سوخته (۳ ثانیه اول) اعمال شد:\n• {hook_lines[0]}\n• {hook_lines[1]}", reply_markup=kb_main_menu())
            if os.path.exists(out_mp4):
                os.remove(out_mp4)
        elif mode == "video_studio":
            out_mp4, applied = await asyncio.to_thread(process_video_studio_sync, vid_path, hook_lines)
            summary = "🎞️ ویدئو با موفقیت تدوین شد:\n" + "\n".join(f"• {a}" for a in applied)
            await send_video_file(session, chat_id, out_mp4, caption=summary)
            cap = await generate_editorial_caption(session, news_text=user_caption, media_path=vid_path, mime_type="video/mp4")
            await send_caption_with_shield(session, chat_id, cap)
            if os.path.exists(out_mp4):
                os.remove(out_mp4)
        elif mode == "one_tap":
            src_name = extract_source_name(user_caption)
            badge, hl = await extract_short_headline(session, user_caption)
            story_p = await asyncio.to_thread(render_news_card_sync, photo_path, badge, hl, src_name, "story", CONFIG.get("theme", "navy"))
            await send_photo_file(session, chat_id, story_p, caption="📱 ۱/۳ — کارت استوری رسمی پیج")
            if vid_path and os.path.exists(vid_path):
                out_mp4, _ = await asyncio.to_thread(process_video_studio_sync, vid_path, hook_lines)
                await send_video_file(session, chat_id, out_mp4, caption="🎬 ۲/۳ — ریلز تدوین‌شده با قلاب کاغذ سوخته")
                if os.path.exists(out_mp4):
                    os.remove(out_mp4)
            if CONFIG.get("make_grid_cover"):
                cov_p = await asyncio.to_thread(render_news_card_sync, photo_path, badge, hl, src_name, "post", CONFIG.get("theme", "navy"))
                await send_photo_file(session, chat_id, cov_p, caption="🖼️ ۳/۳ — کاور گرید ۴:۵ پروفایل")
            cap = await generate_editorial_caption(
                session, news_text=user_caption,
                media_path=(vid_path or photo_path or None),
                mime_type=("video/mp4" if vid_path else ("image/jpeg" if photo_path else None)),
            )
            await send_caption_with_shield(session, chat_id, cap)
            add_to_daily_items(hl, photo_path, tag=badge)
    except Exception as e:
        await send_message(session, chat_id, f"⚠️ خطا در رندر ویدئو:\n{e}", kb_main_menu())


# ==================== مدیریت پیام‌ها و دکمه‌های منو ====================
async def handle_message(session: aiohttp.ClientSession, msg: dict):
    chat_id = str(msg["chat"]["id"])
    from_id = str(msg.get("from", {}).get("id", chat_id))

    if not ADMIN_ID:
        await send_message(session, chat_id, f"👋 آیدی عددی شما:\n{chat_id}\nاین عدد را در ADMIN_ID گیت‌هاب ثبت کنید.")
        return

    if not is_admin(from_id):
        return

    text = (msg.get("text") or msg.get("caption") or "").strip()
    has_media = bool(msg.get("photo") or msg.get("video") or msg.get("voice") or msg.get("audio"))
    is_pure_text = bool(msg.get("text")) and not has_media

    # --- منوی اصلی و بازگشت ---
    if is_pure_text and text in ("/start", "/menu", BTN_BACK, BTN_CANCEL, BTN_STATUS):
        USER_STATE.pop(chat_id, None)
        await send_message(session, chat_id, build_status_text(), kb_main_menu())
        return

    # --- ۴ دسته منوی اصلی ---
    if is_pure_text and text == BTN_CAT_REELS:
        USER_STATE.pop(chat_id, None)
        await send_message(session, chat_id, "🎬 استودیو ریلز و ویدئو — ابزار موردنظر را انتخاب کنید:", kb_cat_reels())
        return

    if is_pure_text and text == BTN_CAT_STORY:
        USER_STATE.pop(chat_id, None)
        await send_message(session, chat_id, "🖼️ استودیو استوری و کپشن — ابزار موردنظر را انتخاب کنید:", kb_cat_story())
        return

    if is_pure_text and text == BTN_CAT_QUICK:
        USER_STATE.pop(chat_id, None)
        await send_message(session, chat_id, "⚡ تولید سریع و ابزارها — گزینه دلخواه را بزنید:", kb_cat_quick())
        return

    if is_pure_text and text == BTN_CAT_SETTINGS:
        USER_STATE.pop(chat_id, None)
        await send_message(session, chat_id, "⚙️ تنظیمات و وضعیت استودیو:", kb_cat_settings())
        return

    # --- بازنویسی ایمن کپشن ---
    if is_pure_text and text == BTN_SAFE_REWRITE:
        orig = LAST_CAPTION.get(chat_id)
        if not orig:
            await send_message(session, chat_id, "⚠️ کپشنی در حافظه نیست.", kb_main_menu())
            return
        await send_message(session, chat_id, "⏳ در حال بازنویسی ایمن و ضدشدوبن...")
        safe = await rewrite_shadowban_safe(session, orig)
        LAST_CAPTION[chat_id] = safe
        await send_message(session, chat_id, "✅ نسخه ایمن و ضدشدوبن (آماده کپی):")
        await send_message(session, chat_id, safe, kb_main_menu())
        return

    # --- ریلز جمع‌بندی ۶ سبکی ---
    if is_pure_text and text == BTN_DAILY60:
        USER_STATE[chat_id] = {"mode": "daily_collect"}
        cnt = to_persian_digits(str(len(DAILY_ITEMS)))
        await send_message(
            session, chat_id,
            f"🎬 استودیو ریلز جمع‌بندی ۶ سبکی فعال شد!\n"
            f"📦 تعداد خبرهای فعلی در صف: {cnt} خبر\n\n"
            "خبرها را (عکس+متن یا فقط متن) یکی‌یکی بفرستید؛ برای هر خبر کارت تایید/اصلاح شیشه‌ای می‌آید.\n"
            "سپس هرکدام از ۶ سبک زیر (از جمله 💎 ۶. هولوگرام + گوینده) را انتخاب کنید:",
            kb_daily_collect(),
        )
        return

    if is_pure_text and text == BTN_CLEAR_DAILY:
        for it in DAILY_ITEMS:
            if it.get("photo") and os.path.exists(it["photo"]):
                try:
                    os.remove(it["photo"])
                except Exception:
                    pass
        DAILY_ITEMS.clear()
        USER_STATE[chat_id] = {"mode": "daily_collect"}
        await send_message(session, chat_id, "🧹 صف جمع‌بندی کاملاً پاک شد (۰ خبر).\nخبر اول را بفرستید:", kb_daily_collect())
        return

    if is_pure_text and text in DAILY_STYLE_MAP:
        if not DAILY_ITEMS:
            await send_message(session, chat_id, "⚠️ صف خالی است! ابتدا حداقل یک خبر بفرستید.", kb_daily_collect())
            return
        style_key, style_title = DAILY_STYLE_MAP[text]
        eta = "۴۰ تا ۷۰ ثانیه" if style_key == "hologram" else "حدود ۳۰ ثانیه"
        await send_message(
            session, chat_id,
            f"🎬 در حال رندر ریلز جمع‌بندی با سبک «{style_title}» از {to_persian_digits(str(len(DAILY_ITEMS[-8:])))} خبر ({eta})...",
            kb_daily_collect(),
        )
        spawn_bg_task(run_daily60_job(session, chat_id, style_key, style_title))
        return

    # --- سایر دکمه‌های ابزارها ---
    if is_pure_text and text in (BTN_CARD_POST, BTN_CARD_STORY):
        fmt = "post" if text == BTN_CARD_POST else "story"
        USER_STATE[chat_id] = {"mode": "card", "fmt": fmt}
        await send_message(session, chat_id, f"🖼️ ساخت کارت {'پست (۴:۵)' if fmt == 'post' else 'استوری رسمی پیج'}\n\nعکس و متن خبر را بفرستید:", kb_cancel())
        return

    if is_pure_text and text == BTN_INCIDENT:
        USER_STATE[chat_id] = {"mode": "incident"}
        await send_message(session, chat_id, "🚨 ریلز فوری و حادثه‌ای\n\nعکس حادثه را همراه با متن خبر بفرستید:", kb_cancel())
        return

    if is_pure_text and text == BTN_MAP:
        USER_STATE[chat_id] = {"mode": "map_reel", "step": "wait_location", "data": {}}
        await send_message(session, chat_id, "🗺️ ریلز زوم نقشه\n\nمرحله ۱ از ۲: نام محله در شیراز یا شهر استان فارس را بنویسید (مثلاً معالی‌آباد، صدرا، مرودشت):", kb_cancel())
        return

    if is_pure_text and text == BTN_AUDIO:
        USER_STATE[chat_id] = {"mode": "audiogram", "step": "wait_audio", "data": {}}
        await send_message(session, chat_id, "🎙️ ریلز موج صوتی\n\nمرحله ۱ از ۲: ویس یا فایل صوتی (زیر ۲۰ مگابایت) را بفرستید:", kb_cancel())
        return

    if is_pure_text and text == BTN_HOOK_ONLY:
        USER_STATE[chat_id] = {"mode": "hook_only", "step": "wait_video"}
        await send_message(session, chat_id, "🔥 قلاب‌گذار کاغذ سوخته (۳ ثانیه اول)\n\nویدئو را همراه با متن/تیتر خبر در کپشن (زیر ۲۰ مگابایت) بفرستید:", kb_cancel())
        return

    if is_pure_text and text == BTN_VIDEO:
        USER_STATE[chat_id] = {"mode": "video_studio", "step": "wait_video"}
        await send_message(session, chat_id, "🎞️ استودیو تدوین ویدئو\n\nویدئو را (همراه با توضیح خبر برای قلاب و کپشن، زیر ۲۰ مگابایت) بفرستید:", kb_cancel())
        return

    if is_pure_text and text == BTN_ONE_TAP:
        USER_STATE[chat_id] = {"mode": "one_tap", "step": "wait_media"}
        await send_message(session, chat_id, "📦 بسته کامل خبر (استوری + ریلز با قلاب + کاور ۴:۵ + کپشن ۶ بخشی)\n\nفیلم یا عکس خبر را همراه با متن کامل خبر بفرستید:", kb_cancel())
        return

    if is_pure_text and text == BTN_CLEAN_LOGO:
        USER_STATE[chat_id] = {"mode": "clean_logo", "step": "wait_corner"}
        await send_message(session, chat_id, "🧹 حذف واترمارک و لوگو\n\nابتدا گوشه قرارگیری لوگو را انتخاب کنید:", kb_corners())
        return

    if is_pure_text and text == BTN_WEATHER:
        await send_message(session, chat_id, "🌤️ در حال دریافت زنده وضعیت هوای شیراز و طراحی استوری...")
        wp, wcap = await build_weather_story(session)
        await send_photo_file(session, chat_id, wp, caption=wcap, reply_markup=kb_cat_quick())
        return

    if is_pure_text and text == BTN_CAPTION:
        USER_STATE[chat_id] = {"mode": "caption_active"}
        await send_message(session, chat_id, f"✍️ کپشن‌نویس فعال ({BRAND_HANDLE})\n\nمتن، عکس، ویس یا فیلم خبر (زیر ۲۰ مگابایت) را بفرستید:", kb_cancel())
        return

    if is_pure_text and text == BTN_SHADOWBAN:
        USER_STATE[chat_id] = {"mode": "shadowban_check"}
        await send_message(session, chat_id, "🛡️ سپر ضدشدوبن\n\nمتن کپشن یا تیتر را بفرستید تا بررسی شود:", kb_cancel())
        return

    if is_pure_text and text == BTN_OCCASION:
        await send_message(session, chat_id, "📅 در حال طراحی کارت مناسبت امروز...")
        cp, ccap = await build_daily_occasion_card(session)
        await send_photo_file(session, chat_id, cp, caption=ccap, reply_markup=kb_cat_story())
        return

    if is_pure_text and text == BTN_THEME:
        USER_STATE[chat_id] = {"mode": "theme_select"}
        await send_message(session, chat_id, f"🎨 تم فعلی: {THEMES[CONFIG['theme']]['name']}\nتم جدید را انتخاب کنید:", kb_theme_menu())
        return

    if is_pure_text and text == BTN_STUDIO_OPTS:
        USER_STATE[chat_id] = {"mode": "studio_opts"}
        await send_message(session, chat_id, "🎛️ روی هر گزینه بزنید تا تغییر کند:", kb_studio_opts())
        return

    if is_pure_text and text == BTN_PRONOUNCE:
        USER_STATE[chat_id] = {"mode": "pronounce"}
        custom = CONFIG.get("custom_pronunciations") or {}
        cur_txt = "\n".join(f"• {k} ← {v}" for k, v in custom.items()) if custom else "هنوز کلمه اختصاصی ثبت نشده (بانک پیش‌فرض شیراز و فارس فعال است)."
        await send_message(
            session, chat_id,
            f"🗣️ بانک تلفظ گوینده فارسی\n\nکلمات اختصاصی فعلی:\n{cur_txt}\n\n"
            "برای افزودن تلفظ جدید به شکل زیر بفرستید:\n"
            "کلمه = تلفظِ اعراب‌دار\n"
            "مثال: بیضا = بَیضا\n"
            "برای حذف یک کلمه بنویسید: حذف کلمه",
            kb_cancel(),
        )
        return

    # --- تغییر تم ---
    if is_pure_text:
        for tkey, tval in THEMES.items():
            if text == tval["btn"]:
                CONFIG["theme"] = tkey
                await save_config_to_pin(session)
                USER_STATE.pop(chat_id, None)
                await send_message(session, chat_id, f"✅ تم به «{tval['name']}» تغییر کرد.", kb_main_menu())
                return

    # --- تنظیمات تدوین و صدای گوینده ---
    if is_pure_text and text.startswith(("🖼️ قاب ریلز مخزن:", "🔥 قلاب کاغذ سوخته:", "🖼️ کاور ۴:۵ گرید:", "🧬 اصالت‌سازی:", "🎙️ صدای گوینده:")):
        if text.startswith("🖼️ قاب ریلز مخزن:"):
            CONFIG["use_repo_frame"] = not CONFIG["use_repo_frame"]
        elif text.startswith("🔥 قلاب کاغذ سوخته:"):
            CONFIG["use_burnt_hook"] = not CONFIG["use_burnt_hook"]
        elif text.startswith("🖼️ کاور ۴:۵ گرید:"):
            CONFIG["make_grid_cover"] = not CONFIG["make_grid_cover"]
        elif text.startswith("🧬 اصالت‌سازی:"):
            CONFIG["video_antidup"] = not CONFIG["video_antidup"]
        elif text.startswith("🎙️ صدای گوینده:"):
            CONFIG["tts_profile"] = "studio_anchor_f" if CONFIG.get("tts_profile") != "studio_anchor_f" else "studio_baritone"
        await save_config_to_pin(session)
        await send_message(session, chat_id, "✅ تنظیم ذخیره شد.", kb_studio_opts())
        return

    # --- پردازش وضعیت‌های فعال ---
    state = USER_STATE.get(chat_id)
    if not state:
        await send_message(session, chat_id, build_status_text(), kb_main_menu())
        return

    mode = state.get("mode")

    if mode == "daily_edit_item":
        item_id = state.get("item_id")
        target = next((it for it in DAILY_ITEMS if it.get("id") == item_id), None)
        if target and text:
            target["headline"] = smart_truncate_words(sanitize_display_headline(text), 320)
            target["exact_lock"] = True
            USER_STATE[chat_id] = {"mode": "daily_collect"}
            await send_message(session, chat_id, format_daily_item_card(target), kb_daily_item_inline(item_id, approved=True))
            await send_message(session, chat_id, "✅ متن جدید ذخیره و قفل شد. خبر بعدی را بفرستید یا یکی از ۶ سبک را انتخاب کنید:", kb_daily_collect())
        else:
            USER_STATE[chat_id] = {"mode": "daily_collect"}
            await send_message(session, chat_id, "⚠️ خبر یافت نشد یا متن خالی بود.", kb_daily_collect())
        return

    if mode == "daily_collect":
        photo_path = ""
        if msg.get("photo"):
            photo_path = await download_tg_file(session, msg["photo"][-1]["file_id"], ".jpg")
        clean_lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
        raw_hl = smart_truncate_words(clean_lines[0], 110) if clean_lines else "خبر تصویری جدید"
        if not photo_path and not clean_lines:
            await send_message(session, chat_id, "❌ لطفاً عکس یا متن خبر را بفرستید:", kb_daily_collect())
            return
        item = add_to_daily_items(raw_hl, photo_path or None, tag="خبر شیراز", exact_lock=False)
        await send_message(session, chat_id, format_daily_item_card(item), kb_daily_item_inline(item["id"], approved=False))
        return

    if mode == "pronounce":
        if text.startswith("حذف "):
            w_del = text[4:].strip()
            if w_del in CONFIG["custom_pronunciations"]:
                del CONFIG["custom_pronunciations"][w_del]
                await save_config_to_pin(session)
                await send_message(session, chat_id, f"🗑️ کلمه «{w_del}» حذف شد.", kb_cat_settings())
            else:
                await send_message(session, chat_id, "⚠️ این کلمه در لیست اختصاصی پیدا نشد.", kb_cat_settings())
        elif "=" in text:
            k_p, v_p = [x.strip() for x in text.split("=", 1)]
            if k_p and v_p:
                CONFIG["custom_pronunciations"][k_p] = v_p
                await save_config_to_pin(session)
                await send_message(session, chat_id, f"✅ ثبت شد: «{k_p}» ← «{v_p}»", kb_cat_settings())
        else:
            await send_message(session, chat_id, "❌ فرمت درست نیست. مثال: بیضا = بَیضا", kb_cancel())
            return
        USER_STATE.pop(chat_id, None)
        return

    if mode == "card":
        fmt = state["fmt"]
        USER_STATE.pop(chat_id, None)
        photo_path = await download_tg_file(session, msg["photo"][-1]["file_id"], ".jpg") if msg.get("photo") else ""
        if not photo_path and not text:
            await send_message(session, chat_id, "❌ عکس یا متن خبر را بفرستید.", kb_main_menu())
            return
        await send_message(session, chat_id, "⏳ در حال طراحی کارت و نگارش کپشن ۶ بخشی...")
        badge, hl = await extract_short_headline(session, text)
        src_name = extract_source_name(text)
        card_p = await asyncio.to_thread(render_news_card_sync, photo_path, badge, hl, src_name, fmt, CONFIG["theme"])
        await send_photo_file(session, chat_id, card_p, caption="🖼️ کارت آماده انتشار")
        cap = await generate_editorial_caption(session, news_text=text, media_path=photo_path or None, mime_type="image/jpeg" if photo_path else None)
        await send_caption_with_shield(session, chat_id, cap)
        add_to_daily_items(hl, photo_path, tag=badge)
        return

    if mode == "incident":
        USER_STATE.pop(chat_id, None)
        photo_path = await download_tg_file(session, msg["photo"][-1]["file_id"], ".jpg") if msg.get("photo") else ""
        if not photo_path and not text:
            await send_message(session, chat_id, "❌ عکس و متن خبر حادثه‌ای را بفرستید.", kb_main_menu())
            return
        await send_message(session, chat_id, "🚨 در حال ساخت ریلز فوری و حادثه‌ای (حدود ۲۰ ثانیه)...", kb_main_menu())
        spawn_bg_task(run_incident_job(session, chat_id, photo_path, text))
        return

    if mode == "map_reel":
        if state["step"] == "wait_location":
            if not text:
                await send_message(session, chat_id, "❌ نام محله یا شهر را بنویسید:", kb_cancel())
                return
            state["data"]["location"] = text
            state["step"] = "wait_photo"
            await send_message(session, chat_id, f"📍 موقعیت ثبت شد: {text}\n\nمرحله ۲ از ۲: عکس و متن خبر را بفرستید:", kb_cancel())
            return
        loc = state["data"]["location"]
        USER_STATE.pop(chat_id, None)
        photo_path = await download_tg_file(session, msg["photo"][-1]["file_id"], ".jpg") if msg.get("photo") else ""
        await send_message(session, chat_id, f"🗺️ در حال دریافت نقشه «{loc}» و ساخت ریلز...", kb_main_menu())
        spawn_bg_task(run_map_job(session, chat_id, loc, photo_path, text))
        return

    if mode == "audiogram":
        if state["step"] == "wait_audio":
            aud = msg.get("voice") or msg.get("audio")
            if not aud:
                await send_message(session, chat_id, "❌ ویس یا فایل صوتی بفرستید:", kb_cancel())
                return
            if aud.get("file_size", 0) > 19.5 * 1024 * 1024:
                await send_message(session, chat_id, "⚠️ حجم فایل صوتی بالای ۲۰ مگابایت است.", kb_cancel())
                return
            state["data"]["audio"] = await download_tg_file(session, aud["file_id"], ".ogg")
            state["step"] = "wait_speaker"
            await send_message(session, chat_id, "مرحله ۲ از ۲: عکس گوینده همراه با تیتر خبر بفرستید (یا بدون عکس گوینده را بزنید):", kb_cancel([{"text": BTN_SKIP_PHOTO}]))
            return
        if state["step"] == "wait_speaker":
            if is_pure_text and text == BTN_SKIP_PHOTO:
                state["step"] = "wait_title"
                await send_message(session, chat_id, "✏️ تیتر کوتاه خبر را بنویسید:", kb_cancel())
                return
            sp_photo = await download_tg_file(session, msg["photo"][-1]["file_id"], ".jpg") if msg.get("photo") else ""
            if not text:
                state["data"]["photo"] = sp_photo
                state["step"] = "wait_title"
                await send_message(session, chat_id, "✏️ تیتر کوتاه خبر را بنویسید:", kb_cancel())
                return
            aud_path = state["data"]["audio"]
            USER_STATE.pop(chat_id, None)
            await send_message(session, chat_id, "🎙️ در حال ساخت ریلز موج صوتی...", kb_main_menu())
            spawn_bg_task(run_audiogram_job(session, chat_id, aud_path, sp_photo, text))
            return
        aud_path = state["data"]["audio"]
        sp_photo = state["data"].get("photo", "")
        USER_STATE.pop(chat_id, None)
        await send_message(session, chat_id, "🎙️ در حال ساخت ریلز موج صوتی...", kb_main_menu())
        spawn_bg_task(run_audiogram_job(session, chat_id, aud_path, sp_photo, text or BRAND_TITLE_FA))
        return

    # --- حالت‌های دارای قلاب کاغذ سوخته (hook_only, video_studio, one_tap) ---
    if mode in ("hook_only", "video_studio", "one_tap"):
        step = state.get("step")
        if step in ("wait_video", "wait_media"):
            vid = msg.get("video")
            pho = msg.get("photo")
            if mode in ("hook_only", "video_studio") and not vid:
                await send_message(session, chat_id, "❌ لطفاً یک فایل ویدئو (زیر ۲۰ مگابایت) بفرستید:", kb_cancel())
                return
            if vid and vid.get("file_size", 0) > 19.5 * 1024 * 1024:
                await send_message(session, chat_id, "⚠️ حجم ویدئو بالای ۲۰ مگابایت است.", kb_cancel())
                return
            vid_path = await download_tg_file(session, vid["file_id"], ".mp4") if vid else ""
            photo_path = await download_tg_file(session, pho[-1]["file_id"], ".jpg") if pho else ""
            if not vid_path and not photo_path and not text:
                await send_message(session, chat_id, "❌ فیلم، عکس یا متن خبر را بفرستید:", kb_cancel())
                return

            if mode == "one_tap" and not vid_path:
                USER_STATE.pop(chat_id, None)
                await send_message(session, chat_id, "📦 در حال ساخت بسته کامل خبر...", kb_main_menu())
                spawn_bg_task(run_hook_render_job(session, chat_id, "one_tap", "", text, None, photo_path))
                return

            if mode == "video_studio" and not CONFIG.get("use_burnt_hook"):
                USER_STATE.pop(chat_id, None)
                await send_message(session, chat_id, "🎞️ در حال تدوین ویدئو...", kb_main_menu())
                spawn_bg_task(run_hook_render_job(session, chat_id, "video_studio", vid_path, text, None, photo_path))
                return

            await send_message(session, chat_id, "🔥 در حال طراحی پیشنهاد قلاب دوطبقه کاغذ سوخته...")
            l1, l2 = await generate_burnt_hook_texts(session, text, media_path=vid_path or photo_path or None, mime_type="video/mp4" if vid_path else "image/jpeg")
            state.update({"step": "confirm_hook", "vid_path": vid_path, "photo_path": photo_path, "caption": text, "hook": (l1, l2)})
            await send_message(
                session, chat_id,
                f"🔥 پیش‌نمایش قلاب دوطبقه کاغذ سوخته (۳ ثانیه اول):\n\n"
                f"🟨 سطر بالا (کرم): {l1}\n"
                f"🟥 سطر پایین (قرمز): {l2}\n\n"
                "اگر تایید است «✅ تایید و ساخت ویدئو» را بزنید یا دستی اصلاح کنید:",
                kb_hook_confirm(),
            )
            return

        if step == "confirm_hook":
            if text == BTN_HOOK_CONFIRM:
                USER_STATE.pop(chat_id, None)
                await send_message(session, chat_id, "⏳ در حال رندر نهایی ویدئو با قلاب کاغذ سوخته...", kb_main_menu())
                spawn_bg_task(run_hook_render_job(session, chat_id, mode, state["vid_path"], state["caption"], state["hook"], state.get("photo_path", "")))
                return
            if text == BTN_HOOK_REGEN:
                await send_message(session, chat_id, "🔄 در حال ساخت پیشنهاد جدید...")
                l1, l2 = await generate_burnt_hook_texts(session, state["caption"], variation=True)
                state["hook"] = (l1, l2)
                await send_message(session, chat_id, f"🔥 پیشنهاد جدید:\n🟨 سطر بالا: {l1}\n🟥 سطر پایین: {l2}", kb_hook_confirm())
                return
            if text == BTN_HOOK_EDIT:
                state["step"] = "edit_hook"
                await send_message(session, chat_id, "✏️ دو سطر قلاب را در ۲ خط جداگانه بفرستید (خط ۱ برای نوار کرم، خط ۲ برای نوار قرمز):", kb_cancel())
                return

        if step == "edit_hook":
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            if len(lines) >= 2:
                l1, l2 = lines[0], lines[1]
            else:
                l1, l2 = validate_and_balance_hook(text, "")
            state["hook"] = (l1, l2)
            state["step"] = "confirm_hook"
            await send_message(session, chat_id, f"✅ قلاب اصلاح شد:\n🟨 سطر بالا: {l1}\n🟥 سطر پایین: {l2}", kb_hook_confirm())
            return

    if mode == "clean_logo":
        if state["step"] == "wait_corner":
            cmap = {BTN_CORNER_TR: "tr", BTN_CORNER_TL: "tl", BTN_CORNER_BR: "br", BTN_CORNER_BL: "bl"}
            if text not in cmap:
                await send_message(session, chat_id, "❌ یکی از ۴ گوشه را از منوی پایین انتخاب کنید:", kb_corners())
                return
            state["corner"] = cmap[text]
            state["step"] = "wait_media"
            await send_message(session, chat_id, "📤 حالا عکس یا فیلم (زیر ۲۰ مگابایت) را بفرستید تا لوگو پاک شود:", kb_cancel())
            return
        corner = state["corner"]
        USER_STATE.pop(chat_id, None)
        if msg.get("video"):
            vid = msg["video"]
            if vid.get("file_size", 0) > 19.5 * 1024 * 1024:
                await send_message(session, chat_id, "⚠️ حجم ویدئو بالای ۲۰ مگابایت است.", kb_main_menu())
                return
            await send_message(session, chat_id, "🧹 در حال حذف لوگو از ویدئو...")
            vp = await download_tg_file(session, vid["file_id"], ".mp4")
            out_v = await asyncio.to_thread(clean_watermark_media_sync, vp, corner, True)
            await send_video_file(session, chat_id, out_v, caption="✅ لوگو با موفقیت پاک شد.", reply_markup=kb_main_menu())
        elif msg.get("photo"):
            await send_message(session, chat_id, "🧹 در حال حذف لوگو از عکس...")
            pp = await download_tg_file(session, msg["photo"][-1]["file_id"], ".jpg")
            out_p = await asyncio.to_thread(clean_watermark_media_sync, pp, corner, False)
            await send_photo_file(session, chat_id, out_p, caption="✅ لوگو با موفقیت پاک شد.", reply_markup=kb_main_menu())
        else:
            await send_message(session, chat_id, "❌ لطفاً عکس یا ویدئو بفرستید.", kb_main_menu())
        return

    if mode == "caption_active":
        USER_STATE.pop(chat_id, None)
        media_path, mime = None, None
        if msg.get("video"):
            vid = msg["video"]
            if vid.get("file_size", 0) > 19.5 * 1024 * 1024:
                await send_message(session, chat_id, "⚠️ حجم فیلم بالای ۲۰ مگابایت است.", kb_main_menu())
                return
            await send_message(session, chat_id, "🎥 در حال تحلیل فیلم و نگارش کپشن ۶ بخشی...")
            media_path = await download_tg_file(session, vid["file_id"], ".mp4")
            mime = vid.get("mime_type") or "video/mp4"
        elif msg.get("photo"):
            await send_message(session, chat_id, "🖼️ در حال تحلیل عکس و نگارش کپشن ۶ بخشی...")
            media_path = await download_tg_file(session, msg["photo"][-1]["file_id"], ".jpg")
            mime = "image/jpeg"
        elif msg.get("voice") or msg.get("audio"):
            aud = msg.get("voice") or msg.get("audio")
            await send_message(session, chat_id, "🎙️ در حال شنیدن فایل صوتی و نگارش کپشن ۶ بخشی...")
            media_path = await download_tg_file(session, aud["file_id"], ".ogg")
            mime = aud.get("mime_type") or "audio/ogg"
        elif text:
            await send_message(session, chat_id, f"✍️ در حال نگارش کپشن ۶ بخشی {BRAND_HANDLE}...")
        else:
            await send_message(session, chat_id, "❌ متن، عکس، ویس یا فیلم بفرستید.", kb_main_menu())
            return
        cap = await generate_editorial_caption(session, news_text=text, media_path=media_path, mime_type=mime)
        await send_caption_with_shield(session, chat_id, cap)
        first_hl = cap.splitlines()[0] if cap else text[:70]
        add_to_daily_items(first_hl, media_path if mime == "image/jpeg" else None, tag="خبر")
        return

    if mode == "shadowban_check":
        USER_STATE.pop(chat_id, None)
        if not text:
            await send_message(session, chat_id, "❌ متن را بفرستید.", kb_main_menu())
            return
        LAST_CAPTION[chat_id] = text
        hits = check_shadowban_words(text)
        if not hits:
            await send_message(session, chat_id, "✅ عالی! هیچ کلمه پرریسک و محدودیت‌زایی پیدا نشد.", kb_main_menu())
        else:
            lines = ["⚠️ کلمات حساس شناسایی‌شده:"]
            for w_s, alt in hits:
                lines.append(f"• «{w_s}» ← معادل ایمن: {alt}")
            lines.append("\nبرای اصلاح خودکار دکمه «✨ بازنویسی ایمن آخرین کپشن» را بزنید.")
            await send_message(session, chat_id, "\n".join(lines), kb_shadowban_actions())
        return


# ==================== مدیریت کلیک دکمه‌های شیشه‌ای صف جمع‌بندی ====================
async def handle_callback_query(session: aiohttp.ClientSession, cq: dict):
    cq_id = cq.get("id", "")
    from_id = str(cq.get("from", {}).get("id", ""))
    msg = cq.get("message") or {}
    chat_id = str(msg.get("chat", {}).get("id", ""))
    msg_id = msg.get("message_id")
    data = cq.get("data", "")

    if not is_admin(from_id):
        await tg_api(session, "answerCallbackQuery", {"callback_query_id": cq_id})
        return

    if data.startswith("di_ok:"):
        item_id = data.split(":", 1)[1]
        target = next((it for it in DAILY_ITEMS if it.get("id") == item_id), None)
        if not target:
            await tg_api(session, "answerCallbackQuery", {"callback_query_id": cq_id, "text": "این خبر در صف یافت نشد."})
            return
        target["exact_lock"] = True
        await tg_api(session, "answerCallbackQuery", {"callback_query_id": cq_id, "text": "✅ متن خبر تایید و قفل شد."})
        await tg_api(session, "editMessageText", {
            "chat_id": chat_id, "message_id": msg_id,
            "text": format_daily_item_card(target),
            "reply_markup": kb_daily_item_inline(item_id, approved=True),
        })
        return

    if data.startswith("di_edit:"):
        item_id = data.split(":", 1)[1]
        target = next((it for it in DAILY_ITEMS if it.get("id") == item_id), None)
        if not target:
            await tg_api(session, "answerCallbackQuery", {"callback_query_id": cq_id, "text": "این خبر در صف یافت نشد."})
            return
        USER_STATE[chat_id] = {"mode": "daily_edit_item", "item_id": item_id}
        await tg_api(session, "answerCallbackQuery", {"callback_query_id": cq_id, "text": "✏️ متن جدید خبر را بفرستید"})
        await send_message(
            session, chat_id,
            f"✏️ متن دقیق و نهایی این خبر را بفرستید تا جایگزین و قفل شود:\n\nمتن فعلی برای کپی سریع:\n{target['headline']}",
            {"inline_keyboard": [[{"text": "❌ انصراف از اصلاح", "callback_data": f"di_cancel:{item_id}"}]]},
        )
        return

    if data.startswith("di_cancel:"):
        USER_STATE[chat_id] = {"mode": "daily_collect"}
        await tg_api(session, "answerCallbackQuery", {"callback_query_id": cq_id, "text": "اصلاح لغو شد."})
        await tg_api(session, "editMessageText", {
            "chat_id": chat_id, "message_id": msg_id,
            "text": "❌ اصلاح لغو شد؛ خبر بعدی را بفرستید یا یکی از ۶ سبک را انتخاب کنید.",
        })
        return

    if data.startswith("di_del:"):
        item_id = data.split(":", 1)[1]
        target = next((it for it in DAILY_ITEMS if it.get("id") == item_id), None)
        if target:
            if target.get("photo") and os.path.exists(target["photo"]):
                try:
                    os.remove(target["photo"])
                except Exception:
                    pass
            DAILY_ITEMS.remove(target)
        if USER_STATE.get(chat_id, {}).get("item_id") == item_id:
            USER_STATE[chat_id] = {"mode": "daily_collect"}
        await tg_api(session, "answerCallbackQuery", {"callback_query_id": cq_id, "text": "🗑️ خبر از صف حذف شد."})
        await tg_api(session, "editMessageText", {
            "chat_id": chat_id, "message_id": msg_id,
            "text": f"🗑️ این خبر از صف جمع‌بندی حذف شد. (باقی‌مانده: {to_persian_digits(str(len(DAILY_ITEMS)))} خبر)",
        })
        return


# ==================== حلقه اصلی ربات ====================
async def main():
    if not BOT_TOKEN:
        print("ERROR: BOT_TOKEN is missing!")
        return

    boot_time = time.time()

    async with aiohttp.ClientSession() as session:
        await load_config_from_pin(session)

        if not should_keep_running(boot_time):
            print(f"Outside scheduled hours ({get_tehran_now().strftime('%H:%M')} Tehran). Exiting.")
            return

        await tg_api(session, "deleteWebhook", {"drop_pending_updates": False})
        await tg_api(session, "setMyCommands", {
            "commands": [
                {"command": "start", "description": "باز کردن منوی اصلی استودیو"},
                {"command": "menu", "description": "نمایش دکمه‌های منوی پایین"},
            ]
        })
        print(f"Studio Bot started at {get_tehran_now().strftime('%H:%M')} Tehran | RAQM={HAS_RAQM} | GeminiKeys={len(_get_gemini_tts_keys())}")

        offset = 0
        while should_keep_running(boot_time):
            try:
                now = get_tehran_now()
                today_key = now.strftime("%Y-%m-%d")
                if CONFIG.get("auto_daily_card") and ADMIN_ID and 9 <= now.hour <= 10 and CONFIG.get("last_occasion_date") != today_key:
                    CONFIG["last_occasion_date"] = today_key
                    await save_config_to_pin(session)
                    c_path, c_cap = await build_daily_occasion_card(session)
                    await send_photo_file(session, get_primary_admin(), c_path, caption=c_cap, reply_markup=kb_main_menu())

                url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
                params = {
                    "offset": offset,
                    "timeout": 25,
                    "allowed_updates": '["message","callback_query"]',
                }
                async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=35)) as resp:
                    if resp.status == 409:
                        await asyncio.sleep(3)
                        continue
                    if resp.status == 200:
                        data = await resp.json()
                        for update in data.get("result", []):
                            offset = update["update_id"] + 1
                            if "message" in update:
                                await handle_message(session, update["message"])
                            elif "callback_query" in update:
                                await handle_callback_query(session, update["callback_query"])
            except Exception as e:
                print(f"Loop error: {e}")
                await asyncio.sleep(4)

        if BG_TASKS:
            await asyncio.gather(*BG_TASKS, return_exceptions=True)

    shutil.rmtree(TMP_ROOT, ignore_errors=True)
    print(f"Studio Bot shift ended cleanly at {get_tehran_now().strftime('%H:%M')} Tehran.")


if __name__ == "__main__":
    asyncio.run(main())
