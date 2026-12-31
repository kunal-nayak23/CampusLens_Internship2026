"""Small text helpers shared by fact lookup, lexical search and the grounding check.

Includes a modest, explicit Hindi / Hinglish -> English keyword map so that common campus
questions written in Hindi or Hinglish still match English documents even when Gemini is
not available to rewrite the query. It only maps words; it never adds facts.
"""
import re
import unicodedata

STOPWORDS = set("""
a an the of for to in on at by is are was were be been and or with from as this that these those it its
what which who whom whose when where how why do does did can could will would should may might
i me my we our you your he she they them their there here please tell about give show
any all some much many more most kya hai hain ka ki ke ko se me mein mujhe muje batao bataye bataiye
kitni kitna kitne kab kaha kahan kaun kaise aur ya bhi tha thi the hoga hogi
""".split())

# Hindi (Devanagari) and Hinglish words -> English search words.
HINGLISH = {
    "fees": "fee", "fess": "fee", "shulk": "fee", "फीस": "fee", "शुल्क": "fee",
    "chhatravritti": "scholarship", "chatravritti": "scholarship", "छात्रवृत्ति": "scholarship",
    "scholership": "scholarship", "scolarship": "scholarship",
    "hostal": "hostel", "chhatravas": "hostel", "छात्रावास": "hostel", "हॉस्टल": "hostel", "होस्टल": "hostel",
    "pustakalay": "library", "पुस्तकालय": "library", "लाइब्रेरी": "library", "libary": "library",
    "pariksha": "examination exam", "परीक्षा": "examination exam", "इम्तिहान": "examination exam",
    "shikayat": "grievance complaint", "शिकायत": "grievance complaint",
    "pravesh": "admission", "प्रवेश": "admission", "दाखिला": "admission", "dakhila": "admission",
    "samay": "timings time", "समय": "timings time", "timing": "timings", "टाइमिंग": "timings",
    "khulta": "open timings", "khulti": "open timings", "band": "close timings",
    "pata": "address", "पता": "address", "sampark": "contact", "संपर्क": "contact",
    "number": "phone contact", "nambar": "phone contact", "email": "email contact",
    "vibhag": "department", "विभाग": "department", "karyalay": "office", "कार्यालय": "office",
    "kamra": "room", "कमरा": "room", "manzil": "floor", "मंजिल": "floor",
    "imarat": "building", "इमारत": "building", "bhavan": "building", "भवन": "building",
    "last": "deadline last", "antim": "deadline", "अंतिम": "deadline", "tareekh": "date", "tarikh": "date",
    "तारीख": "date", "taarikh": "date",
    "niyam": "rules", "नियम": "rules", "yogyata": "eligibility", "योग्यता": "eligibility",
    "kitab": "book", "किताब": "book", "jurmana": "fine", "जुर्माना": "fine", "fine": "fine",
    "ladkiyon": "girls", "ladkon": "boys", "लड़कियों": "girls", "लड़कों": "boys",
}

# Common campus abbreviations, expanded so "CSE" also matches "Computer Science and Engineering".
ABBREVIATIONS = {
    "cse": "cse computer science engineering", "it": "information technology", "ece": "ece electronics communication",
    "ee": "electrical", "eee": "electrical electronic", "mech": "mechanical", "civ": "civil",
    "ai": "ai artificial intelligence", "ml": "ml machine learning", "aiml": "ai ml artificial intelligence machine learning",
    "hod": "hod head department", "coe": "coe controller examinations", "vc": "vice chancellor",
    "sgrc": "sgrc grievance redressal committee", "ews": "ews economically weaker section",
}


def fold(text: str) -> str:
    """Lowercase, normalise unicode and join dotted abbreviations (B.Tech -> btech)."""
    text = unicodedata.normalize("NFKC", text or "").lower()
    text = re.sub(r"\b([a-z])\.(?=[a-z])", r"\1", text)  # b.tech -> btech, m.b.a -> mba
    return text


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+|[ऀ-ॿ]+", fold(text))


def expand_query(text: str) -> str:
    """Add English equivalents for Hindi/Hinglish words and expand abbreviations."""
    out = []
    for t in tokens(text):
        out.append(t)
        if t in HINGLISH:
            out.extend(HINGLISH[t].split())
        if t in ABBREVIATIONS:
            out.extend(ABBREVIATIONS[t].split())
    return " ".join(out)


def content_tokens(text: str) -> list[str]:
    return [t for t in tokens(expand_query(text)) if t not in STOPWORDS and (len(t) > 1 or t.isdigit())]


def has_devanagari(text: str) -> bool:
    return bool(re.search(r"[ऀ-ॿ]", text or ""))


def indian_rupees(value: int | None) -> str:
    """3210250 -> '32,10,250' (Indian digit grouping, as RBU documents write amounts)."""
    if value is None:
        return ""
    s = str(int(value))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups) + "," + tail
