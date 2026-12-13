"""Language detection and every fixed bot message in Gujarati, Hindi and English.

Language codes use BCP-47 style: "gu-IN", "hi-IN", "en-IN".
"""

from __future__ import annotations

import re

GU, HI, EN = "gu-IN", "hi-IN", "en-IN"

LANGUAGE_NAMES = {
    GU: ("Gujarati", "Gujarati"),  # (language, script)
    HI: ("Hindi", "Devanagari"),
    EN: ("English", "Latin"),
}

# Reply buttons: id -> title. WhatsApp allows max 3 buttons, titles max 20 chars.
LANGUAGE_BUTTON_PREFIX = "lang:"
LANGUAGE_BUTTONS = [
    (f"{LANGUAGE_BUTTON_PREFIX}{GU}", "ગુજરાતી"),
    (f"{LANGUAGE_BUTTON_PREFIX}{HI}", "हिंदी"),
    (f"{LANGUAGE_BUTTON_PREFIX}{EN}", "English"),
]

# Words and phrases that re-open the language menu at any time.
LANGUAGE_COMMANDS = {
    "ભાષા", "भाषा", "bhasha", "bhaasha", "bhasa",
    "language", "lang", "menu", "મેનૂ", "मेनू", "reset",
}
LANGUAGE_PHRASES = {
    "change language", "language change", "change the language",
    "bhasha badlo", "bhasha change", "language menu",
    "ભાષા બદલો", "भाषा बदलो",
}

_LANG_SWITCH_ALIASES: dict[str, set[str]] = {
    GU: {"gujarati", "gujrati", "guj", "ગુજરાતી", "ગુજરાતીમાં", "ગુજરાતીમા", "गुजराती"},
    HI: {"hindi", "हिंदी", "हिन्दी", "હિન્દી"},
    EN: {"english", "inglish", "eng", "અંગ્રેજી", "અંગ્રેજીમાં", "अंग्रेजी"},
}
_SWITCH_FILLERS = {
    "in", "to", "set", "switch", "change", "reply", "answer", "respond", "speak",
    "talk", "voice", "audio", "please", "pls", "plz", "only", "language", "lang",
    "bhasha", "bhaasha", "bhasa", "ma", "me", "mein", "main", "aap", "aapo", "apo",
    "bolo", "bol", "batao", "bataiye", "karo", "kar", "do", "dijiye", "javab",
    "jawab", "javb", "mane", "the",
    "માં", "મા", "આપો", "આપ", "બોલો", "જવાબ", "ભાષા", "બદલો", "કરો", "મને",
    "में", "मे", "बोलो", "बताओ", "बताइए", "दो", "दीजिए", "जवाब", "भाषा", "बदलो", "करो",
}


def detect_script(text: str) -> str | None:
    """Guess the language from the script used.

    Gujarati letters (U+0A80–U+0AFF) -> gu-IN, Devanagari (U+0900–U+097F) -> hi-IN.
    Latin-only text returns None: it may be English *or* Hindi/Gujarati typed in
    English letters, so the caller should fall back to the saved language.
    """
    gujarati = sum(1 for ch in text if "\u0a80" <= ch <= "\u0aff")
    devanagari = sum(1 for ch in text if "\u0900" <= ch <= "\u097f")
    if gujarati == 0 and devanagari == 0:
        return None
    return GU if gujarati >= devanagari else HI


def normalize_language(code: str | None) -> str | None:
    """Map a speech-to-text language code to one we support (or None if unusable)."""
    if not code:
        return None
    base = code.split("-")[0].lower()
    if base == "gu":
        return GU
    if base == "en":
        return EN
    # Close Devanagari languages are usually a Hindi speaker being mis-detected.
    if base in {"hi", "mr", "ne", "mai", "sa", "doi", "ur"}:
        return HI
    return None


def is_language_command(text: str) -> bool:
    cleaned = re.sub(r"[\s\.\!\?।,]+", "", text).lower()
    if cleaned in LANGUAGE_COMMANDS:
        return True
    phrase = re.sub(r"[\.\!\?।,]+", " ", text).strip().lower()
    phrase = re.sub(r"\s+", " ", phrase)
    return phrase in LANGUAGE_PHRASES


def detect_language_switch(text: str) -> str | None:
    """Detect short explicit requests like 'Gujarati ma aap', 'hindi mein bolo', or 'English'."""
    tokens = re.findall(r"[\w\u0900-\u097f\u0a80-\u0aff]+", text.lower())
    if not tokens or len(tokens) > 7:
        return None
    matched_langs: set[str] = set()
    for tok in tokens:
        lang_hit = next((code for code, words in _LANG_SWITCH_ALIASES.items() if tok in words), None)
        if lang_hit is not None:
            matched_langs.add(lang_hit)
        elif tok not in _SWITCH_FILLERS:
            return None
    return next(iter(matched_langs)) if len(matched_langs) == 1 else None


def language_from_button(button_id: str) -> str | None:
    if not button_id.startswith(LANGUAGE_BUTTON_PREFIX):
        return None
    code = button_id[len(LANGUAGE_BUTTON_PREFIX):]
    return code if code in LANGUAGE_NAMES else None


# ── Fixed messages ──────────────────────────────────────────────────────────
# Messages use gender-neutral addressing for the farmer ("ખેડૂત મિત્ર", "किसान मित्र", "farmer friend").

CHOOSE_LANGUAGE = (
    "નમસ્તે મિત્રો! હું કૃષિ મિત્ર છું. 🙏\n"
    "नमस्ते मित्रों! मैं कृषि मित्र हूँ।\n"
    "Namaste friends! I am Krishi Mitra.\n\n"
    "તમારી ભાષા પસંદ કરો\n"
    "अपनी भाषा चुनिए\n"
    "Choose your language"
)

CHOOSE_LANGUAGE_FOR_PHOTO = (
    "તમારો ફોટો મળી ગયો છે! 🙏 અવાજમાં જવાબ સાંભળવા તમારી ભાષા પસંદ કરો:\n"
    "आपकी फ़ोटो मिल गई है! आवाज़ में जवाब सुनने के लिए अपनी भाषा चुनिए:\n"
    "Photo received! Choose your language to hear the voice answer:"
)

MESSAGES: dict[str, dict[str, str]] = {
    "welcome": {
        GU: (
            "નમસ્તે મિત્રો! 🙏 હું કૃષિ મિત્ર છું.\n"
            "ખેતી, પશુપાલન, હવામાન કે બજાર ભાવ વિશે મને કંઈ પણ પૂછો.\n"
            "તમે લખીને, વોઇસ મેસેજમાં બોલીને કે પાકનો ફોટો મોકલીને પૂછી શકો છો.\n"
            "ભાષા બદલવા માટે \"ભાષા\" લખો."
        ),
        HI: (
            "नमस्ते मित्रों! 🙏 मैं कृषि मित्र हूँ।\n"
            "खेती, पशुपालन, मौसम या मंडी भाव के बारे में मुझसे कुछ भी पूछिए।\n"
            "आप लिखकर, वॉइस मैसेज में बोलकर या फसल की फोटो भेजकर पूछ सकते हैं।\n"
            "भाषा बदलने के लिए \"भाषा\" लिखिए।"
        ),
        EN: (
            "Namaste friends! 🙏 I am Krishi Mitra.\n"
            "Ask me anything about farming, animals, weather or market prices.\n"
            "You can type, send a voice message, or send a photo of your crop.\n"
            "To change the language, type \"language\"."
        ),
    },
    "limit_reached": {
        GU: (
            "ખેડૂત મિત્ર, આજે તમે ઘણા પ્રશ્નો પૂછ્યા છે અને આજની મર્યાદા પૂરી થઈ ગઈ છે. "
            "કાલે ફરી પૂછજો. 🙏\n"
            "તાત્કાલિક મદદ માટે કિસાન કોલ સેન્ટર 1800-180-1551 પર ફોન કરો."
        ),
        HI: (
            "किसान मित्र, आज आपने बहुत सवाल पूछे हैं और आज की सीमा पूरी हो गई है। "
            "कल फिर से पूछिए। 🙏\n"
            "ज़रूरी मदद के लिए किसान कॉल सेंटर 1800-180-1551 पर फ़ोन कीजिए।"
        ),
        EN: (
            "Farmer friend, you have asked many questions today and today's limit is reached. "
            "Please ask again tomorrow. 🙏\n"
            "For urgent help, call the Kisan Call Centre on 1800-180-1551."
        ),
    },
    "error": {
        GU: "માફ કરજો, અત્યારે થોડી તકલીફ છે. થોડી વાર પછી ફરી મોકલજો. 🙏",
        HI: "माफ़ कीजिए, अभी थोड़ी दिक्कत आ रही है। थोड़ी देर बाद फिर से भेजिए। 🙏",
        EN: "Sorry, something went wrong on my side. Please send it again in a little while. 🙏",
    },
    "unsupported": {
        GU: "માફ કરજો, હું ફક્ત લખેલો મેસેજ, વોઇસ મેસેજ અને ફોટો સમજી શકું છું. 🙏",
        HI: "माफ़ कीजिए, मैं सिर्फ़ लिखा हुआ मैसेज, वॉइस मैसेज और फोटो समझ सकती हूँ। 🙏",
        EN: "Sorry, I can only understand text, voice messages and photos. 🙏",
    },
    "voice_too_long": {
        GU: (
            "ખેડૂત મિત્ર, આ વોઇસ મેસેજ બહુ લાંબો છે. "
            "કૃપા કરીને {limit} સેકન્ડથી ટૂંકો મેસેજ મોકલો, અથવા પ્રશ્ન નાના ભાગમાં પૂછો. 🙏"
        ),
        HI: (
            "किसान मित्र, यह वॉइस मैसेज बहुत लंबा है। "
            "कृपया {limit} सेकंड से छोटा मैसेज भेजिए, या सवाल छोटे हिस्सों में पूछिए। 🙏"
        ),
        EN: (
            "Farmer friend, this voice message is too long. "
            "Please send one shorter than {limit} seconds, or ask in smaller parts. 🙏"
        ),
    },
    "voice_unclear": {
        GU: "માફ કરજો, તમારો અવાજ બરાબર સંભળાયો નહીં. ફોન મોં પાસે રાખીને ફરી બોલજો. 🙏",
        HI: "माफ़ कीजिए, आपकी आवाज़ ठीक से सुनाई नहीं दी। फ़ोन मुँह के पास रखकर फिर से बोलिए। 🙏",
        EN: "Sorry, I could not hear you clearly. Please hold the phone close and speak again. 🙏",
    },
    "language_switched": {
        GU: (
            "ખેડૂત મિત્ર, ભાષા ગુજરાતી સેટ થઈ ગઈ છે! 🙏\n"
            "હવે હું ગુજરાતીમાં જ જવાબ આપીશ. તમે તમારો પ્રશ્ન કે પાકનો ફોટો મોકલી શકો છો."
        ),
        HI: (
            "किसान मित्र, भाषा हिंदी सेट हो गई है! 🙏\n"
            "अब मैं हिंदी में ही जवाब दूँगी। आप अपना सवाल या फसल की फ़ोटो भेज सकते हैं।"
        ),
        EN: (
            "Farmer friend, your language is now set to English! 🙏\n"
            "I will reply in English from now on. You can send your question or crop photo."
        ),
    },
}


def message(key: str, lang: str, **fmt: object) -> str:
    """Return a fixed message in `lang` (falls back to Gujarati)."""
    texts = MESSAGES[key]
    text = texts.get(lang) or texts[GU]
    return text.format(**fmt) if fmt else text
