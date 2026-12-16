import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import unquote, urlsplit


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
TRACKS_DIR = REPOSITORY_ROOT / "frontend" / "public" / "tracks"
PLAYLIST_FILE = TRACKS_DIR / "tracks.json"
MEDIA_URL_FIELDS = ("audioUrl", "thumbnailUrl")
SLUG_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}\Z")


class PlaylistError(Exception):
    """Raised when the playlist cannot be safely read or updated."""


def load_tracks(playlist_file: Path) -> list[dict[str, str]]:
    try:
        with playlist_file.open(encoding="utf-8") as file:
            tracks = json.load(file)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise PlaylistError(f"{playlist_file} contains invalid JSON: {error}") from error

    if not isinstance(tracks, list):
        raise PlaylistError(f"{playlist_file} must contain a JSON array.")

    for index, track in enumerate(tracks, start=1):
        if not isinstance(track, dict):
            raise PlaylistError(f"Track {index} must be a JSON object.")
        if not isinstance(track.get("name"), str):
            raise PlaylistError(f"Track {index} must have a string 'name'.")
        for field in MEDIA_URL_FIELDS:
            if not isinstance(track.get(field), str):
                raise PlaylistError(f"Track {index} must have a string '{field}'.")

    return tracks


def resolve_media_path(tracks_dir: Path, media_url: str) -> Path | None:
    try:
        parsed_url = urlsplit(media_url)
    except ValueError:
        return None
    if parsed_url.scheme or parsed_url.netloc or parsed_url.query or parsed_url.fragment:
        return None

    decoded_path = unquote(parsed_url.path)
    normalized_url = decoded_path.replace("\\", "/")
    relative_path = PurePosixPath(normalized_url)
    windows_path = PureWindowsPath(decoded_path)
    if (
        not normalized_url
        or relative_path.is_absolute()
        or windows_path.is_absolute()
        or windows_path.drive
        or ".." in relative_path.parts
    ):
        return None

    root = tracks_dir.resolve()
    media_path = root.joinpath(*relative_path.parts)
    try:
        media_path.resolve().relative_to(root)
    except ValueError:
        return None
    return media_path


def write_tracks(playlist_file: Path, tracks: list[dict[str, str]]) -> None:
    serialized_tracks = json.dumps(tracks, indent=2, ensure_ascii=False) + "\n"
    temporary_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=playlist_file.parent,
            delete=False,
        ) as file:
            temporary_path = Path(file.name)
            file.write(serialized_tracks)
    except OSError as error:
        raise PlaylistError(f"Could not prepare an update for {playlist_file}: {error}") from error

    assert temporary_path is not None
    try:
        os.replace(temporary_path, playlist_file)
    except PermissionError as replace_error:
        try:
            with playlist_file.open("w", encoding="utf-8", newline="") as file:
                file.write(serialized_tracks)
                file.flush()
                os.fsync(file.fileno())
        except OSError as write_error:
            cleanup_error = None
            if temporary_path.exists():
                try:
                    temporary_path.unlink()
                except OSError as error:
                    cleanup_error = error
            message = (
                f"Could not replace {playlist_file}: {replace_error}. "
                f"In-place update also failed: {write_error}"
            )
            if cleanup_error is not None:
                message += f". Could not remove temporary file {temporary_path}: {cleanup_error}"
            raise PlaylistError(message) from write_error

        try:
            temporary_path.unlink()
        except OSError as cleanup_error:
            raise PlaylistError(
                f"Updated {playlist_file} in place, but could not remove "
                f"temporary file {temporary_path}: {cleanup_error}"
            ) from cleanup_error
    except OSError as error:
        if temporary_path.exists():
            try:
                temporary_path.unlink()
            except OSError as cleanup_error:
                raise PlaylistError(
                    f"Could not update {playlist_file}: {error}. "
                    f"Could not remove temporary file {temporary_path}: {cleanup_error}"
                ) from error
        raise PlaylistError(f"Could not update {playlist_file}: {error}") from error


def validate_youtube_url(video_url: str) -> None:
    try:
        parsed_url = urlsplit(video_url)
        hostname = parsed_url.hostname
    except ValueError as error:
        raise PlaylistError("Enter a valid YouTube video URL.") from error

    if (
        parsed_url.scheme not in ("http", "https")
        or parsed_url.username is not None
        or parsed_url.password is not None
        or hostname is None
        or not (
            hostname == "youtube.com"
            or hostname.endswith(".youtube.com")
            or hostname == "youtu.be"
        )
    ):
        raise PlaylistError("Enter a valid YouTube video URL.")


def get_video_title(video_url: str) -> str:
    validate_youtube_url(video_url)
    result = run_ytdlp(["--no-playlist", "--get-title", video_url])
    title = " ".join(result.stdout.splitlines()).strip()
    if not title:
        raise PlaylistError("yt-dlp did not return a video title.")
    return title


def run_ytdlp(arguments: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [sys.executable, "-m", "yt_dlp", *arguments],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.CalledProcessError as error:
        detail = (error.stderr or "").strip()
        message = f"yt-dlp failed with exit code {error.returncode}"
        if detail:
            message += f": {detail}"
        raise PlaylistError(message) from error
    except OSError as error:
        raise PlaylistError(f"Could not run yt-dlp: {error}") from error


def add_track(
    video_url: str,
    slug: str,
    name: str,
    playlist_file: Path | None = None,
    tracks_dir: Path | None = None,
) -> str:
    playlist_file = PLAYLIST_FILE if playlist_file is None else playlist_file
    tracks_dir = TRACKS_DIR if tracks_dir is None else tracks_dir
    validate_youtube_url(video_url)
    if not SLUG_PATTERN.fullmatch(slug):
        raise PlaylistError(
            "The filename slug must start with a letter or number and contain only "
            "letters, numbers, hyphens, or underscores (up to 100 characters)."
        )
    name = name.strip()
    if not name:
        raise PlaylistError("The track name cannot be empty.")

    tracks = load_tracks(playlist_file)
    audio_path = tracks_dir / "audio" / f"{slug}.mp3"
    thumbnail_path = tracks_dir / "thumbnails" / f"{slug}.png"
    targets = (audio_path, thumbnail_path)
    tracks_root = tracks_dir.resolve()
    for target in targets:
        try:
            target.resolve().relative_to(tracks_root)
        except ValueError as error:
            raise PlaylistError(f"Media target is outside the tracks directory: {target}") from error
        if target.exists() or target.is_symlink():
            raise PlaylistError(f"A file already exists for the slug '{slug}'.")

    target_keys = {target.resolve() for target in targets}
    for track in tracks:
        for field in MEDIA_URL_FIELDS:
            media_path = resolve_media_path(tracks_dir, track[field])
            if media_path is not None and media_path.resolve() in target_keys:
                raise PlaylistError(f"The slug '{slug}' is already used by another track.")

    added_media: list[Path] = []
    added_track = {
        "name": name,
        "audioUrl": f"audio/{slug}.mp3",
        "thumbnailUrl": f"thumbnails/{slug}.png",
    }
    try:
        with tempfile.TemporaryDirectory(prefix=".playlist-builder-", dir=tracks_dir) as temporary_dir:
            output_template = Path(temporary_dir) / f"{slug}.%(ext)s"
            run_ytdlp(
                [
                    "--no-playlist",
                    "--extract-audio",
                    "--audio-format",
                    "mp3",
                    "--write-thumbnail",
                    "--convert-thumbnails",
                    "png",
                    "--output",
                    str(output_template),
                    video_url,
                ]
            )

            staged_audio = Path(temporary_dir) / f"{slug}.mp3"
            staged_thumbnail = Path(temporary_dir) / f"{slug}.png"
            for media_file in (staged_audio, staged_thumbnail):
                if not media_file.is_file() or media_file.stat().st_size == 0:
                    raise PlaylistError(f"yt-dlp did not produce the expected file: {media_file.name}")

            for staged_file, target in zip((staged_audio, staged_thumbnail), targets):
                os.rename(staged_file, target)
                added_media.append(target)

        tracks.append(added_track)
        write_tracks(playlist_file, tracks)
    except (OSError, PlaylistError) as error:
        verification_error = None
        try:
            if added_track in load_tracks(playlist_file):
                added_media.clear()
        except (OSError, PlaylistError) as error_while_verifying:
            verification_error = error_while_verifying

        cleanup_errors = []
        for media_file in added_media:
            try:
                media_file.unlink()
            except OSError as cleanup_error:
                cleanup_errors.append(f"{media_file}: {cleanup_error}")

        message = str(error)
        if verification_error is not None:
            message += f"; could not verify playlist state: {verification_error}"
        if cleanup_errors:
            message += "; could not remove added media: " + "; ".join(cleanup_errors)
        if (
            isinstance(error, PlaylistError)
            and verification_error is None
            and not cleanup_errors
        ):
            raise
        raise PlaylistError(f"Could not add track: {message}") from error

    return name


def delete_track(
    track_index: int,
    playlist_file: Path | None = None,
    tracks_dir: Path | None = None,
) -> tuple[str, list[str]]:
    playlist_file = PLAYLIST_FILE if playlist_file is None else playlist_file
    tracks_dir = TRACKS_DIR if tracks_dir is None else tracks_dir
    tracks = load_tracks(playlist_file)
    if track_index < 0 or track_index >= len(tracks):
        raise PlaylistError("The selected track number is out of range.")

    selected_track = tracks[track_index]
    remaining_tracks = tracks[:track_index] + tracks[track_index + 1 :]
    remaining_media = {
        media_path.resolve()
        for track in remaining_tracks
        for field in MEDIA_URL_FIELDS
        if (media_path := resolve_media_path(tracks_dir, track[field])) is not None
    }

    write_tracks(playlist_file, remaining_tracks)

    warnings = []
    deleted_media = set()
    for field in MEDIA_URL_FIELDS:
        media_url = selected_track[field]
        media_path = resolve_media_path(tracks_dir, media_url)
        if media_path is None:
            warnings.append(f"Skipped unsafe or non-local media URL: {media_url}")
            continue

        media_key = media_path.resolve()
        if media_key in remaining_media or media_key in deleted_media:
            continue
        deleted_media.add(media_key)

        try:
            if media_path.is_file() or media_path.is_symlink():
                media_path.unlink()
            elif media_path.exists():
                warnings.append(f"Skipped media path that is not a file: {media_path}")
        except OSError as error:
            warnings.append(f"Could not delete {media_path}: {error}")

    return selected_track["name"], warnings


def delete_track_action() -> None:
    try:
        tracks = load_tracks(PLAYLIST_FILE)
        if not tracks:
            print("There are no tracks to delete.")
            return

        print("\nTracks:")
        for index, track in enumerate(tracks, start=1):
            print(f"{index}. {track['name']}")

        selection = input("Enter the number of the track to delete (or 0 to cancel): ").strip()
        if selection == "0":
            print("Deletion cancelled.")
            return
        if not selection.isdecimal():
            print("Please enter a valid track number.")
            return

        track_index = int(selection) - 1
        name, warnings = delete_track(track_index)
        print(f'Deleted "{name}" from the playlist.')
        for warning in warnings:
            print(f"Warning: {warning}", file=sys.stderr)
    except (OSError, PlaylistError) as error:
        print(f"Error: {error}", file=sys.stderr)


def add_track_action() -> None:
    try:
        video_url = input("Enter a YouTube video URL: ").strip()
        if not video_url:
            print("A YouTube video URL is required.")
            return

        title = get_video_title(video_url)
        entered_name = input(
            f"Track name [{title}] (press Enter to use the video title): "
        ).strip()
        name = entered_name or title
        slug = input("Enter a filename slug (letters, numbers, hyphens, underscores): ").strip()

        added_name = add_track(video_url, slug, name)
        print(f'Added "{added_name}" to the playlist.')
    except EOFError:
        print("\nAdding track cancelled.")
    except (OSError, PlaylistError) as error:
        print(f"Error: {error}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage the music kiosk playlist.")
    subparsers = parser.add_subparsers(dest="command")
    add_parser = subparsers.add_parser("add", help="Add a track without interactive prompts.")
    add_parser.add_argument("--url", required=True, help="YouTube video URL.")
    add_parser.add_argument("--slug", required=True, help="Filename slug for media files.")
    add_parser.add_argument(
        "--name",
        help="Track name shown in the app (defaults to the YouTube video title).",
    )
    arguments = parser.parse_args(argv)

    if arguments.command == "add":
        try:
            name = arguments.name or get_video_title(arguments.url)
            added_name = add_track(arguments.url, arguments.slug, name)
            print(f'Added "{added_name}" to the playlist.')
            return 0
        except (OSError, PlaylistError) as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1

    while True:
        print("\nPlaylist builder")
        print("1. Delete a track")
        print("2. Add a track")
        print("3. Exit")

        try:
            selection = input("Select an action: ").strip()
        except EOFError:
            print()
            return 0

        if selection == "1":
            delete_track_action()
        elif selection == "2":
            add_track_action()
        elif selection == "3":
            return 0
        else:
            print("Please select 1, 2, or 3.")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nExiting playlist builder.")
        raise SystemExit(0)
