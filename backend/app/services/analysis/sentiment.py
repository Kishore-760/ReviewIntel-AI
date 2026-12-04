import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from importlib import import_module
from typing import Any

from app.core.config import Settings, get_settings

TOKEN_PATTERN = re.compile(r"[a-z]+(?:'[a-z]+)?")
NEGATIONS = {"not", "no", "never", "neither", "hardly", "isn't", "wasn't", "doesn't", "don't", "can't", "cannot"}
INTENSIFIERS = {"very": 1.5, "really": 1.4, "extremely": 1.8, "highly": 1.5, "slightly": 0.6}
LEXICON: dict[str, float] = {
    "amazing": 2.0, "awesome": 1.8, "best": 1.8, "brilliant": 1.8, "buggy": -1.6,
    "broken": -1.8, "confusing": -1.2, "convenient": 1.1, "disappointed": -1.5,
    "easy": 1.0, "excellent": 1.8, "fast": 1.0, "frustrating": -1.5, "good": 1.0,
    "great": 1.4, "happy": 1.2, "helpful": 1.2, "horrible": -2.0, "impossible": -1.7,
    "laggy": -1.5, "love": 1.6, "poor": -1.2, "quick": 0.9, "reliable": 1.2,
    "slow": -1.0, "smooth": 1.2, "terrible": -2.0, "unusable": -2.0,
    "useful": 1.0, "waste": -1.6, "worst": -2.0,
}

ASPECT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "user_interface": ("interface", "ui", "layout", "design", "screen", "button", "visual"),
    "user_experience": ("experience", "easy to use", "difficult to use", "user friendly", "confusing"),
    "login_registration": ("login", "log in", "sign in", "sign up", "registration", "password", "account"),
    "performance_speed": ("performance", "slow", "fast", "speed", "lag", "loading", "crash", "freeze"),
    "payment_transactions": ("payment", "checkout", "transaction", "refund", "billing", "charge", "checkout"),
    "features_functionality": ("feature", "functionality", "option", "capability", "tool"),
    "customer_support": ("support", "customer service", "help desk", "agent", "response time"),
    "security_privacy": ("security", "privacy", "data breach", "personal data", "secure"),
    "pricing": ("price", "pricing", "cost", "expensive", "cheap", "subscription", "fee"),
    "reliability": ("reliable", "reliability", "outage", "downtime", "unstable", "consistent"),
}


@dataclass(frozen=True)
class SentimentPrediction:
    label: str
    confidence: float
    model_name: str
    model_version: str


def get_model_info(settings: Settings | None = None) -> dict[str, str]:
    selected = settings or get_settings()
    if selected.sentiment_backend == "lexicon":
        return {"model_name": "reviewintel-english-lexicon", "model_version": "1.0"}
    if selected.sentiment_backend == "transformers":
        return {"model_name": selected.sentiment_model_name, "model_version": "configured"}
    raise ValueError(f"Unsupported sentiment backend: {selected.sentiment_backend}")


def analyze_sentiments(
    texts: Sequence[str],
    settings: Settings | None = None,
) -> list[SentimentPrediction]:
    selected = settings or get_settings()
    if selected.sentiment_backend == "lexicon":
        return [_classify_with_lexicon(text) for text in texts]
    if selected.sentiment_backend == "transformers":
        return _classify_with_transformers(texts, selected)
    raise ValueError(f"Unsupported sentiment backend: {selected.sentiment_backend}")


def detect_categories(text: str) -> list[str]:
    normalized_text = " ".join(text.casefold().split())
    return sorted(
        name
        for name, phrases in ASPECT_KEYWORDS.items()
        if any(_contains_phrase(normalized_text, phrase) for phrase in phrases)
    )


def _contains_phrase(text: str, phrase: str) -> bool:
    normalized_phrase = " ".join(phrase.casefold().split())
    return re.search(rf"(?<!\w){re.escape(normalized_phrase)}(?!\w)", text) is not None


def _classify_with_lexicon(text: str) -> SentimentPrediction:
    tokens = TOKEN_PATTERN.findall(text.casefold())
    weighted_scores: list[float] = []
    for index, token in enumerate(tokens):
        score = LEXICON.get(token)
        if score is None:
            continue
        if any(previous in NEGATIONS for previous in tokens[max(0, index - 3):index]):
            score *= -1
        if index > 0:
            score *= INTENSIFIERS.get(tokens[index - 1], 1.0)
        weighted_scores.append(score)

    if not weighted_scores:
        return SentimentPrediction("neutral", 0.0, "reviewintel-english-lexicon", "1.0")

    score = sum(weighted_scores)
    strength = min(1.0, abs(score) / sum(abs(value) for value in weighted_scores))
    if score > 0 and strength >= 0.2:
        label = "positive"
    elif score < 0 and strength >= 0.2:
        label = "negative"
    else:
        label = "neutral"
    return SentimentPrediction(label, round(strength, 4), "reviewintel-english-lexicon", "1.0")


def _classify_with_transformers(
    texts: Sequence[str],
    settings: Settings,
) -> list[SentimentPrediction]:
    classifier = _load_transformers_pipeline(settings.sentiment_model_name)
    model_config = classifier.model.config
    id_to_label: dict[str, str] = {
        str(key): str(value).casefold() for key, value in model_config.id2label.items()
    }
    revision = getattr(model_config, "_commit_hash", None) or "main"
    predictions: list[SentimentPrediction] = []
    for start in range(0, len(texts), 32):
        batch = texts[start:start + 32]
        outputs: Any = classifier(
            list(batch),
            batch_size=16,
            truncation=True,
            max_length=512,
        )
        if not isinstance(outputs, list) or len(outputs) != len(batch):
            raise RuntimeError("The configured sentiment model returned an invalid response.")
        for output in outputs:
            raw_label = str(output["label"]).casefold()
            score = float(output["score"])
            mapped_label = _normalize_transformer_label(raw_label, id_to_label)
            if mapped_label not in {"positive", "negative", "neutral"}:
                raise ValueError(
                    "The configured model must expose positive, negative, or neutral sentiment labels."
                )
            label = (
                "neutral"
                if mapped_label != "neutral" and score < settings.sentiment_confidence_threshold
                else mapped_label
            )
            predictions.append(
                SentimentPrediction(label, round(score, 4), settings.sentiment_model_name, revision)
            )
    return predictions


def _normalize_transformer_label(raw_label: str, id_to_label: dict[str, str]) -> str:
    label = id_to_label.get(raw_label.removeprefix("label_"), raw_label).casefold()
    if "positive" in label:
        return "positive"
    if "negative" in label:
        return "negative"
    if "neutral" in label:
        return "neutral"
    return label


@lru_cache(maxsize=2)
def _load_transformers_pipeline(model_name: str) -> Any:
    try:
        transformers = import_module("transformers")
    except ModuleNotFoundError as exc:
        if exc.name != "transformers":
            raise
        raise RuntimeError(
            "The Transformers backend is not installed. Install backend/requirements-ml.txt or select the lexicon backend."
        ) from exc
    return transformers.pipeline(
        "text-classification",
        model=model_name,
        tokenizer=model_name,
        device=-1,
    )
