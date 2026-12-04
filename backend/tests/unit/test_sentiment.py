from types import SimpleNamespace

from app.core.config import Settings
from app.services.analysis.sentiment import (
    SentimentPrediction,
    analyze_sentiments,
    _classify_with_lexicon,
    _normalize_transformer_label,
    detect_categories,
)


def test_lexicon_classifier_handles_negation_and_balanced_opinions() -> None:
    assert _classify_with_lexicon("The checkout is not good").label == "negative"
    assert _classify_with_lexicon("Very good and really helpful").label == "positive"
    assert _classify_with_lexicon("Great speed but terrible support").label == "neutral"
    assert _classify_with_lexicon("The package arrived on Monday").label == "neutral"


def test_lexicon_neutral_without_polarity_reports_no_confidence() -> None:
    prediction = _classify_with_lexicon("The dashboard has three sections")

    assert prediction == SentimentPrediction(
        label="neutral",
        confidence=0.0,
        model_name="reviewintel-english-lexicon",
        model_version="1.0",
    )


def test_aspect_detection_only_returns_categories_with_matching_text() -> None:
    assert detect_categories("Checkout is slow, but customer support is helpful") == [
        "customer_support",
        "payment_transactions",
        "performance_speed",
    ]
    assert detect_categories("A pleasant afternoon") == []


def test_transformer_label_normalization_uses_model_label_map() -> None:
    assert _normalize_transformer_label("label_0", {"0": "NEGATIVE"}) == "negative"
    assert _normalize_transformer_label("positive", {}) == "positive"


def test_transformer_backend_keeps_low_confidence_output_neutral(monkeypatch) -> None:
    class FakeClassifier:
        model = SimpleNamespace(
            config=SimpleNamespace(
                id2label={0: "NEGATIVE", 1: "POSITIVE", 2: "NEUTRAL"},
                _commit_hash="abc123",
            )
        )

        def __call__(self, texts, **_kwargs):
            return [
                {"label": "POSITIVE", "score": 0.68},
                {"label": "NEGATIVE", "score": 0.91},
                {"label": "NEUTRAL", "score": 0.88},
            ]

    monkeypatch.setattr(
        "app.services.analysis.sentiment._load_transformers_pipeline",
        lambda _model_name: FakeClassifier(),
    )
    settings = Settings(
        sentiment_backend="transformers",
        sentiment_confidence_threshold=0.75,
    )

    predictions = analyze_sentiments(["unclear", "negative", "neutral"], settings)

    assert [prediction.label for prediction in predictions] == [
        "neutral",
        "negative",
        "neutral",
    ]
    assert all(prediction.model_version == "abc123" for prediction in predictions)
