"""Word cloud and themes clean-up (explore._merged_topics, filters.WORDS)."""

from app.analytics import filters as af
from app.analytics.stopwords import STOPWORDS
from app.modules.analytics.explore import _merged_topics


def test_topics_merged_and_cleaned():
    rows = [("Algérie", "positive", 5), ("algerie", "negative", 1), ("Cevital", "neutral", 9),
            ("Prix de l'huile", "negative", 3), ("prix de l'huile", "negative", 1),
            ("Prix de l’huile", "positive", 1), ("Fermeture d'usine", "negative", 2),
            (None, "x", 4)]
    out = _merged_topics(rows, {"cevital"})
    assert set(out) == {"Prix de l'huile", "Fermeture d'usine"}
    assert sum(out["Prix de l'huile"].values()) >= 4


def test_word_cloud_noise():
    for w in ("commentaire", "réponse", "هنا", "ولا", "والو", "comment", "autres"):
        assert w in STOPWORDS
    # Scanner titles ("Commentaire de <name>") and the author's name are not words of the text.
    assert "collection_method = 'scanner'" in af.WORDS and "m.publisher" in af.WORDS
