import { useEffect, useRef, useState } from 'react'
import { songs } from './songs'

function Playlist() {
  const audioRef = useRef<HTMLAudioElement>(null)
  const activeSongIndexRef = useRef<number | null>(null)
  const playAttemptRef = useRef(0)
  const [activeSongIndex, setActiveSongIndex] = useState<number | null>(null)
  const [isPlaying, setIsPlaying] = useState(false)
  const [playbackError, setPlaybackError] = useState<string | null>(null)

  useEffect(() => {
    const audio = audioRef.current

    return () => {
      if (audio) {
        audio.pause()
        audio.removeAttribute('src')
        audio.load()
      }
    }
  }, [])

  function playSong(index: number, startFromBeginning: boolean) {
    const audio = audioRef.current
    if (!audio) return

    if (startFromBeginning) {
      audio.pause()
      audio.src = songs[index].AudioUrl
      audio.currentTime = 0
      activeSongIndexRef.current = index
      setActiveSongIndex(index)
      setIsPlaying(false)
    }

    const attempt = ++playAttemptRef.current
    setPlaybackError(null)

    void audio.play().then(() => {
      if (attempt === playAttemptRef.current) {
        setIsPlaying(true)
      }
    }).catch((error: unknown) => {
      if (attempt !== playAttemptRef.current) return

      activeSongIndexRef.current = null
      setActiveSongIndex(null)
      setIsPlaying(false)

      if (error instanceof DOMException && error.name === 'AbortError') return

      setPlaybackError(`Unable to play "${songs[index].Name}". Check its audio URL and try again.`)
    })
  }

  function handleSongClick(index: number) {
    const audio = audioRef.current
    if (!audio) return

    if (activeSongIndex === index) {
      if (isPlaying) {
        playAttemptRef.current += 1
        audio.pause()
        setIsPlaying(false)
      } else {
        playSong(index, false)
      }
      return
    }

    playSong(index, true)
  }

  function handleEnded() {
    playAttemptRef.current += 1
    activeSongIndexRef.current = null
    setActiveSongIndex(null)
    setIsPlaying(false)
  }

  function handleAudioError() {
    if (activeSongIndexRef.current === null) return

    playAttemptRef.current += 1
    activeSongIndexRef.current = null
    setActiveSongIndex(null)
    setIsPlaying(false)
    setPlaybackError('Unable to load the selected song. Check its audio URL and try again.')
  }

  return (
    <section className="playlist" aria-label="Song playlist">
      {playbackError && (
        <p className="playlist-error" role="alert">
          {playbackError}
        </p>
      )}
      <div className="playlist-grid">
        {songs.map((song, index) => {
          const isActive = activeSongIndex === index
          const cardState = isActive ? (isPlaying ? 'playing' : 'paused') : ''

          return (
            <button
              className={`song-card ${cardState}`}
              type="button"
              key={song.Name}
              aria-pressed={isActive}
              aria-label={`${isActive && isPlaying ? 'Pause' : 'Play'} ${song.Name}`}
              onClick={() => handleSongClick(index)}
            >
              <img src={song.ThumbnailUrl} alt="" className="song-thumbnail" />
              <span className="song-name">{song.Name}</span>
            </button>
          )
        })}
      </div>
      <audio
        aria-hidden="true"
        ref={audioRef}
        preload="none"
        onEnded={handleEnded}
        onError={handleAudioError}
      />
    </section>
  )
}

export default Playlist
