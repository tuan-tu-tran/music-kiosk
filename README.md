# Music player kiosk

This application is meant to be a music player in kiosk mode.
I can give the phone to my toddler and be assured that she'll be locked into that app
and cannot switch to any other app.
But still, she can select the song she wants to listen to, out of a predefined list of songs.

## Web application

More specifically:
- it's progressive web app to be run on an iPhone
- I can activate the IOS kiosk mode a.k.a the guided access
  In a nutshell it becomes impossible to exit the app, but the touch screen still works
- the app shows a list of predefined songs and the user can select the song they want to play.
- songs are displayed as thumbnail cards; tapping a card starts playback, pauses it, or resumes it.
- a green card frame indicates playback, an orange frame indicates a paused song, and a finished song is deselected.

The list of songs is defined in `frontend/public/tracks/tracks.json`. Each record
contains:
- the song name
- a url pointing to the audio file
- a url pointing to a thumbnail

Audio and thumbnail URLs are relative to the JSON file and point to files in the
same `frontend/public/tracks/` directory tree.

### Publish to GitHub Pages

The GitHub Actions workflow publishes the frontend to
[https://tuan-tu-tran.github.io/music-kiosk/](https://tuan-tu-tran.github.io/music-kiosk/)
when changes are pushed to `main`. To enable publishing, open the repository's
**Settings** → **Pages** and set **Build and deployment** → **Source** to
**GitHub Actions**. You can also start a deployment manually from the workflow
in the repository's **Actions** tab.

### Install on iPhone

Open the published site in Safari on the iPhone. Tap **Share** → **Add to Home Screen**, keep **Open as Web App** enabled if that option appears, and tap **Add**. Launch **Music Kiosk** from the Home Screen for a standalone, full-screen app experience.

The app shell, thumbnails, and song audio are precached for offline loading. Audio is also cached at runtime by the PWA so newly added or rebuilt track files remain available while offline.

To lock the iPhone to the player, enable **Guided Access** in **Settings** → **Accessibility** → **Guided Access**. Open Music Kiosk, triple-click the Side button (or Home button on older iPhones), then tap **Start**. Guided Access is an iOS feature and is not enabled by installing the PWA.

## Development

The web app and its tooling are in `frontend/`. From the repository root, install dependencies and start the development server with:

```sh
cd frontend
npm ci
npm run dev
```

Run `npm run build` or `npm run lint` from `frontend/` to build or lint the app. Matching tasks are available in VS Code when the repository root is open.

The playlist builder is in `playlist-builder/`. Install its Python dependency and ensure
`ffmpeg` is installed and available on `PATH`:

```sh
python -m pip install -r playlist-builder/requirements.txt
```

Run the interactive playlist builder from the repository root:

```sh
python playlist-builder/playlist_builder.py
```

To add a track without prompts, supply its YouTube URL and filename slug. The display
name is optional and defaults to the YouTube video title:

```sh
python playlist-builder/playlist_builder.py add \
  --url "https://www.youtube.com/watch?v=VIDEO_ID" \
  --slug "track-slug"
```

Or launch the **Playlist builder** task in VS Code.

### VSCode tasks

Open the repository root in VS Code to use the tasks in `.vscode/tasks.json`. Run **Terminal** → **Run Task**, then choose one of:

- **Frontend: dev** - start the Vite development server.
- **Frontend: build** - create a production build. This is the default build task, so it can also be run with **Terminal** → **Run Build Task** or `Ctrl+Shift+B`.
- **Frontend: lint** - lint the frontend code.
- **Frontend: preview** - serve the production build locally for preview.
- **Playlist builder** - manage tracks in `frontend/public/tracks/tracks.json`.

## Playlist builder

The `playlist-builder/` script manages the tracks in `frontend/public/tracks/tracks.json`.
Run it without arguments for the interactive menu, which asks to select an action:
- either delete a track
- or add a track

If the user selects delete, the script lists the track names with index numbers and asks which track
to delete. It removes that track from the JSON file and deletes its local media files unless another
track still uses them. Then it returns to the main menu. Enter `0` at the track prompt to cancel
deletion.

If the user selects add interactively, the script asks for:
- a YouTube video URL
- whether to use the video's title as the track name or enter a different name
- a filename slug containing only letters, numbers, hyphens, or underscores

The script uses the Python `yt-dlp` package to download MP3 audio and a PNG thumbnail.
The files are saved as `audio/<slug>.mp3` and `thumbnails/<slug>.png` and the track
is added to `frontend/public/tracks/tracks.json`. MP3 extraction requires ffmpeg to
be available to yt-dlp. If either filename already exists or the slug is already
used by another track, the script reports the collision without replacing files.
