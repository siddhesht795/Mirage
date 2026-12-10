import unittest
from unittest.mock import patch
from ai_backend.local_emotion import EmotionAnalyzer

class EmotionGuards(unittest.TestCase):
    def test_empty_short_and_mixed_language_do_not_load_model(self):
        model = EmotionAnalyzer()
        with patch.object(model, "_load") as load:
            for text, status in [("", "uncertain"), ("ok", "uncertain"), ("Mujhe aaj tension hai", "unsupported_language"), ("आज मेरा दिन अच्छा है", "unsupported_language")]:
                result = model.analyze(text)
                self.assertEqual(result["status"], status)
                self.assertIsNone(result["valence"])
            load.assert_not_called()

    def test_model_failure_is_not_a_neutral_mood(self):
        model = EmotionAnalyzer()
        with patch.object(model, "_load", side_effect=FileNotFoundError()):
            result = model.analyze("I feel happy today")
        self.assertEqual(result["status"], "unavailable")
        self.assertIsNone(result["valence"])
        self.assertIsNone(result["confidence"])

if __name__ == "__main__": unittest.main()
