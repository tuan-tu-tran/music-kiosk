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