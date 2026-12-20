"""Resolve the current backend class after a module update."""

import unittest
from unittest.mock import patch

from opportunity_hunter.infrastructure import web_store
from opportunity_hunter.presentation import state
from tests.support_identity import TEST_ACCOUNT


class StoreResolutionTests(unittest.TestCase):
    def test_current_store_uses_the_current_backend_class(self) -> None:
        # Simulate the backend class being replaced while the presentation module remains loaded.
        with patch("opportunity_hunter.presentation.auth.require_identity", return_value=TEST_ACCOUNT), \
                patch.object(web_store, "WebStore", autospec=True) as current_class:
            result = state.current_store()
            self.assertIs(result, current_class.return_value)
            current_class.assert_called_once()
            self.assertTrue(callable(result.import_preview))
