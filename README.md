# Music player kiosk

This application is meant to be a music player in kiosk mode.
I can give the phone to my toddler and be assured that she'll be locked into that app
and cannot switch to any other app.
But still, she can select the song she wants to listen to, out of a predefined list of songs.

More specifically:
- it's progressive web app to be run on an iPhone
- I can activate the IOS kiosk mode a.k.a the guided access
  In a nutshell it becomes impossible to exit the app, but the touch screen still works
- the app shows a list of predefined songs and the user can select the song they want to play.
- songs are displayed as thumbnail cards; tapping a card starts playback, pauses it, or resumes it.
- a green card frame indicates playback, an orange frame indicates a paused song, and a finished song is deselected.

The list of songs is fixed and each record defines:
- the song name
- a url pointing to the audio file
- a url pointing to a thumbnail

## Install on iPhone

Deploy the app to a site served over HTTPS, then open it in Safari on the iPhone. Tap **Share** → **Add to Home Screen**, keep **Open as Web App** enabled if that option appears, and tap **Add**. Launch **Music Kiosk** from the Home Screen for a standalone, full-screen app experience.

The app shell and thumbnails are cached for offline loading. Song audio is not cached and requires a network connection.

To lock the iPhone to the player, enable **Guided Access** in **Settings** → **Accessibility** → **Guided Access**. Open Music Kiosk, triple-click the Side button (or Home button on older iPhones), then tap **Start**. Guided Access is an iOS feature and is not enabled by installing the PWA.
