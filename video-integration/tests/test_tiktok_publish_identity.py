import unittest
from unittest.mock import patch

from src.tiktok import HumanInterventionError
from src.tiktok_browser_helper import BrowserOSTikTokHelper


class PostIdentityTests(unittest.TestCase):
    def setUp(self):
        self.helper = BrowserOSTikTokHelper(handle='fappybro')
        self.helper.expected_caption = 'A complete caption, not the filename.'
        self.helper.prior_post_ids = {'10'}

    def row(self, post_id='11', handle='fappybro', caption=None, public=True):
        return dict(id=post_id, handle=handle, public=public,
                    url=f'https://www.tiktok.com/@{handle}/video/{post_id}',
                    caption=self.helper.expected_caption if caption is None else caption)

    def test_caption_reversion_stops_before_post(self):
        with patch.object(self.helper, '_read_caption', return_value='captioned_en'), \
                patch.object(self.helper, '_confirm_post') as confirm:
            with self.assertRaises(HumanInterventionError):
                self.helper.click_publish()
            confirm.assert_not_called()
        with self.assertRaises(HumanInterventionError):
            self.helper._assert_caption('A complete caption, not')
        self.helper._assert_caption('A complete caption,\nnot the filename.')

    def test_exact_new_public_match_only(self):
        matching = self.row()
        rows = [self.row('10'), self.row('12', caption='captioned_en'),
                self.row('13', handle='other'), self.row('14', public=False)]
        self.assertIsNone(self.helper._match_post(rows))
        self.assertEqual(self.helper._match_post(rows + [matching]), matching['url'])
        self.assertIsNone(self.helper._match_post(rows + [matching, self.row('15')]))

    def test_no_receipt_without_studio_readback(self):
        matching = self.row()
        self.assertFalse(self.helper.readback(matching['url']))
        with patch.object(self.helper, '_post_rows', return_value=[matching]):
            self.assertEqual(self.helper.wait_for_url(1), matching['url'])
        self.assertTrue(self.helper.readback(matching['url']))
        self.assertFalse(self.helper.readback(self.row('12')['url']))

    def test_unresponsive_owner_tab_is_never_replaced(self):
        with patch.object(self.helper, '_js', return_value=None), \
                patch.object(self.helper, '_call') as cdp:
            with self.assertRaises(HumanInterventionError):
                self.helper.ensure_responsive()
            cdp.assert_not_called()

    def test_no_confirm_click_retries_after_transport_timeout(self):
        with patch.object(self.helper, '_call', side_effect=TimeoutError) as cdp:
            with self.assertRaises(TimeoutError):
                self.helper._confirm_post()
            cdp.assert_called_once()
            self.assertIs(cdp.call_args.kwargs['_retry'], False)


if __name__ == '__main__':
    unittest.main()
