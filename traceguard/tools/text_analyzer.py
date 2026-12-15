"""Text analyzer tool – computes statistics on text."""
from __future__ import annotations
import re
from collections import Counter

from traceguard.tools.base import BaseTool, ToolDefinition, ToolResult, RiskLevel


def _word_freq(text: str, top_n: int = 10) -> list[dict]:
    words = re.findall(r"\b[a-z]{3,}\b", text.lower())
    stop = {
        "the", "and", "for", "are", "but", "not", "you", "all", "any",
        "can", "had", "her", "was", "one", "our", "out", "has", "him",
        "his", "how", "man", "new", "now", "old", "see", "two", "way",
        "who", "its", "did", "get", "may", "say", "she", "too", "use",
        "that", "this", "with", "have", "from", "they", "will", "been",
        "each", "than", "then", "some", "also", "into", "over", "just",
    }
    filtered = [w for w in words if w not in stop]
    counter = Counter(filtered)
    return [{"word": w, "count": c} for w, c in counter.most_common(top_n)]


class TextAnalyzerTool(BaseTool):
    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="text_analyzer",
            description=(
                "Analyze a text string: word count, sentence count, character count, "
                "average word length, top words, and readability estimate."
            ),
            risk_level=RiskLevel.LOW,
            parameters={
                "type": "object",
                "properties": {
                    "text": {
                        "type": "string",
                        "description": "The text to analyze.",
                    },
                    "top_words": {
                        "type": "integer",
                        "description": "Number of top frequent words to return (default 10).",
                        "default": 10,
                    },
                },
                "required": ["text"],
            },
        )

    def execute(self, text: str, top_words: int = 10, **_) -> ToolResult:
        if not text or not text.strip():
            return ToolResult(success=False, output=None, error="Empty text")
        try:
            words = text.split()
            word_count = len(words)
            char_count = len(text)
            char_no_space = len(text.replace(" ", ""))
            sentences = re.split(r"[.!?]+", text)
            sentence_count = len([s for s in sentences if s.strip()])
            avg_word_len = round(sum(len(w.strip(".,!?;:\"'")) for w in words) / max(word_count, 1), 2)
            paragraphs = len([p for p in text.split("\n\n") if p.strip()])
            top = _word_freq(text, top_n=min(top_words, 20))
            # Flesch-Kincaid grade estimate (simplified)
            syllables = sum(max(1, len(re.findall(r"[aeiouAEIOU]", w))) for w in words)
            avg_sent_len = word_count / max(sentence_count, 1)
            avg_syl_per_word = syllables / max(word_count, 1)
            fk_grade = round(0.39 * avg_sent_len + 11.8 * avg_syl_per_word - 15.59, 1)

            return ToolResult(
                success=True,
                output={
                    "word_count": word_count,
                    "sentence_count": sentence_count,
                    "paragraph_count": paragraphs,
                    "character_count": char_count,
                    "character_count_no_spaces": char_no_space,
                    "avg_word_length": avg_word_len,
                    "avg_sentence_length": round(avg_sent_len, 1),
                    "flesch_kincaid_grade": fk_grade,
                    "top_words": top,
                },
            )
        except Exception as e:
            return ToolResult(success=False, output=None, error=str(e))
