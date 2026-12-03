import unittest

from literature_eval.config import RAGSettings, Settings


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

    def test_rag_settings_require_only_rag_credentials(self):
        settings = RAGSettings.from_env(
            {"RAG_BASE_URL": "https://rag.example.invalid/v1/", "RAG_API_KEY": "secret"}
        )
        self.assertEqual(settings.base_url, "https://rag.example.invalid/v1")
        self.assertEqual(settings.service_identity, "literatureexplorer")
        self.assertNotIn(settings.base_url, repr(settings))
        self.assertNotIn(settings.api_key, repr(settings))

    def test_rag_service_identity_is_non_secret_and_validated(self):
        settings = RAGSettings.from_env(
            {
                "RAG_BASE_URL": "https://rag.example.invalid",
                "RAG_API_KEY": "secret",
                "RAG_SERVICE_ID": "literatureexplorer-course",
            }
        )
        self.assertEqual(settings.service_identity, "literatureexplorer-course")
        with self.assertRaisesRegex(ValueError, "RAG_SERVICE_ID"):
            RAGSettings.from_env(
                {
                    "RAG_BASE_URL": "https://rag.example.invalid",
                    "RAG_API_KEY": "secret",
                    "RAG_SERVICE_ID": "private url/unsafe",
                }
            )

    def test_rag_settings_do_not_require_lehmus_credentials(self):
        with self.assertRaisesRegex(ValueError, "RAG_API_KEY"):
            RAGSettings.from_env({"RAG_BASE_URL": "https://rag.example.invalid"})
