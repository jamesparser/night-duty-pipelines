"""Studio publish evidence tests. No browser, network, or upload."""
import json
import shutil
import subprocess
import unittest
from unittest.mock import patch

from src.youtube_browser_helper import BrowserOSStudioHelper


class StudioPublishTests(unittest.TestCase):
    def test_click_without_public_readback_never_publishes(self):
        helper = BrowserOSStudioHelper()
        with patch.object(helper, '_js', side_effect=[True, None, False]), \
             patch.object(helper, '_click_enabled_upload_step') as click:
            with self.assertRaisesRegex(RuntimeError, 'did not confirm Public'):
                helper.click_publish()
            click.assert_not_called()

    def test_public_cannot_override_daily_limit(self):
        helper = BrowserOSStudioHelper()
        with patch.object(helper, '_js', side_effect=[True, None, True, True]), \
             patch.object(helper, '_click_enabled_upload_step') as click:
            with self.assertRaisesRegex(RuntimeError, 'daily upload limit'):
                helper.click_publish()
            click.assert_not_called()

    @unittest.skipUnless(shutil.which('node'), 'Node required for UI evidence fixture')
    def test_same_link_only_counts_after_publish_ack(self):
        helper = BrowserOSStudioHelper()
        link = 'https://youtu.be/abcde123456'

        def evaluate(body):
            def js(expression):
                fixture = (
                    'const d={innerText:' + json.dumps(body) +
                    ',querySelectorAll:()=>[new URL(' + json.dumps(link) + ')]};' +
                    'global.document={querySelectorAll:()=>[d]};' +
                    'console.log(JSON.stringify(' + expression + '));'
                )
                return json.loads(subprocess.check_output(['node', '-e', fixture], timeout=5))
            return js

        with patch.object(helper, '_js', side_effect=evaluate('Video processing')):
            self.assertIsNone(helper.wait_for_url(timeout_s=5))
        with patch.object(helper, '_js', side_effect=evaluate('Video published')):
            self.assertEqual(helper.wait_for_url(timeout_s=5), link)


if __name__ == '__main__':
    unittest.main()
