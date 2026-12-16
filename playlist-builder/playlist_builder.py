import json
import os
import sys
import tempfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import unquote, urlsplit


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
TRACKS_DIR = REPOSITORY_ROOT / "frontend" / "public" / "tracks"
PLAYLIST_FILE = TRACKS_DIR / "tracks.json"
MEDIA_URL_FIELDS = ("audioUrl", "thumbnailUrl")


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


def main() -> int:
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
            print("Adding tracks is not supported yet.")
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
