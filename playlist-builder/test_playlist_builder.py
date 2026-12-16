import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import playlist_builder
from playlist_builder import delete_track, main, write_tracks


class DeleteTrackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.temporary_root = Path(self.temporary_directory.name)
        self.tracks_dir = self.temporary_root / "tracks"
        self.tracks_dir.mkdir()
        self.playlist_file = self.tracks_dir / "tracks.json"
        (self.tracks_dir / "audio").mkdir()
        (self.tracks_dir / "thumbnails").mkdir()

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def write_playlist(self, tracks: list[dict[str, str]]) -> None:
        self.playlist_file.write_text(json.dumps(tracks), encoding="utf-8")

    def test_write_falls_back_to_in_place_update_when_replace_is_denied(self) -> None:
        original_tracks = [{"name": "First", "audioUrl": "audio/first.wav", "thumbnailUrl": "thumbnails/first.png"}]
        updated_tracks = [{"name": "Second", "audioUrl": "audio/second.wav", "thumbnailUrl": "thumbnails/second.png"}]
        self.write_playlist(original_tracks)

        with patch("playlist_builder.os.replace", side_effect=PermissionError("file is locked")):
            write_tracks(self.playlist_file, updated_tracks)

        self.assertEqual(json.loads(self.playlist_file.read_text(encoding="utf-8")), updated_tracks)
        self.assertEqual(list(self.tracks_dir.glob("tmp*")), [])

    def test_deletes_unshared_files_and_updates_playlist(self) -> None:
        tracks = [
            {
                "name": "First",
                "audioUrl": "audio/first.wav",
                "thumbnailUrl": "thumbnails/first.png",
            },
            {
                "name": "Second",
                "audioUrl": "audio/second.wav",
                "thumbnailUrl": "thumbnails/second.png",
            },
        ]
        self.write_playlist(tracks)
        for media_url in ("audio/first.wav", "thumbnails/first.png"):
            (self.tracks_dir / media_url).write_text("media", encoding="utf-8")

        name, warnings = delete_track(0, self.playlist_file, self.tracks_dir)

        self.assertEqual(name, "First")
        self.assertEqual(warnings, [])
        self.assertEqual(json.loads(self.playlist_file.read_text(encoding="utf-8")), [tracks[1]])
        self.assertFalse((self.tracks_dir / "audio/first.wav").exists())
        self.assertFalse((self.tracks_dir / "thumbnails/first.png").exists())

    def test_retains_files_still_referenced_by_another_track(self) -> None:
        tracks = [
            {"name": "First", "audioUrl": "audio/shared.wav", "thumbnailUrl": "thumbnails/first.png"},
            {"name": "Second", "audioUrl": "audio/shared.wav", "thumbnailUrl": "thumbnails/second.png"},
        ]
        self.write_playlist(tracks)
        shared_audio = self.tracks_dir / "audio/shared.wav"
        shared_audio.write_text("media", encoding="utf-8")

        _, warnings = delete_track(0, self.playlist_file, self.tracks_dir)

        self.assertEqual(warnings, [])
        self.assertTrue(shared_audio.exists())

    def test_does_not_delete_paths_outside_tracks_directory(self) -> None:
        outside_file = self.temporary_root / "outside.wav"
        outside_file.write_text("keep", encoding="utf-8")
        self.write_playlist([
            {"name": "First", "audioUrl": "..%2Foutside.wav", "thumbnailUrl": "thumbnails/first.png"},
        ])

        _, warnings = delete_track(0, self.playlist_file, self.tracks_dir)

        self.assertTrue(outside_file.exists())
        self.assertEqual(len(warnings), 1)
        self.assertIn("unsafe or non-local", warnings[0])


class MenuTests(unittest.TestCase):
    def test_selecting_a_track_deletes_it_and_returns_to_menu(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tracks_dir = Path(temporary_directory) / "tracks"
            (tracks_dir / "audio").mkdir(parents=True)
            (tracks_dir / "thumbnails").mkdir()
            playlist_file = tracks_dir / "tracks.json"
            track = {
                "name": "First",
                "audioUrl": "audio/first.wav",
                "thumbnailUrl": "thumbnails/first.png",
            }
            playlist_file.write_text(json.dumps([track]), encoding="utf-8")
            audio_file = tracks_dir / track["audioUrl"]
            thumbnail_file = tracks_dir / track["thumbnailUrl"]
            audio_file.write_text("audio", encoding="utf-8")
            thumbnail_file.write_text("image", encoding="utf-8")
            output = StringIO()

            with (
                patch.object(playlist_builder, "PLAYLIST_FILE", playlist_file),
                patch.object(playlist_builder, "TRACKS_DIR", tracks_dir),
                patch("builtins.input", side_effect=["1", "1", "3"]),
                redirect_stdout(output),
            ):
                self.assertEqual(main(), 0)

            self.assertEqual(json.loads(playlist_file.read_text(encoding="utf-8")), [])
            self.assertFalse(audio_file.exists())
            self.assertFalse(thumbnail_file.exists())
            self.assertIn('Deleted "First" from the playlist.', output.getvalue())

    def test_add_action_reports_unsupported(self) -> None:
        with patch("builtins.input", side_effect=["2", "3"]), patch("builtins.print") as print_mock:
            self.assertEqual(main(), 0)

        printed_text = "\n".join(str(call.args[0]) for call in print_mock.call_args_list if call.args)
        self.assertIn("Adding tracks is not supported yet.", printed_text)


if __name__ == "__main__":
    unittest.main()
