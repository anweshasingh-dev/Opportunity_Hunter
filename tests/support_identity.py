"""A stable synthetic account for existing UI workflow tests."""
from hashlib import sha256
from opportunity_hunter.infrastructure.accounts import AccountIdentity
TEST_ACCOUNT = AccountIdentity(sha256(b"test-demo-account").hexdigest(), "Demo applicant", True)
