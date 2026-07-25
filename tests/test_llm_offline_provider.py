import unittest

from app.llm.providers.offline_provider import OfflineProvider


class TestOfflineProvider(unittest.TestCase):
    def setUp(self):
        self.provider = OfflineProvider()

    def test_generate_returns_labeled_response(self):
        response = self.provider.generate(
            capability="research", system="be concise", prompt="find auth libraries"
        )
        self.assertIn("OFFLINE PROVIDER", response.text)
        self.assertIn("research", response.text)
        self.assertEqual(response.provider, "offline")

    def test_prompt_and_completion_char_counts_recorded(self):
        response = self.provider.generate(capability="coding", system="", prompt="hello world")
        self.assertEqual(response.prompt_chars, len("hello world"))
        self.assertGreater(response.completion_chars, 0)

    def test_never_raises_regardless_of_input(self):
        # No network, no I/O — should never throw, including on empty input.
        response = self.provider.generate(capability="", system="", prompt="")
        self.assertIsNotNone(response.text)

    def test_long_prompt_is_truncated_in_preview(self):
        long_prompt = "x" * 5000
        response = self.provider.generate(capability="review", system="", prompt=long_prompt)
        # Response text itself should stay bounded even for huge prompts.
        self.assertLess(len(response.text), 500)


if __name__ == "__main__":
    unittest.main()
