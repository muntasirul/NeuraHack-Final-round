from __future__ import annotations

from pathlib import Path
import unicodedata
import re
from typing import Any

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.config import MODEL_VERSION

INTENT_MODEL_PATH = (
    Path(__file__).resolve().parent / "models" / "intent_classifier.joblib"
)

_BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_WHITESPACE_RE = re.compile(r"\s+")

# Curated bilingual (Bangla, English, Banglish) training corpus for CPU-fast intent classification.
TRAINING_CORPUS: list[tuple[str, str]] = [
    # --- no_water ---
    ("ধানমন্ডি ২৭-এ পানি নেই", "no_water"),
    ("সকাল থেকে বাসায় এক ফোঁটা পানি নাই", "no_water"),
    ("বেড়িবাধে পানি আসে না পুরো রাত", "no_water"),
    ("মিরপুর ১০ এ দুদিন ধরে পানি সাপ্লাই বন্ধ", "no_water"),
    ("আমাদের লাইনে কোনো পানি আসছে না", "no_water"),
    ("রাস্তার কল একেবারে শুকনো, পানি নেই", "no_water"),
    ("মোহাম্মদপুরে পানি সাপ্লাই নেই সকাল থেকে", "no_water"),
    ("উত্তরা সেক্টর ৭ এ পানি নাই", "no_water"),
    ("যাত্রাবাড়ীতে আজ পানি আসেনি", "no_water"),
    ("কল ছাড়লে বাতাস বের হয় পানি নেই", "no_water"),
    ("Dhanmondi 27 no water", "no_water"),
    ("WASA line dry Dhanmondi 27", "no_water"),
    ("No water supply since last night", "no_water"),
    ("Tap is completely dry in Mirpur 10", "no_water"),
    ("Zero water coming from main line", "no_water"),
    ("Water supply cut off in our block", "no_water"),
    ("Line completely dry since morning", "no_water"),
    ("No drinking water in clinic tap", "no_water"),
    ("shokal theke bashay kono pani nei", "no_water"),
    ("amader area te pani ase na 2 din", "no_water"),
    ("tap khulle pani nai ekdom dry", "no_water"),
    ("wasa line bondho kono pani ashena", "no_water"),
    ("raat theke line e pani nai", "no_water"),
    ("mirpur block a te pani supply nai", "no_water"),
    ("pani ekdom bondho hoye gese", "no_water"),
    ("kono water asche na tap dry", "no_water"),
    # --- low_pressure ---
    ("মোহাম্মদপুর বেড়িবাধে পানির চাপ খুব কম", "low_pressure"),
    ("চাপ একদম কম", "low_pressure"),
    ("পানির ফোর্স অনেক কমে গেছে", "low_pressure"),
    ("কলে পানি খুব ধীরে ধীরে পড়ে", "low_pressure"),
    ("দোতলায় পানি উঠছে না চাপ কম", "low_pressure"),
    ("মোটর ছাড়া পানি ওঠে না চাপ খুব কম", "low_pressure"),
    ("সন্ধ্যার পর পানির প্রেসার কমে যায়", "low_pressure"),
    ("ট্যাংকি ভরতে অনেক সময় লাগে চাপ কম", "low_pressure"),
    ("Low pressure near Beribadh WASA line", "low_pressure"),
    ("low pressure dhanmondi", "low_pressure"),
    ("Very weak water flow in shower", "low_pressure"),
    ("Water only coming in a thin trickle", "low_pressure"),
    ("Pressure dropped sharply this evening", "low_pressure"),
    ("Water barely reaching second floor", "low_pressure"),
    ("Slow tap flow all afternoon", "low_pressure"),
    ("Line pressure is unusually weak today", "low_pressure"),
    ("Mirpur 10 e shower e pani kom", "low_pressure"),
    ("Dhanmondi road e matro trickle", "low_pressure"),
    ("panir chap khub kom bashay", "low_pressure"),
    ("tap e pani aste aste pore force kom", "low_pressure"),
    ("uporer floor e pani uthe na pressure kom", "low_pressure"),
    ("motor chara pani ashe na chap onek kom", "low_pressure"),
    ("pani khub slow asche shower e", "low_pressure"),
    ("bikel theke water pressure kome gese", "low_pressure"),
    # --- leak_burst ---
    ("রাস্তার পাশে মেইন পাইপ ফেটে পানি বের হচ্ছে", "leak_burst"),
    ("বেড়িবাধ রোডে পাইপ লিক হয়ে অনেক পানি নষ্ট হচ্ছে", "leak_burst"),
    ("মাটির নিচ থেকে ফোয়ারার মতো পানি উঠছে", "leak_burst"),
    ("ডিস্ট্রিবিউশন লাইন ফেটে রাস্তা ভিজে গেছে", "leak_burst"),
    ("পাইপের জয়েন্ট লিক করে সারারাত পানি পড়ছে", "leak_burst"),
    ("ওয়াসার বড় পাইপ ভেঙে গেছে", "leak_burst"),
    ("রাস্তায় পরিষ্কার পানি গড়িয়ে নষ্ট হচ্ছে", "leak_burst"),
    ("ভালভের পাশ থেকে অনবরত পানি লিক করছে", "leak_burst"),
    ("Main pipe burst on Johnson Road", "leak_burst"),
    ("Clean water gushing out from broken pipe", "leak_burst"),
    ("Major underground leak wasting water on street", "leak_burst"),
    ("Pipe joint leaking continuously near school", "leak_burst"),
    ("Water overflowing from cracked distribution main", "leak_burst"),
    ("Visible street leak near Mirpur 10 circle", "leak_burst"),
    ("Broken WASA main spraying water", "leak_burst"),
    ("Valve chamber leaking heavily since morning", "leak_burst"),
    ("main pipe fete rastay onek pani porche", "leak_burst"),
    ("pipe leak hoye shob pani noshto hocche", "leak_burst"),
    ("matir nich theke clean pani ber hocche", "leak_burst"),
    ("wasa pipe bhenge gese road e pani", "leak_burst"),
    ("joint theke continuous pani leak korche", "leak_burst"),
    ("rastar pashe pipe fata onek pani jachhe", "leak_burst"),
    ("pipe crack hoye pani gushing hocche", "leak_burst"),
    ("street e broken line theke pani waste", "leak_burst"),
    # --- waterlogging ---
    ("বৃষ্টির পর রাস্তায় হাঁটু সমান জলাবদ্ধতা", "waterlogging"),
    ("ড্রেন বন্ধ হয়ে এলাকায় পানি জমে আছে", "waterlogging"),
    ("গলিতে ময়লা পানি জমে যাতায়াত বন্ধ", "waterlogging"),
    ("নর্দমার পানি রাস্তায় উপচে জলাবদ্ধতা হয়েছে", "waterlogging"),
    ("Severe waterlogging on main avenue after rain", "waterlogging"),
    ("Street flooded due to blocked stormwater drain", "waterlogging"),
    ("Standing dirty drainage water blocking lane", "waterlogging"),
    ("Knee deep water logging in residential alley", "waterlogging"),
    ("bristir pore rastay jolaboddhota hoyeche", "waterlogging"),
    ("drain block hoye goli te pani jome ache", "waterlogging"),
    ("rastay drainage er pani jome geche", "waterlogging"),
    ("area flooded drainage overflow hocche", "waterlogging"),
    # --- general ---
    ("help dhanmondi water", "general"),
    ("ওয়াসা হেল্পলাইন নম্বর দরকার", "general"),
    ("পানির বিল সম্পর্কে জানতে চাই", "general"),
    ("মিটার চেক করার জন্য আবেদন", "general"),
    ("নতুন সংযোগের তথ্য চাই", "general"),
    ("আমাদের ওয়ার্ডে পানির অবস্থা জানান", "general"),
    ("Need WASA support contact for ward", "general"),
    ("Question about monthly water bill statement", "general"),
    ("Please check our building water meter", "general"),
    ("Requesting status update for Dhanmondi zone", "general"),
    ("wasa office er number lagbe", "general"),
    ("bill check korbo kibhabe", "general"),
    ("meter reading niye kotha bolte chai", "general"),
    ("area water update jante chai", "general"),
]

_CACHE: dict[str, Any] = {}


def _norm(text: str) -> str:
    nfc = unicodedata.normalize("NFC", text)
    ascii_digits = nfc.translate(_BANGLA_DIGITS)
    return _WHITESPACE_RE.sub(" ", ascii_digits).strip().lower()


def train_intent_classifier(
    save_path: Path | None = INTENT_MODEL_PATH,
) -> dict[str, Any]:
    """Train a lightweight CPU-fast TF-IDF (char_wb 2-5) + LogisticRegression intent model."""
    texts = [_norm(t) for t, _ in TRAINING_CORPUS]
    labels = [y for _, y in TRAINING_CORPUS]

    pipe = Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(2, 5),
                    sublinear_tf=True,
                    min_df=1,
                ),
            ),
            (
                "clf",
                LogisticRegression(
                    C=8.0,
                    max_iter=500,
                    random_state=2026,
                ),
            ),
        ]
    )
    pipe.fit(texts, labels)
    train_acc = float(pipe.score(texts, labels))

    bundle = {
        "pipeline": pipe,
        "classes": list(pipe.classes_),
        "model_version": MODEL_VERSION,
        "train_samples": len(texts),
        "train_accuracy": round(train_acc, 4),
    }

    if save_path is not None:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(bundle, save_path)

    _CACHE["bundle"] = bundle
    return bundle


def load_or_train_intent_classifier(
    model_path: Path = INTENT_MODEL_PATH,
) -> dict[str, Any]:
    cached = _CACHE.get("bundle")
    if cached is not None:
        return cached
    if model_path.exists():
        bundle = joblib.load(model_path)
        _CACHE["bundle"] = bundle
        return bundle
    return train_intent_classifier(save_path=model_path)


def predict_intent_proba(norm_text: str) -> tuple[str, float]:
    """Predict top intent label and probability using the trained multilingual classifier."""
    try:
        bundle = load_or_train_intent_classifier()
        pipe: Pipeline = bundle["pipeline"]
        probs = pipe.predict_proba([norm_text])[0]
        best_idx = int(probs.argmax())
        return str(pipe.classes_[best_idx]), float(probs[best_idx])
    except Exception:
        return "general", 0.0
