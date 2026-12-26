"""Offline regression for preserving a Studio draft without retrying the file."""
import json
from pathlib import Path
import unittest

from src.youtube import MockBrowserHelper, YouTubeBrowserAdapter


class DraftHelper(MockBrowserHelper):
    url = 'https://www.youtube.com/watch?v=abcde123456'

    def draft_url(self):
        return self.url

    def set_fields(self, title, description, language):
        super().set_fields(title, description, language)
        raise RuntimeError('title did not take')

    def readback(self, public_url):
        self.calls.append(('readback', public_url, self.last_title))
        return False


class DraftIdentityTests(unittest.TestCase):
    def test_metadata_failure_keeps_exact_draft_and_does_not_reselect(self):
        helper = DraftHelper()
        adapter = YouTubeBrowserAdapter(helper)
        title = 'A distinct video title'
        # The fake helper never opens this existing input; only its existence is checked.
        result = adapter.upload(str(Path(__file__)), title, 'description', 'en', 'youtube')
        self.assertEqual(result['status'], 'ambiguous')
        self.assertIsNone(result['public_url'])
        self.assertEqual(result['receipt']['url'], helper.url)
        self.assertEqual(result['receipt']['title'], title)
        self.assertEqual(result['receipt']['status'], 'unverified')
        self.assertEqual(helper.calls.count(('select_file', str(Path(__file__)))), 1)
        self.assertNotIn('click_publish', helper.calls)

        later = DraftHelper()
        followup = YouTubeBrowserAdapter(later)
        reconciled = followup.reconcile({'receipt': json.dumps(result['receipt'])})
        self.assertIsNone(reconciled['exists'])
        self.assertEqual(later.calls, [('readback', helper.url, title)])


if __name__ == '__main__':
    unittest.main()
