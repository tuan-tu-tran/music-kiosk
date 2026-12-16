import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import playlist_builder
from playlist_builder import PlaylistError, add_track, delete_track, get_video_title, main, write_tracks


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


class AddTrackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.tracks_dir = Path(self.temporary_directory.name) / "tracks"
        (self.tracks_dir / "audio").mkdir(parents=True)
        (self.tracks_dir / "thumbnails").mkdir()
        self.playlist_file = self.tracks_dir / "tracks.json"
        self.playlist_file.write_text("[]", encoding="utf-8")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_rejects_invalid_slug_before_downloading(self) -> None:
        with patch("playlist_builder.run_ytdlp") as run_ytdlp:
            with self.assertRaisesRegex(PlaylistError, "filename slug"):
                add_track(
                    "https://youtu.be/example",
                    "../outside",
                    "Track",
                    self.playlist_file,
                    self.tracks_dir,
                )

        run_ytdlp.assert_not_called()
        self.assertEqual(json.loads(self.playlist_file.read_text(encoding="utf-8")), [])

    def test_rejects_slug_referenced_by_existing_track(self) -> None:
        existing_track = {
            "name": "Existing",
            "audioUrl": "audio/used-slug.mp3",
            "thumbnailUrl": "thumbnails/existing.png",
        }
        self.playlist_file.write_text(json.dumps([existing_track]), encoding="utf-8")

        with patch("playlist_builder.run_ytdlp") as run_ytdlp:
            with self.assertRaisesRegex(PlaylistError, "already used"):
                add_track(
                    "https://youtu.be/example",
                    "used-slug",
                    "Another track",
                    self.playlist_file,
                    self.tracks_dir,
                )

        run_ytdlp.assert_not_called()

    def test_removes_downloaded_media_if_playlist_update_fails(self) -> None:
        with (
            patch("playlist_builder.run_ytdlp", side_effect=MenuTests.simulate_download),
            patch("playlist_builder.write_tracks", side_effect=PlaylistError("playlist update failed")),
        ):
            with self.assertRaisesRegex(PlaylistError, "playlist update failed"):
                add_track(
                    "https://youtu.be/example",
                    "new-track",
                    "New track",
                    self.playlist_file,
                    self.tracks_dir,
                )

        self.assertFalse((self.tracks_dir / "audio/new-track.mp3").exists())
        self.assertFalse((self.tracks_dir / "thumbnails/new-track.png").exists())
        self.assertEqual(json.loads(self.playlist_file.read_text(encoding="utf-8")), [])

    def test_batch_add_command_adds_track_without_prompting(self) -> None:
        with (
            patch.object(playlist_builder, "PLAYLIST_FILE", self.playlist_file),
            patch.object(playlist_builder, "TRACKS_DIR", self.tracks_dir),
            patch("playlist_builder.run_ytdlp", side_effect=MenuTests.simulate_download),
            patch("builtins.input", side_effect=AssertionError("batch mode must not prompt")),
            redirect_stdout(StringIO()),
        ):
            result = main([
                "add",
                "--url", "https://youtu.be/example",
                "--slug", "new-track",
                "--name", "New track",
            ])

        self.assertEqual(result, 0)
        self.assertEqual(
            json.loads(self.playlist_file.read_text(encoding="utf-8")),
            [{
                "name": "New track",
                "audioUrl": "audio/new-track.mp3",
                "thumbnailUrl": "thumbnails/new-track.png",
            }],
        )
        self.assertTrue((self.tracks_dir / "audio/new-track.mp3").is_file())
        self.assertTrue((self.tracks_dir / "thumbnails/new-track.png").is_file())

    def test_batch_add_command_returns_failure_without_adding_track(self) -> None:
        errors = StringIO()
        with (
            patch.object(playlist_builder, "PLAYLIST_FILE", self.playlist_file),
            patch.object(playlist_builder, "TRACKS_DIR", self.tracks_dir),
            patch(
                "playlist_builder.run_ytdlp",
                side_effect=PlaylistError("yt-dlp failed: download failed"),
            ),
            redirect_stderr(errors),
        ):
            result = main([
                "add",
                "--url", "https://youtu.be/example",
                "--slug", "failed-track",
                "--name", "Failed track",
            ])

        self.assertEqual(result, 1)
        self.assertEqual(json.loads(self.playlist_file.read_text(encoding="utf-8")), [])
        self.assertIn("download failed", errors.getvalue())

    def test_batch_add_command_defaults_name_to_video_title(self) -> None:
        with (
            patch.object(playlist_builder, "PLAYLIST_FILE", self.playlist_file),
            patch.object(playlist_builder, "TRACKS_DIR", self.tracks_dir),
            patch("playlist_builder.get_video_title", return_value="Video title"),
            patch("playlist_builder.run_ytdlp", side_effect=MenuTests.simulate_download),
            redirect_stdout(StringIO()),
        ):
            result = main([
                "add",
                "--url", "https://youtu.be/example",
                "--slug", "new-track",
            ])

        self.assertEqual(result, 0)
        tracks = json.loads(self.playlist_file.read_text(encoding="utf-8"))
        self.assertEqual(tracks[0]["name"], "Video title")


class YtDlpInvocationTests(unittest.TestCase):
    def test_runs_yt_dlp_as_a_python_module(self) -> None:
        with patch("playlist_builder.subprocess.run") as run:
            playlist_builder.run_ytdlp(["--version"])

        self.assertEqual(
            run.call_args.args[0],
            [playlist_builder.sys.executable, "-m", "yt_dlp", "--version"],
        )


class MenuTests(unittest.TestCase):
    @staticmethod
    def simulate_download(arguments: list[str]) -> subprocess.CompletedProcess[str]:
        output_template = Path(arguments[arguments.index("--output") + 1])
        audio_file = Path(str(output_template).replace("%(ext)s", "mp3"))
        thumbnail_file = Path(str(output_template).replace("%(ext)s", "png"))
        audio_file.write_bytes(b"mp3 data")
        thumbnail_file.write_bytes(b"png data")
        return subprocess.CompletedProcess(arguments, 0, stdout="", stderr="")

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
                self.assertEqual(main([]), 0)

            self.assertEqual(json.loads(playlist_file.read_text(encoding="utf-8")), [])
            self.assertFalse(audio_file.exists())
            self.assertFalse(thumbnail_file.exists())
            self.assertIn('Deleted "First" from the playlist.', output.getvalue())

    def test_add_action_uses_video_title_when_name_is_blank(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tracks_dir = Path(temporary_directory) / "tracks"
            (tracks_dir / "audio").mkdir(parents=True)
            (tracks_dir / "thumbnails").mkdir()
            playlist_file = tracks_dir / "tracks.json"
            playlist_file.write_text("[]", encoding="utf-8")
            output = StringIO()

            with (
                patch.object(playlist_builder, "PLAYLIST_FILE", playlist_file),
                patch.object(playlist_builder, "TRACKS_DIR", tracks_dir),
                patch(
                    "builtins.input",
                    side_effect=["2", "https://youtu.be/example", "", "new-track", "3"],
                ) as input_mock,
                patch("playlist_builder.get_video_title", return_value="Video title"),
                patch("playlist_builder.run_ytdlp", side_effect=self.simulate_download),
                redirect_stdout(output),
            ):
                self.assertEqual(main([]), 0)

            tracks = json.loads(playlist_file.read_text(encoding="utf-8"))
            self.assertEqual(
                tracks,
                [
                    {
                        "name": "Video title",
                        "audioUrl": "audio/new-track.mp3",
                        "thumbnailUrl": "thumbnails/new-track.png",
                    }
                ],
            )
            self.assertTrue((tracks_dir / "audio/new-track.mp3").is_file())
            self.assertTrue((tracks_dir / "thumbnails/new-track.png").is_file())
            self.assertEqual(
                input_mock.call_args_list[2].args[0],
                "Track name [Video title] (press Enter to use the video title): ",
            )
            self.assertIn('Added "Video title" to the playlist.', output.getvalue())

    def test_add_action_accepts_a_custom_track_name(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tracks_dir = Path(temporary_directory) / "tracks"
            (tracks_dir / "audio").mkdir(parents=True)
            (tracks_dir / "thumbnails").mkdir()
            playlist_file = tracks_dir / "tracks.json"
            playlist_file.write_text("[]", encoding="utf-8")

            with (
                patch.object(playlist_builder, "PLAYLIST_FILE", playlist_file),
                patch.object(playlist_builder, "TRACKS_DIR", tracks_dir),
                patch("builtins.input", side_effect=[
                    "2",
                    "https://www.youtube.com/watch?v=example",
                    "Custom name",
                    "custom-name",
                    "3",
                ]),
                patch("playlist_builder.get_video_title", return_value="Video title"),
                patch("playlist_builder.run_ytdlp", side_effect=self.simulate_download),
                redirect_stdout(StringIO()),
            ):
                self.assertEqual(main([]), 0)

            tracks = json.loads(playlist_file.read_text(encoding="utf-8"))
            self.assertEqual(tracks[0]["name"], "Custom name")

    def test_add_action_rejects_an_existing_slug_without_downloading(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tracks_dir = Path(temporary_directory) / "tracks"
            (tracks_dir / "audio").mkdir(parents=True)
            (tracks_dir / "thumbnails").mkdir()
            playlist_file = tracks_dir / "tracks.json"
            playlist_file.write_text("[]", encoding="utf-8")
            existing_audio = tracks_dir / "audio/existing.mp3"
            existing_audio.write_bytes(b"keep")
            errors = StringIO()

            with (
                patch.object(playlist_builder, "PLAYLIST_FILE", playlist_file),
                patch.object(playlist_builder, "TRACKS_DIR", tracks_dir),
                patch("builtins.input", side_effect=[
                    "2",
                    "https://youtu.be/example",
                    "",
                    "existing",
                    "3",
                ]),
                patch("playlist_builder.get_video_title", return_value="Video title"),
                patch("playlist_builder.run_ytdlp") as download,
                redirect_stderr(errors),
                redirect_stdout(StringIO()),
            ):
                self.assertEqual(main([]), 0)

            download.assert_not_called()
            self.assertEqual(existing_audio.read_bytes(), b"keep")
            self.assertEqual(json.loads(playlist_file.read_text(encoding="utf-8")), [])
            self.assertIn("already exists", errors.getvalue())

    def test_add_action_reports_download_failure_without_adding_a_track(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tracks_dir = Path(temporary_directory) / "tracks"
            (tracks_dir / "audio").mkdir(parents=True)
            (tracks_dir / "thumbnails").mkdir()
            playlist_file = tracks_dir / "tracks.json"
            playlist_file.write_text("[]", encoding="utf-8")
            errors = StringIO()

            with (
                patch.object(playlist_builder, "PLAYLIST_FILE", playlist_file),
                patch.object(playlist_builder, "TRACKS_DIR", tracks_dir),
                patch("builtins.input", side_effect=[
                    "2",
                    "https://youtu.be/example",
                    "",
                    "failed-track",
                    "3",
                ]),
                patch("playlist_builder.get_video_title", return_value="Video title"),
                patch(
                    "playlist_builder.run_ytdlp",
                    side_effect=PlaylistError("yt-dlp failed: download failed"),
                ),
                redirect_stderr(errors),
                redirect_stdout(StringIO()),
            ):
                self.assertEqual(main([]), 0)

            self.assertEqual(json.loads(playlist_file.read_text(encoding="utf-8")), [])
            self.assertFalse((tracks_dir / "audio/failed-track.mp3").exists())
            self.assertFalse((tracks_dir / "thumbnails/failed-track.png").exists())
            self.assertIn("download failed", errors.getvalue())

    def test_video_title_is_retrieved_using_yt_dlp(self) -> None:
        result = subprocess.CompletedProcess([], 0, stdout="  Retrieved title\n", stderr="")
        with patch("playlist_builder.run_ytdlp", return_value=result) as run_ytdlp:
            self.assertEqual(get_video_title("https://youtu.be/example"), "Retrieved title")

        run_ytdlp.assert_called_once_with(["--no-playlist", "--get-title", "https://youtu.be/example"])


if __name__ == "__main__":
    unittest.main()
