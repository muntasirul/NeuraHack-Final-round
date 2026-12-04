from __future__ import annotations

from pathlib import Path
import unicodedata
import re
from typing import Any

import joblib
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import FeatureUnion, Pipeline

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
    ("পল্লবীতে সকাল থেকে কলে এক ফোঁটাও পানি নেই", "no_water"),
    ("মতিঝিল অফিসে দুপুর থেকে পানি সরবরাহ বন্ধ", "no_water"),
    ("জনসন রোডে আজ একদম পানি আসেনি", "no_water"),
    ("কদমতলীতে তিন দিন ধরে পানির লাইন শুকনো", "no_water"),
    ("বাসার রিজার্ভ ট্যাংক খালি, ওয়াসার পানি নেই", "no_water"),
    ("Not a single drop of water in Uttara Sector 7", "no_water"),
    ("Complete water outage in Mirpur 12 Pallabi", "no_water"),
    ("Overhead tank empty, WASA supply stopped", "no_water"),
    ("Hospital ward has zero running water today", "no_water"),
    ("No water flow at all since yesterday night", "no_water"),
    ("pallabi te shokal theke ekdom pani nai", "no_water"),
    ("motijheel building e water supply cut", "no_water"),
    ("johnson road e wasa line completely dry", "no_water"),
    ("jatrabari te 24 ghonta pani nai", "no_water"),
    ("bashar tank faka pani aschei na", "no_water"),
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
    ("মিরপুর ১২-তে পানির প্রেসার অনেক কমে গেছে", "low_pressure"),
    ("ক্লিনিকে পানির চাপ কম থাকায় সমস্যা হচ্ছে", "low_pressure"),
    ("উত্তরায় সকালে পানির ফ্লো খুব দুর্বল", "low_pressure"),
    ("নিচতলায়ও পানি ধীরে পড়ছে, চাপ নেই বললেই চলে", "low_pressure"),
    ("স্কুলের কলে পানির বেগ অনেক কম", "low_pressure"),
    ("Extremely low water pressure in Mirpur Block A", "low_pressure"),
    ("Tap pressure dropped badly near Beribadh", "low_pressure"),
    ("Weak trickle from WASA line all morning", "low_pressure"),
    ("Pump cannot pull water due to low line pressure", "low_pressure"),
    ("Reduced flow in upper floors of Dhanmondi", "low_pressure"),
    ("mirpur 10 e panir force ekdom low", "low_pressure"),
    ("dhanmondi 27 e pressure drop koreche", "low_pressure"),
    ("beribadh area te tap e khub aste pani pore", "low_pressure"),
    ("uttara te panir chap onek kome geche", "low_pressure"),
    ("flow khub weak, tank bhorti hocche na", "low_pressure"),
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
    ("ধানমন্ডি ২৭ নম্বর রোডে মেইন লাইন ফেটে পানি বের হচ্ছে", "leak_burst"),
    ("মিরপুর ১০ গোলচত্বরের কাছে মাটির নিচ থেকে পরিষ্কার পানি উঠছে", "leak_burst"),
    ("মোহাম্মদপুর বেড়িবাধে পানির পাইপ লিক হয়ে রাস্তা ভেসে যাচ্ছে", "leak_burst"),
    ("জলাবদ্ধতা না, ওয়াসার পাইপ ফেটে পরিষ্কার পানি নষ্ট হচ্ছে", "leak_burst"),
    ("স্কুলের গেটের সামনে আন্ডারগ্রাউন্ড পাইপ লিক করছে", "leak_burst"),
    ("হাসপাতালের পাশের গলিতে মেইন ভালভ ফেটে পানি ছুটছে", "leak_burst"),
    ("Underground WASA main ruptured near Mirpur 10", "leak_burst"),
    ("Fresh potable water gushing out of cracked road pipe", "leak_burst"),
    ("Heavy continuous pipe leakage wasting clean water", "leak_burst"),
    ("Distribution pipe burst flooding street with clean water", "leak_burst"),
    ("Not rainwater, clean drinking water leaking from burst main", "leak_burst"),
    ("Supply pipe fractured outside primary school gate", "leak_burst"),
    ("jolaboddhota na, main pipe fete porishkar pani porche", "leak_burst"),
    ("beribadh road e underground pipe leak hoye pani waste", "leak_burst"),
    ("mirpur 10 e wasa line fete foyarar moto pani uthche", "leak_burst"),
    ("clinic er shamne pipe joint bhenge continuous leak", "leak_burst"),
    ("rastay clean pani ber hocche pipe crack theke", "leak_burst"),
    ("valve chamber fete boro leak hoyeche", "leak_burst"),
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
    ("ভারী বৃষ্টির কারণে প্রধান সড়কে জলাবদ্ধতা", "waterlogging"),
    ("সুয়ারেজ লাইন জ্যাম হয়ে নোংরা পানি জমে আছে", "waterlogging"),
    ("মুষলধারে বৃষ্টির পর গলিতে কোমর সমান পানি", "waterlogging"),
    ("ম্যানহোল উপচে ড্রেনের ময়লা পানি রাস্তায়", "waterlogging"),
    ("Heavy monsoon rain caused severe street waterlogging", "waterlogging"),
    ("Stormwater sewer clogged, dirty water stagnating", "waterlogging"),
    ("Manhole overflowing with sewage after rainfall", "waterlogging"),
    ("Rainwater pooling on low-lying road near market", "waterlogging"),
    ("bhari bristir por rastay komor shoman pani", "waterlogging"),
    ("sewerage drain jam hoye moyla pani jome ache", "waterlogging"),
    ("manhole upche dirty drain water road e", "waterlogging"),
    ("monsoon rain er por street waterlogged", "waterlogging"),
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
    ("এই মাসের পানির বিলের কপি কোথায় পাবো", "general"),
    ("নতুন মিটার বসানোর নিয়ম জানতে চাই", "general"),
    ("ওয়াসার কাস্টমার কেয়ার সময়সূচী কি", "general"),
    ("আমাদের এলাকায় কখন পানি ছাড়া হয়", "general"),
    ("How do I pay my Dhaka WASA water bill online", "general"),
    ("Schedule for water supply hours in Gulshan zone", "general"),
    ("Applying for a new residential water meter connection", "general"),
    ("Customer service helpline hours for billing inquiry", "general"),
    ("wasa bill online e kivabe pay korbo", "general"),
    ("notun water connection er form kothay pabo", "general"),
    ("dhaka wasa helpline number ta din", "general"),
    ("amader zone e water supply schedule ki", "general"),
]

_CACHE: dict[str, Any] = {}


def _norm(text: str) -> str:
    nfc = unicodedata.normalize("NFC", text)
    ascii_digits = nfc.translate(_BANGLA_DIGITS)
    return _WHITESPACE_RE.sub(" ", ascii_digits).strip().lower()


def _make_base_pipeline() -> Pipeline:
    return Pipeline(
        [
            (
                "features",
                FeatureUnion(
                    [
                        (
                            "char",
                            TfidfVectorizer(
                                analyzer="char_wb",
                                ngram_range=(2, 5),
                                sublinear_tf=True,
                                min_df=1,
                            ),
                        ),
                        (
                            "word",
                            TfidfVectorizer(
                                analyzer="word",
                                ngram_range=(1, 2),
                                token_pattern=r"(?u)\b\w+\b",
                                sublinear_tf=True,
                                min_df=1,
                            ),
                        ),
                    ]
                ),
            ),
            (
                "clf",
                CalibratedClassifierCV(
                    estimator=LogisticRegression(
                        C=6.0,
                        max_iter=500,
                        random_state=2026,
                    ),
                    cv=5,
                    method="sigmoid",
                ),
            ),
        ]
    )


def train_intent_classifier(
    save_path: Path | None = INTENT_MODEL_PATH,
) -> dict[str, Any]:
    """Train a calibrated bilingual TF-IDF (char_wb 2-5) + LogisticRegression intent model with 5-fold CV."""
    texts = [_norm(t) for t, _ in TRAINING_CORPUS]
    labels = [y for _, y in TRAINING_CORPUS]

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=2026)
    oof_preds = cross_val_predict(_make_base_pipeline(), texts, labels, cv=skf)
    cv5_acc = float(accuracy_score(labels, oof_preds))
    cv5_macro_f1 = float(f1_score(labels, oof_preds, average="macro"))

    pipe = _make_base_pipeline()
    pipe.fit(texts, labels)
    train_acc = float(pipe.score(texts, labels))

    bundle = {
        "pipeline": pipe,
        "classes": list(pipe.classes_),
        "model_version": MODEL_VERSION,
        "train_samples": len(texts),
        "train_accuracy": round(train_acc, 4),
        "cv5_accuracy": round(cv5_acc, 4),
        "cv5_macro_f1": round(cv5_macro_f1, 4),
        "calibration": "5-fold Platt sigmoid (CalibratedClassifierCV)",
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
    """Predict top intent label and calibrated probability using the trained multilingual classifier."""
    try:
        bundle = load_or_train_intent_classifier()
        pipe: Pipeline = bundle["pipeline"]
        probs = pipe.predict_proba([norm_text])[0]
        best_idx = int(probs.argmax())
        return str(pipe.classes_[best_idx]), float(probs[best_idx])
    except Exception:
        return "general", 0.0


def predict_intent_distribution(raw_text: str) -> dict[str, float]:
    """Return calibrated probability distribution across all 5 intents for live UI preview."""
    try:
        bundle = load_or_train_intent_classifier()
        pipe: Pipeline = bundle["pipeline"]
        norm = _norm(raw_text)
        probs = pipe.predict_proba([norm])[0]
        return {
            str(cls): round(float(p), 4)
            for cls, p in sorted(
                zip(pipe.classes_, probs), key=lambda x: -x[1]
            )
        }
    except Exception:
        return {"general": 1.0}
