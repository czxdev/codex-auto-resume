from __future__ import annotations

import unittest

from codex_relay.authfile import validate_auth
from codex_relay.jwt import decode_jwt_payload, extract_identity
from codex_relay.util import RelayError

from tests.helpers import make_auth


class JwtTests(unittest.TestCase):
    def test_extracts_identity_from_access_and_id_tokens(self) -> None:
        auth = make_auth("acct-1", "one@example.com", plan="pro", user_id="user-1")
        identity = extract_identity(auth)
        self.assertEqual(identity["account_id"], "acct-1")
        self.assertFalse(identity["access_expired"])

    def test_expired_access_token_is_detected(self) -> None:
        auth = make_auth(exp_offset=-60)
        self.assertTrue(extract_identity(auth)["access_expired"])

    def test_api_key_auth_is_rejected_for_quota_lookup(self) -> None:
        with self.assertRaises(RelayError):
            validate_auth({"auth_mode": "apiKey", "OPENAI_API_KEY": "sk-test", "tokens": None})

    def test_quota_lookup_does_not_need_refresh_token(self):
        auth = make_auth()
        del auth["tokens"]["refresh_token"]
        self.assertTrue(validate_auth(auth)["account_id"])

    def test_malformed_jwt_returns_empty_payload(self) -> None:
        self.assertEqual(decode_jwt_payload("not-a-jwt"), {})


if __name__ == "__main__":
    unittest.main()
