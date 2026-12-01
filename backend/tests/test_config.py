import unittest

from backend.app.config import ConfigurationError, load_settings


class SettingsTests(unittest.TestCase):
    def test_default_batch_size_is_twenty(self) -> None:
        self.assertEqual(load_settings({}).quiz_batch_size, 20)
        self.assertEqual(load_settings({}).card_score_cooldown_minutes, 15)

    def test_accepts_positive_batch_size(self) -> None:
        self.assertEqual(load_settings({"QUIZ_BATCH_SIZE": "7"}).quiz_batch_size, 7)

    def test_rejects_non_positive_batch_size(self) -> None:
        for value in ("0", "-1", "not-a-number"):
            with self.subTest(value=value):
                with self.assertRaises(ConfigurationError):
                    load_settings({"QUIZ_BATCH_SIZE": value})

    def test_accepts_zero_cooldown_and_rejects_invalid_values(self) -> None:
        self.assertEqual(load_settings({"CARD_SCORE_COOLDOWN_MINUTES": "0"}).card_score_cooldown_minutes, 0)
        for value in ("-1", "not-a-number"):
            with self.subTest(value=value):
                with self.assertRaises(ConfigurationError):
                    load_settings({"CARD_SCORE_COOLDOWN_MINUTES": value})

    def test_production_uses_secure_cookies_and_requires_hosts(self) -> None:
        settings = load_settings({"APP_ENV": "production", "ALLOWED_HOSTS": "class.example, www.class.example"})
        self.assertTrue(settings.cookie_secure)
        self.assertEqual(settings.allowed_hosts, ("class.example", "www.class.example"))
        with self.assertRaises(ConfigurationError):
            load_settings({"APP_ENV": "invalid"})
        with self.assertRaises(ConfigurationError):
            load_settings({"ALLOWED_HOSTS": ""})

    def test_reads_optional_admin_username(self) -> None:
        self.assertEqual(load_settings({"ADMIN_USERNAME": " teacher "}).admin_username, "teacher")
        self.assertIsNone(load_settings({"ADMIN_USERNAME": ""}).admin_username)

    def test_uses_one_configurable_user_database_path(self) -> None:
        self.assertEqual(load_settings({}).user_db_path.name, "users.sqlite")
        self.assertEqual(load_settings({"USER_DB_PATH": "state/class.sqlite"}).user_db_path.name, "class.sqlite")
