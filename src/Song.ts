export class Song {
  Name: string
  AudioUrl: string
  ThumbnailUrl: string

  constructor(
    name: string,
    audioUrl: string,
    thumbnailUrl: string,
  ) {
    this.Name = name
    this.AudioUrl = audioUrl
    this.ThumbnailUrl = thumbnailUrl
  }
}
