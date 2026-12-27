import io
import json
import unittest
from unittest.mock import Mock, patch

from src import publish_draft as draft

VIDEO = 'abcdefghijk'
STUDIO = {'type': 'page', 'url': 'https://studio.youtube.com/channel/example/videos/short', 'id': 'studio'}


class DraftRecoveryTests(unittest.TestCase):
    def test_tab_must_be_exact_or_unique(self):
        lookalike = {'type': 'page', 'url': 'https://example.invalid/?url=studio.youtube.com', 'id': 'other'}
        another = {**STUDIO, 'id': 'another'}
        self.assertEqual(draft.pick_studio_tab([lookalike, STUDIO]), STUDIO)
        self.assertEqual(draft.pick_studio_tab([STUDIO, another], 'studio'), STUDIO)
        for pages, target in (([STUDIO], 'missing'), ([STUDIO, another], None), ([lookalike], 'other')):
            with self.assertRaises(RuntimeError):
                draft.pick_studio_tab(pages, target)

    def test_close_disconnects_only_debugger(self):
        tab = object.__new__(draft.Tab)
        tab.ws = Mock()
        with patch.object(draft.urllib.request, 'urlopen') as request:
            tab.close()
        tab.ws.close.assert_called_once_with()
        request.assert_not_called()

    def test_an_open_upload_dialog_is_untouched(self):
        tab = Mock()
        tab.js.return_value = {'path': '/channel/example/videos/upload', 'open': True}
        with patch('sys.argv', ['publish_draft', '--id', VIDEO]), patch.object(draft, 'public_ok', return_value=False), patch.object(draft, 'Tab', return_value=tab):
            self.assertEqual(draft.main(), 1)
        tab.call.assert_not_called()
        tab.click.assert_not_called()
        tab.close.assert_called_once_with()

    def test_studio_title_mismatch_never_changes_visibility(self):
        path = f'/video/{VIDEO}/edit'
        tab = Mock()
        tab.js.side_effect = [{'path': path, 'open': False}, 'https://studio.youtube.com' + path, 'captioned_en']
        with patch('sys.argv', ['publish_draft', '--id', VIDEO, '--expect-title', 'Original title']), patch.object(draft, 'public_ok', return_value=False), patch.object(draft, 'Tab', return_value=tab):
            self.assertEqual(draft.main(), 1)
        tab.click.assert_not_called()
        tab.close.assert_called_once_with()

    def test_saved_private_editor_has_separate_save(self):
        tab = Mock()
        tab.js.return_value = True
        tab.click.side_effect = [False, True]
        draft.commit_public(tab, wizard=False)
        self.assertEqual(tab.click.call_args_list[-1].args, (draft.EDITOR_SAVE,))
        self.assertNotIn('ytcp-uploads-dialog', tab.click.call_args_list[0].args[0])

    def test_draft_wizard_uses_its_own_publish_button(self):
        tab = Mock()
        tab.js.return_value = True
        tab.click.return_value = True
        draft.commit_public(tab, wizard=True)
        tab.click.assert_called_once_with("document.querySelector('ytcp-uploads-dialog #done-button')")

    def test_unconfirmed_public_selection_is_not_saved(self):
        tab = Mock()
        tab.js.return_value = False
        with self.assertRaises(RuntimeError):
            draft.commit_public(tab, wizard=False)
        tab.click.assert_not_called()

    def test_unsaved_editor_never_changes_visibility(self):
        path = f'/video/{VIDEO}/edit'
        tab = Mock()
        tab.js.side_effect = [{'path': path, 'open': False}, 'https://studio.youtube.com' + path, 'Original title', 'Editor', True]
        with patch('sys.argv', ['publish_draft', '--id', VIDEO, '--expect-title', 'Original title']), patch.object(draft, 'public_ok', return_value=False), patch.object(draft, 'Tab', return_value=tab):
            self.assertEqual(draft.main(), 1)
        tab.click.assert_not_called()
        tab.close.assert_called_once_with()

    def test_public_readback_requires_exact_title_when_supplied(self):
        record = {'videoDetails': {'videoId': VIDEO, 'isPrivate': False, 'title': 'Original title'},
                  'playabilityStatus': {'status': 'OK'},
                  'microformat': {'playerMicroformatRenderer': {'isUnlisted': False}}}
        body = ('var ytInitialPlayerResponse = ' + json.dumps(record) + ';').encode()
        with patch.object(draft.urllib.request, 'urlopen', side_effect=lambda *_a, **_k: io.BytesIO(body)):
            self.assertTrue(draft.public_ok(VIDEO, 'Original title'))
            self.assertFalse(draft.public_ok(VIDEO, 'captioned_en'))

    def test_only_exact_public_playable_video_is_accepted(self):
        for vid, private, unlisted, status, expected in (
            (VIDEO, False, False, 'OK', True),
            (VIDEO, True, False, 'OK', False),
            (VIDEO, False, True, 'OK', False),
            (VIDEO, False, False, 'UNPLAYABLE', False),
            (VIDEO, None, False, 'OK', False),
            ('zbcdefghijk', False, False, 'OK', False),
        ):
            with self.subTest(vid=vid, private=private, unlisted=unlisted, status=status):
                record = {'videoDetails': {'videoId': vid, 'isPrivate': private},
                          'playabilityStatus': {'status': status},
                          'microformat': {'playerMicroformatRenderer': {'isUnlisted': unlisted}}}
                response = io.BytesIO(('var ytInitialPlayerResponse = ' + json.dumps(record) + ';').encode())
                with patch.object(draft.urllib.request, 'urlopen', return_value=response):
                    self.assertIs(draft.public_ok(VIDEO), expected)
