import { useEffect, useRef, useState } from 'react'
import type { Song } from './Song'

function isSongList(data: unknown): data is Song[] {
  return Array.isArray(data) && data.every((song: unknown) =>
    typeof song === 'object'
    && song !== null
    && 'name' in song
    && typeof song.name === 'string'
    && 'audioUrl' in song
    && typeof song.audioUrl === 'string'
    && 'thumbnailUrl' in song
    && typeof song.thumbnailUrl === 'string',
  )
}

function Playlist() {
  const audioRef = useRef<HTMLAudioElement>(null)
  const activeSongIndexRef = useRef<number | null>(null)
  const playAttemptRef = useRef(0)
  const [songs, setSongs] = useState<Song[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [activeSongIndex, setActiveSongIndex] = useState<number | null>(null)
  const [isPlaying, setIsPlaying] = useState(false)
  const [playbackError, setPlaybackError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()

    async function loadSongs() {
      try {
        const tracksUrl = new URL(
          `${import.meta.env.BASE_URL}tracks/tracks.json`,
          window.location.href,
        )
        const response = await fetch(tracksUrl, { signal: controller.signal })
        if (!response.ok) {
          throw new Error(`Request failed with status ${response.status}`)
        }

        const data: unknown = await response.json()
        if (!isSongList(data)) {
          throw new Error('The tracks file has an invalid format')
        }

        setSongs(data.map(song => ({
          ...song,
          audioUrl: new URL(song.audioUrl, response.url).href,
          thumbnailUrl: new URL(song.thumbnailUrl, response.url).href,
        })))
      } catch (error) {
        if (controller.signal.aborted) return
        setLoadError(
          error instanceof Error
            ? `Unable to load the playlist: ${error.message}.`
            : 'Unable to load the playlist.',
        )
      } finally {
        if (!controller.signal.aborted) setIsLoading(false)
      }
    }

    void loadSongs()
    return () => controller.abort()
  }, [])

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
      audio.src = songs[index].audioUrl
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

      setPlaybackError(`Unable to play "${songs[index].name}". Check its audio URL and try again.`)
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
      {isLoading && <p role="status">Loading playlist…</p>}
      {loadError && (
        <p className="playlist-error" role="alert">
          {loadError}
        </p>
      )}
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
              key={song.name}
              aria-pressed={isActive}
              aria-label={`${isActive && isPlaying ? 'Pause' : 'Play'} ${song.name}`}
              onClick={() => handleSongClick(index)}
            >
              <img src={song.thumbnailUrl} alt="" className="song-thumbnail" />
              <span className="song-name">{song.name}</span>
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
