"""Part 3: stronger Arabic text handling.

normalize()  - one spelling per letter (alef/hamza, yeh, teh marbuta, Persian/Urdu look-alikes, digits, stretched letters)
stem()       - rule-based light stemmer + a small lexicon of broken (irregular) plurals
conflate()   - data-driven second step used by Index: strips a one-letter clitic (ب ل ك ف و) ONLY when the
               remaining word really exists in the collection, so "بمتجه" meets "متجه" but "بحث" stays "بحث"
"""
import re
from functools import lru_cache

_MARKS = re.compile(r"[ً-ْٰـ]")            # tashkeel, dagger alef, tatweel
_MAP = str.maketrans({
    "إ": "ا", "أ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "ء", "ئ": "ء",      # hamza on a seat -> one hamza
    "ک": "ك", "ی": "ي", "ې": "ي", "ھ": "ه", "ہ": "ه", "ۀ": "ه", "گ": "ك", "پ": "ب", "چ": "ج", "ڤ": "ف", "ژ": "ز",
})
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_STRETCH = re.compile(r"(.)\1{2,}")                           # "الفهررررس" -> "الفهرس"

def digits(text):
    """Arabic-Indic / Persian digits -> ASCII (so a query typed with ٣ finds a document written with 3)."""
    return text.translate(_DIGITS)

def normalize(w):
    return _STRETCH.sub(r"\1", _MARKS.sub("", w).translate(_MAP))

# ---------------- stop words (compared after normalize) ----------------
STOP = {normalize(w) for w in """
في من على الى عن هذا هذه ذلك تلك هذان هؤلاء الذي التي الذين اللذين هو هي هم هن انا نحن انت ما ماذا لماذا متى اين كيف
مع او و ثم بل لكن حتى اذا اذ ان انه انها ان كان كانت كانوا ليس لا لم لن قد لقد كما ايضا فقط جدا اي لذلك عند عندما حيث هنا هناك
ذات ذو بين خلال دون عبر نحو لدى لدي تم يتم قبل بعد ضمن منذ اما امام
""".split()}

def is_stop(w):
    return w in STOP or (len(w) > 2 and w[0] in "وف" and w[1:] in STOP)      # "وهو" / "فهو" / "ولذلك"

# ---------------- stemmer ----------------
_FAMILY = ("وال", "بال", "كال", "فال", "لل", "ال")            # clitic + definite article
_KEEP_AL = ("الكترون",)                                         # ال belongs to the word (prefix match)
_KEEP_AL_WORDS = frozenset(("الان", "اليوم", "الله", "الف", "الاف"))   # ... and whole words
_KEEP_WA = frozenset(normalize(w) for w in """
وزن وسيط وثيقه وصف وقت وحده وجود وسيله واحد وظيفه وضع وصول واضح وارد وراثه وسط وعي وفره وقف وصله وجه ورق وثائق وصلات وزاره
""".split())
_SUF_PRON = ("هما", "كما", "ها", "هم", "هن", "كم", "كن", "نا")  # attached pronouns (need a longer word)
_SUF_INFL = (("ات", 5), ("ون", 6), ("ين", 6), ("ان", 6), ("يه", 5))   # (suffix, minimum word length)

def _rules(w):
    """Suffix / pattern rules on a word that has no prefix any more."""
    for s in _SUF_PRON:
        if len(w) >= 5 and len(w) - len(s) >= 3 and w.endswith(s): w = w[:-len(s)]; break
    if len(w) >= 6 and w[0] in "يت" and w.endswith(("ون", "وا")): w = w[1:-2]       # يبحثون / تبحثون -> بحث
    elif len(w) >= 5 and w.endswith("وا"): w = w[:-2]                                  # بحثوا -> بحث
    else:
        for s, n in _SUF_INFL:
            if len(w) >= n and w.endswith(s): w = w[:-len(s)]; break
    if len(w) >= 5 and w.endswith("ا") and not w.endswith("ما"): w = w[:-1]                                   # tanween alef: سريعا -> سريع
    if len(w) >= 4 and w[-1] in "هي": w = w[:-1]                                     # teh marbuta / nisba: شبكة -> شبك, شعاعي -> شعاع
    if len(w) >= 5 and w[-2] == "ي": w = w[:-2] + w[-1]                               # ترتيب -> ترتب, طويل -> طول
    return w

def _strip_prefix(w):
    keep = lambda x: x in _KEEP_AL_WORDS or x.startswith(_KEEP_AL)
    if keep(w): return w
    if len(w) > 4 and w[0] in "وف" and w[1:].startswith(_FAMILY) and not keep(w[1:]):
        w = w[1:]                                                                     # و/ف + ال...
    if keep(w): return w
    for pre in _FAMILY:
        if len(w) > len(pre) + 2 and w.startswith(pre): return w[len(pre):]
    if len(w) >= 4 and w[0] == "و" and w not in _KEEP_WA: return w[1:]                # وطول -> طول
    return w

# Broken plurals cannot be found by suffix rules. plural -> singular (spelling is normalised below).
_IRREGULAR_RAW = """
كتب:كتاب حروف:حرف جذور:جذر اوزان:وزن وثائق:وثيقة مفاتيح:مفتاح نماذج:نموذج نتائج:نتيجة خصائص:خاصية مصادر:مصدر عناصر:عنصر
اساليب:اسلوب اسباب:سبب انواع:نوع اشكال:شكل اوقات:وقت اوراق:ورقة فهارس:فهرس معايير:معيار مقاييس:مقياس قواميس:قاموس مفاهيم:مفهوم
جداول:جدول قوانين:قانون قواعد:قاعدة اجهزة:جهاز انظمة:نظام ابحاث:بحث بحوث:بحث رسائل:رسالة امثلة:مثال اسئلة:سؤال اجوبة:جواب
علوم:علم قيم:قيمة جمل:جملة صور:صورة دول:دولة حلول:حل اصول:اصل لغات:لغة اخطاء:خطا اسماء:اسم ارقام:رقم اعداد:عدد اجزاء:جزء
اسطر:سطر مراحل:مرحلة مهام:مهمة مواد:مادة مواقع:موقع مواضيع:موضوع حزم:حزمة روابط:رابط تقارير:تقرير تعاريف:تعريف مراجع:مرجع
مراكز:مركز طرق:طريقة طرائق:طريقة وسائل:وسيلة مسائل:مسالة قضايا:قضية ادلة:دليل عوامل:عامل ايام:يوم اعوام:عام سنوات:سنة شهور:شهر
بلدان:بلد عقول:عقل مدارس:مدرسة طلاب:طالب علماء:عالم زملاء:زميل اساتذة:استاذ افكار:فكرة اراء:راي ادوات:اداة اصوات:صوت
قوائم:قائمة سجلات:سجل صفحات:صفحة اطر:اطار ابعاد:بعد اتجاهات:اتجاه مجموعات:مجموعة شروط:شرط حدود:حد انماط:نمط اهداف:هدف
دروس:درس مقالات:مقالة مجلات:مجلة جرائد:جريدة محاضرات:محاضرة مؤتمرات:مؤتمر مختبرات:مختبر
"""
IRREGULAR = {}

def _add(plural, singular):
    IRREGULAR[normalize(plural)] = _rules(normalize(singular))

for _p in _IRREGULAR_RAW.split():
    _add(*_p.split(":"))

def add_irregular(plural, singular):
    """Teach the stemmer one more broken plural (clears the cache so tokens() sees it at once)."""
    _add(plural, singular); stem.cache_clear()

@lru_cache(maxsize=200000)
def stem(w):
    """w must be normalised. Returns the stem."""
    w = _strip_prefix(w)
    return IRREGULAR.get(w) or _rules(w)

# ---------------- collection-aware step ----------------
_CLITICS = "بلكفو"

def clitic_target(t, df):
    """t: an Arabic stem, df: {stem: document frequency} of the collection. Returns the shorter stem when t is
    'one stray clitic letter + a word that exists in the collection' (بمتجه -> متجه), else None.
    Safety: the shorter word must have 3+ letters and be at least as common as t, so كلمة (word) is never folded into لمّة (lemma)."""
    if len(t) >= 4 and t[0] in _CLITICS:
        r = t[1:]
        if r in df and df[r] >= df.get(t, 0): return r
    return None

def conflate(df):
    """{stem: shorter stem} for every Arabic stem of the collection that carries a stray clitic letter."""
    return {t: c for t in df if (c := clitic_target(t, df))}
