import { Song } from './Song'
import audio01 from './assets/tracks/audio/01.wav?url'
import audio02 from './assets/tracks/audio/02.wav?url'
import audio03 from './assets/tracks/audio/03.wav?url'
import audio04 from './assets/tracks/audio/04.wav?url'
import audio05 from './assets/tracks/audio/05.wav?url'
import audio06 from './assets/tracks/audio/06.wav?url'
import audio07 from './assets/tracks/audio/07.wav?url'
import audio08 from './assets/tracks/audio/08.wav?url'
import audio09 from './assets/tracks/audio/09.wav?url'
import audio10 from './assets/tracks/audio/10.wav?url'
import thumbnail01 from './assets/tracks/thumbnails/01.png?url'
import thumbnail02 from './assets/tracks/thumbnails/02.png?url'
import thumbnail03 from './assets/tracks/thumbnails/03.png?url'
import thumbnail04 from './assets/tracks/thumbnails/04.png?url'
import thumbnail05 from './assets/tracks/thumbnails/05.png?url'
import thumbnail06 from './assets/tracks/thumbnails/06.png?url'
import thumbnail07 from './assets/tracks/thumbnails/07.png?url'
import thumbnail08 from './assets/tracks/thumbnails/08.png?url'
import thumbnail09 from './assets/tracks/thumbnails/09.png?url'
import thumbnail10 from './assets/tracks/thumbnails/10.png?url'

export const songs: Song[] = [
  new Song('Moonlit Carousel', audio01, thumbnail01),
  new Song('Paper Planets', audio02, thumbnail02),
  new Song('Citrus Skies', audio03, thumbnail03),
  new Song('Little Lanterns', audio04, thumbnail04),
  new Song('Cloudberry Parade', audio05, thumbnail05),
  new Song('Dancing Raindrops', audio06, thumbnail06),
  new Song('Velvet Sunbeam', audio07, thumbnail07),
  new Song('Marshmallow Moon', audio08, thumbnail08),
  new Song('Tiny Treetop Train', audio09, thumbnail09),
  new Song('Stardust Picnic', audio10, thumbnail10),
]
