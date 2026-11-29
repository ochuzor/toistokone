from __future__ import annotations
import tempfile
import unittest
from pathlib import Path
from backend.app.auth import authenticate, change_password, configure_admin, create_session, create_temporary_user, create_user, deactivate_user, initialize, list_users, reset_temporary_password, revoke_session, user_for_session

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

    def test_temporary_accounts_must_change_password_and_can_be_deactivated(self) -> None:
        owner = create_user(self.path, "owner", "sufficiently-long-password")
        self.assertFalse(owner.is_admin)
        learner, temporary = create_temporary_user(self.path, "learner")
        self.assertTrue(learner.must_change_password)
        self.assertFalse(learner.is_admin)
        signed_in = authenticate(self.path, "learner", temporary)
        self.assertEqual(signed_in, learner)
        change_password(self.path, learner.id, temporary, "a-new-long-password")
        self.assertIsNone(authenticate(self.path, "learner", temporary))
        self.assertFalse(authenticate(self.path, "learner", "a-new-long-password").must_change_password)
        reset = reset_temporary_password(self.path, learner.id)
        self.assertTrue(authenticate(self.path, "learner", reset).must_change_password)
        self.assertTrue(deactivate_user(self.path, learner.id))
        self.assertIsNone(authenticate(self.path, "learner", reset))
        self.assertFalse(next(user for user in list_users(self.path) if user.id == learner.id).is_active)

    def test_configured_admin_replaces_legacy_owner(self) -> None:
        owner = create_user(self.path, "owner", "sufficiently-long-password")
        teacher = create_user(self.path, "teacher", "another-long-password")
        configure_admin(self.path, "teacher")
        users = {user.username: user for user in list_users(self.path)}
        self.assertFalse(users[owner.username].is_admin)
        self.assertTrue(users[teacher.username].is_admin)
        with self.assertRaisesRegex(ValueError, "active existing"):
            configure_admin(self.path, "missing")

    def test_missing_configured_admin_disables_administration(self) -> None:
        owner = create_user(self.path, "owner", "sufficiently-long-password", is_admin=True)
        configure_admin(self.path, None)
        self.assertFalse(next(user for user in list_users(self.path) if user.id == owner.id).is_admin)
