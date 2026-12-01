import unittest

from literature_eval.config import Settings


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.env = {
            "RAG_BASE_URL": "https://rag.example.invalid",
            "RAG_API_KEY": "fake-rag-key",
            "LEHMUS_BASE_URL": "https://judge.example.invalid/v1",
            "LEHMUS_API_KEY": "fake-judge-key",
            "LEHMUS_JUDGE_MODEL": "judge",
            "LEHMUS_SECONDARY_MODEL": "secondary",
            "LEHMUS_EMBEDDING_MODEL": "embedding",
        }

    def test_valid_config(self):
        self.assertEqual(Settings.from_env(self.env).judge_model, "judge")

    def test_missing_value(self):
        self.env["RAG_API_KEY"] = ""
        with self.assertRaisesRegex(ValueError, "RAG_API_KEY"):
            Settings.from_env(self.env)

    def test_invalid_url(self):
        self.env["RAG_BASE_URL"] = "http://example.invalid"
        with self.assertRaisesRegex(ValueError, "RAG_BASE_URL"):
            Settings.from_env(self.env)

    def test_repr_does_not_expose_secrets(self):
        representation = repr(Settings.from_env(self.env))
        for name in ("RAG_BASE_URL", "RAG_API_KEY", "LEHMUS_BASE_URL", "LEHMUS_API_KEY"):
            self.assertNotIn(self.env[name], representation)
