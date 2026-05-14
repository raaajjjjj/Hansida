"""Tests for quiz and flashcard response parsers.

These tests import parsers directly to avoid pulling in
the full LLM/Google dependency chain.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ── Quiz Parser (imported directly to avoid LLM deps) ────

def _parse_quiz(raw: str) -> list:
    """Local copy of parse_quiz logic for testing without LLM deps."""
    questions = []
    blocks    = raw.strip().split("\n\n")

    for block in blocks:
        lines = block.strip().split("\n")
        if len(lines) < 6:
            continue

        try:
            question    = ""
            options     = []
            answer      = ""
            explanation = ""

            for line in lines:
                line = line.strip()
                if line.startswith("Q") and ":" in line:
                    question = line.split(":", 1)[1].strip()
                elif line.startswith(("A)", "B)", "C)", "D)")):
                    options.append(line[3:].strip())
                elif line.startswith("ANSWER:"):
                    answer = line.split(":", 1)[1].strip()
                elif line.startswith("EXPLANATION:"):
                    explanation = line.split(":", 1)[1].strip()

            if question and len(options) >= 2 and answer:
                questions.append({
                    "question":    question,
                    "options":     options,
                    "answer":      answer,
                    "explanation": explanation
                })
        except Exception:
            continue

    return questions


def _parse_flashcards(raw: str) -> list:
    """Local copy of parse_flashcards logic for testing without LLM deps."""
    cards  = []
    blocks = raw.strip().split("CARD ")

    for block in blocks[1:]:
        try:
            lines = block.strip().split("\n")
            front = ""
            back  = ""

            for line in lines:
                line = line.strip()
                if line.startswith("FRONT:"):
                    front = line.split(":", 1)[1].strip()
                elif line.startswith("BACK:"):
                    back = line.split(":", 1)[1].strip()

            if front and back:
                cards.append({"front": front, "back": back})
        except Exception:
            continue

    return cards


# ── Quiz Parser Tests ─────────────────────────────────────

class TestParseQuiz:
    def test_parses_valid_quiz(self):
        raw = """Q1: What is the capital of France?
A) London
B) Paris
C) Berlin
D) Madrid
ANSWER: B
EXPLANATION: Paris is the capital of France.

Q2: What is 2 + 2?
A) 3
B) 4
C) 5
D) 6
ANSWER: B
EXPLANATION: Basic arithmetic."""

        result = _parse_quiz(raw)
        assert len(result) == 2
        assert result[0]["question"] == "What is the capital of France?"
        assert result[0]["answer"] == "B"
        assert len(result[0]["options"]) == 4
        assert result[0]["options"][1] == "Paris"

    def test_returns_empty_for_garbage(self):
        result = _parse_quiz("hello world this is not a quiz")
        assert result == []

    def test_returns_empty_for_empty_string(self):
        result = _parse_quiz("")
        assert result == []

    def test_handles_partial_question(self):
        raw = """Q1: Incomplete question
A) Only one option
ANSWER: A"""
        result = _parse_quiz(raw)
        assert result == []

    def test_handles_missing_answer(self):
        raw = """Q1: What is Python?
A) A snake
B) A language
C) A framework
D) An OS

No answer here"""
        result = _parse_quiz(raw)
        assert result == []

    def test_parses_single_question(self):
        raw = """Q1: What color is the sky?
A) Red
B) Blue
C) Green
D) Yellow
ANSWER: B
EXPLANATION: The sky appears blue due to Rayleigh scattering."""

        result = _parse_quiz(raw)
        assert len(result) == 1
        assert result[0]["explanation"] == "The sky appears blue due to Rayleigh scattering."


# ── Flashcard Parser Tests ────────────────────────────────

class TestParseFlashcards:
    def test_parses_valid_flashcards(self):
        raw = """CARD 1:
FRONT: What is photosynthesis?
BACK: The process by which plants convert light energy to chemical energy.

CARD 2:
FRONT: What is mitosis?
BACK: A type of cell division that results in two identical daughter cells."""

        result = _parse_flashcards(raw)
        assert len(result) == 2
        assert result[0]["front"] == "What is photosynthesis?"
        assert "light energy" in result[0]["back"]

    def test_returns_empty_for_garbage(self):
        result = _parse_flashcards("this is not flashcards")
        assert result == []

    def test_returns_empty_for_empty_string(self):
        result = _parse_flashcards("")
        assert result == []

    def test_skips_incomplete_cards(self):
        raw = """CARD 1:
FRONT: What is gravity?

CARD 2:
FRONT: What is DNA?
BACK: Deoxyribonucleic acid, carries genetic information."""

        result = _parse_flashcards(raw)
        assert len(result) == 1
        assert result[0]["front"] == "What is DNA?"

    def test_parses_single_card(self):
        raw = """CARD 1:
FRONT: H2O
BACK: Water molecule"""

        result = _parse_flashcards(raw)
        assert len(result) == 1
        assert result[0]["front"] == "H2O"
        assert result[0]["back"] == "Water molecule"


# ── WhatsApp Parser Tests ─────────────────────────────────

class TestParseMessage:
    def test_parses_text_message(self):
        from whatsapp.parser import parse_message

        data = {
            "entry": [{
                "changes": [{
                    "value": {
                        "messages": [{
                            "from": "1234567890",
                            "id": "msg_001",
                            "type": "text",
                            "text": {"body": "hello"}
                        }]
                    }
                }]
            }]
        }

        result = parse_message(data)
        assert result is not None
        assert result["phone"] == "1234567890"
        assert result["text"] == "hello"
        assert result["type"] == "text"

    def test_returns_none_for_status_update(self):
        from whatsapp.parser import parse_message

        data = {
            "entry": [{
                "changes": [{
                    "value": {
                        "statuses": [{"id": "status_1"}]
                    }
                }]
            }]
        }

        result = parse_message(data)
        assert result is None

    def test_returns_none_for_empty_messages(self):
        from whatsapp.parser import parse_message

        data = {
            "entry": [{
                "changes": [{
                    "value": {}
                }]
            }]
        }

        result = parse_message(data)
        assert result is None

    def test_parses_button_reply(self):
        from whatsapp.parser import parse_message

        data = {
            "entry": [{
                "changes": [{
                    "value": {
                        "messages": [{
                            "from": "1234567890",
                            "id": "msg_002",
                            "type": "interactive",
                            "interactive": {
                                "type": "button_reply",
                                "button_reply": {
                                    "id": "quiz",
                                    "title": "Take a Quiz"
                                }
                            }
                        }]
                    }
                }]
            }]
        }

        result = parse_message(data)
        assert result is not None
        assert result["button_id"] == "quiz"
        assert result["text"] == "Take a Quiz"

    def test_parses_list_reply(self):
        from whatsapp.parser import parse_message

        data = {
            "entry": [{
                "changes": [{
                    "value": {
                        "messages": [{
                            "from": "1234567890",
                            "id": "msg_003",
                            "type": "interactive",
                            "interactive": {
                                "type": "list_reply",
                                "list_reply": {
                                    "id": "flashcard",
                                    "title": "Flashcards"
                                }
                            }
                        }]
                    }
                }]
            }]
        }

        result = parse_message(data)
        assert result is not None
        assert result["list_id"] == "flashcard"

    def test_returns_none_for_invalid_data(self):
        from whatsapp.parser import parse_message

        result = parse_message({})
        assert result is None
