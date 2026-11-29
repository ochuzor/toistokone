from __future__ import annotations
import tempfile
import unittest
from pathlib import Path
from backend.app.auth import authenticate, create_session, create_user, initialize, revoke_session, user_for_session

class AuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(); self.path = Path(self.temp.name) / "accounts.sqlite"; initialize(self.path)
    def tearDown(self) -> None: self.temp.cleanup()
    def test_credentials_and_sessions_are_private(self) -> None:
        user = create_user(self.path, "learner", "sufficiently-long-password")
        self.assertIsNone(authenticate(self.path, "learner", "wrong-password"))
        token = create_session(self.path, user.id)
        self.assertEqual(user_for_session(self.path, token), user)
        revoke_session(self.path, token)
        self.assertIsNone(user_for_session(self.path, token))
