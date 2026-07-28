"""
Tests for kazikmi.processing.nlp_extractor module.
"""

import pytest

from kazikmi.processing.nlp_extractor import DescriptionAnalyzer


@pytest.fixture
def analyzer():
    return DescriptionAnalyzer()


class TestPositiveSignals:
    def test_boyasiz(self, analyzer):
        r = analyzer.analyze("Aracımız boyasızdır.")
        assert r.signals.get("boyasız") is True

    def test_tramersiz(self, analyzer):
        r = analyzer.analyze("Tramersiz araç.")
        assert r.signals.get("tramersiz") is True

    def test_garaj_arabasi(self, analyzer):
        r = analyzer.analyze("Garaj arabası.")
        assert r.signals.get("garaj_arabası") is True

    def test_ilk_sahibi(self, analyzer):
        r = analyzer.analyze("ilk sahibi satıyor.")
        assert r.signals.get("ilk_sahibi") is True

    def test_kazasiz(self, analyzer):
        r = analyzer.analyze("Kazasız araç.")
        assert r.signals.get("kazasız") is True

    def test_multiple_positives(self, analyzer):
        r = analyzer.analyze(
            "Boyasız, tramersiz, garaj arabası. Servis bakımlı, full paket. "
            "Az kullanılmış, orijinal araç."
        )
        assert r.positive_count >= 5


class TestNegativeSignals:
    def test_agir_hasar(self, analyzer):
        r = analyzer.analyze("Ağır hasar kaydı mevcut.")
        assert r.signals.get("ağır_hasar") is True

    def test_motor_ariza(self, analyzer):
        r = analyzer.analyze("Motor arıza var.")
        assert r.signals.get("motor_arızası") is True

    def test_boya_var(self, analyzer):
        r = analyzer.analyze("Boyalı kapı.")
        assert r.signals.get("boya_var") is True

    def test_acil_satilik(self, analyzer):
        r = analyzer.analyze("Acil satılık, fiyat düşürüldü.")
        assert r.signals.get("acil_satılık") is True


class TestContradictions:
    def test_boyasiz_but_boyali(self, analyzer):
        r = analyzer.analyze("Boyasız araç. Ama sağ kapı boyalı.")
        assert len(r.contradictions) > 0
        assert r.trust_score < 1.0

    def test_no_contradictions_clean(self, analyzer):
        r = analyzer.analyze("Boyasız, tramersiz, temiz araç.")
        assert len(r.contradictions) == 0


class TestTrustScore:
    def test_empty_description(self, analyzer):
        r = analyzer.analyze(None)
        assert r.trust_score == 1.0
        assert r.positive_count == 0

    def test_trust_never_negative(self, analyzer):
        r = analyzer.analyze(
            "Boyasız ama boyalı. Kazasız ama kazası var. "
            "Değişensiz ama değişen var. Tramersiz ama hasar."
        )
        assert r.trust_score >= 0.0


class TestDamageDetection:
    def test_no_damage(self, analyzer):
        assert analyzer.detect_damage_from_text("Temiz araç.") == 0

    def test_minor_damage(self, analyzer):
        assert analyzer.detect_damage_from_text("Ufak çizik mevcut.") == 1

    def test_paint_damage(self, analyzer):
        assert analyzer.detect_damage_from_text("Sağ kapı boyalı.") == 2

    def test_replaced_parts(self, analyzer):
        assert analyzer.detect_damage_from_text("Ön tampon değişen var.") == 3

    def test_heavy_damage(self, analyzer):
        assert analyzer.detect_damage_from_text("Ağır hasar kaydı.") == 4

    def test_none_description(self, analyzer):
        assert analyzer.detect_damage_from_text(None) == 0
