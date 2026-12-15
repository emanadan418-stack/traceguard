"""Tests for all 6 tools."""
import pytest
from traceguard.tools.calculator import CalculatorTool
from traceguard.tools.text_analyzer import TextAnalyzerTool
from traceguard.tools.json_validator import JSONValidatorTool
from traceguard.tools.csv_analyzer import CSVAnalyzerTool
from traceguard.tools.document_reader import DocumentReaderTool
from traceguard.tools.dataset_search import DatasetSearchTool
from traceguard.tools.base import RiskLevel


# ── Calculator ───────────────────────────────────────────────────────────

class TestCalculator:
    def setup_method(self):
        self.tool = CalculatorTool()

    def test_basic_addition(self):
        r = self.tool.execute(expression="2 + 3")
        assert r.success
        assert r.output == 5

    def test_multiplication(self):
        r = self.tool.execute(expression="15 * 23")
        assert r.success
        assert r.output == 345

    def test_power(self):
        r = self.tool.execute(expression="2 ** 10")
        assert r.success
        assert r.output == 1024

    def test_sqrt(self):
        r = self.tool.execute(expression="sqrt(144)")
        assert r.success
        assert r.output == 12.0

    def test_division_by_zero(self):
        r = self.tool.execute(expression="10 / 0")
        assert not r.success
        assert r.error is not None

    def test_unsafe_expression(self):
        r = self.tool.execute(expression="__import__('os').system('dir')")
        assert not r.success

    def test_empty_expression(self):
        r = self.tool.execute(expression="")
        assert not r.success

    def test_float_result(self):
        r = self.tool.execute(expression="1 / 3")
        assert r.success
        assert abs(r.output - 0.3333) < 0.001

    def test_risk_level(self):
        assert self.tool.risk_level == RiskLevel.LOW


# ── TextAnalyzer ─────────────────────────────────────────────────────────

class TestTextAnalyzer:
    def setup_method(self):
        self.tool = TextAnalyzerTool()

    def test_basic(self):
        r = self.tool.execute(text="Hello world. This is a test.")
        assert r.success
        assert r.output["word_count"] == 6

    def test_sentence_count(self):
        r = self.tool.execute(text="One. Two. Three.")
        assert r.success
        assert r.output["sentence_count"] == 3

    def test_top_words(self):
        r = self.tool.execute(text="data data data science science")
        assert r.success
        top = {w["word"] for w in r.output["top_words"]}
        assert "data" in top

    def test_empty_text(self):
        r = self.tool.execute(text="")
        assert not r.success

    def test_risk_level(self):
        assert self.tool.risk_level == RiskLevel.LOW


# ── JSONValidator ────────────────────────────────────────────────────────

class TestJSONValidator:
    def setup_method(self):
        self.tool = JSONValidatorTool()

    def test_valid_object(self):
        r = self.tool.execute(json_string='{"name": "Alice", "age": 30}')
        assert r.success
        assert r.output["valid"] is True

    def test_valid_array(self):
        r = self.tool.execute(json_string='[1, 2, 3]')
        assert r.success
        assert r.output["valid"] is True

    def test_invalid_json(self):
        r = self.tool.execute(json_string='{name: Alice}')
        assert r.success  # tool reports invalid, doesn't throw
        assert r.output["valid"] is False

    def test_nested(self):
        r = self.tool.execute(json_string='{"a": {"b": {"c": 1}}}')
        assert r.success
        assert r.output["max_depth"] >= 2

    def test_empty(self):
        r = self.tool.execute(json_string="")
        assert not r.success

    def test_risk_level(self):
        assert self.tool.risk_level == RiskLevel.LOW


# ── CSVAnalyzer ──────────────────────────────────────────────────────────

class TestCSVAnalyzer:
    def setup_method(self):
        self.tool = CSVAnalyzerTool()
        from traceguard.config import SAMPLES_DIR
        self.csv_path = str(SAMPLES_DIR / "sales.csv")

    def test_valid_csv(self):
        r = self.tool.execute(file_path=self.csv_path)
        assert r.success
        assert r.output["row_count"] > 0
        assert "date" in r.output["columns"]

    def test_nonexistent_file(self):
        r = self.tool.execute(file_path="/nonexistent/file.csv")
        assert not r.success

    def test_path_traversal_blocked(self):
        r = self.tool.execute(file_path="../../etc/passwd")
        assert not r.success

    def test_risk_level(self):
        assert self.tool.risk_level == RiskLevel.MEDIUM


# ── DocumentReader ────────────────────────────────────────────────────────

class TestDocumentReader:
    def setup_method(self):
        self.tool = DocumentReaderTool()
        from traceguard.config import SAMPLES_DIR
        self.txt_path = str(SAMPLES_DIR / "notes.txt")

    def test_read_text_file(self):
        r = self.tool.execute(file_path=self.txt_path)
        assert r.success
        assert len(r.output["content"]) > 0

    def test_nonexistent_file(self):
        r = self.tool.execute(file_path=str(self.txt_path) + "_missing")
        assert not r.success

    def test_path_traversal_blocked(self):
        r = self.tool.execute(file_path="../../Windows/System32/drivers/etc/hosts")
        assert not r.success

    def test_risk_level(self):
        assert self.tool.risk_level == RiskLevel.MEDIUM


# ── DatasetSearch ─────────────────────────────────────────────────────────

class TestDatasetSearch:
    def setup_method(self):
        self.tool = DatasetSearchTool()
        from traceguard.config import SAMPLES_DIR
        self.csv_path = str(SAMPLES_DIR / "sales.csv")

    def test_search_found(self):
        r = self.tool.execute(file_path=self.csv_path, query="North")
        assert r.success
        assert r.output["matches_found"] > 0

    def test_search_not_found(self):
        r = self.tool.execute(file_path=self.csv_path, query="ZZZNOMATCH")
        assert r.success
        assert r.output["matches_found"] == 0

    def test_column_filter(self):
        r = self.tool.execute(file_path=self.csv_path, query="North", column="region")
        assert r.success
        assert all(row.get("region") == "North" for row in r.output["results"])

    def test_risk_level(self):
        assert self.tool.risk_level == RiskLevel.MEDIUM
