import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { wrapPreviewAudioUrl, type Wrap, type WrapTopAlbum, type WrapTopArtist, type WrapTopTrack } from '../api'
import { usePlayer } from '../context/PlayerContext'
import { useLanguage } from '../context/LanguageContext'
import type { TranslationKey } from '../i18n/en'

// Degrades repris de l'ancien rendu video (meme palette, voir l'historique
// de services/wrap_video.py) - purement decoratif, un par slide, cyclique.
const GRADIENTS = [
  'linear-gradient(160deg, #230745 0%, #78145a 100%)',
  'linear-gradient(160deg, #0a1446 0%, #460a78 100%)',
  'linear-gradient(160deg, #3c0a32 0%, #962814 100%)',
  'linear-gradient(160deg, #08283c 0%, #0a646e 100%)',
  'linear-gradient(160deg, #460f28 0%, #a01e3c 100%)',
  'linear-gradient(160deg, #140a3c 0%, #5a1482 100%)',
  'linear-gradient(160deg, #190837 0%, #6e0f5f 100%)',
]

// Duree utilisee uniquement pour l'animation de comptage des gros chiffres
// (useCountUp) - plus pour un defilement automatique, retire a la demande de
// l'utilisateur (on avance seulement au tap, le temps de regarder les tops).
const STAT_MS = 4500
const LIST_MS = 7500
const SPOTLIGHT_MS = 6500

type Slide =
  | { kind: 'intro'; periodLabel: string; durationMs: number; songId: string | null }
  | { kind: 'totalPlays'; value: number; durationMs: number; songId: string | null }
  | { kind: 'totalMinutes'; value: number; hours: number; durationMs: number; songId: string | null }
  | { kind: 'topArtists'; items: WrapTopArtist[]; durationMs: number; songId: string | null }
  | { kind: 'topTracks'; items: WrapTopTrack[]; durationMs: number; songId: string | null }
  | { kind: 'topAlbum'; item: WrapTopAlbum; durationMs: number; songId: string | null }
  | { kind: 'topAlbumsList'; items: WrapTopAlbum[]; durationMs: number; songId: string | null }
  | { kind: 'outro'; distinctArtists: number; hasPlaylist: boolean; durationMs: number; songId: string | null }

function buildSlides(wrap: Wrap, periodLabel: string): Slide[] {
  const stats = wrap.stats_json
  if (!stats) return []
  // Musique de fond : la piste la plus ecoutee de l'annee/du mois partout
  // SAUF sur les 3 dernieres slides "album du moment" (spotlight, top
  // albums, outro), qui utilisent plutot la piste la plus ecoutee de CET
  // album precisement (voir wrap_stats.py:top_track, resolue cote backend).
  const themeSongId = stats.top_tracks[0]?.song_id ?? null
  const albumSongId = stats.top_albums[0]?.song_id ?? themeSongId
  const slides: Slide[] = [
    { kind: 'intro', periodLabel, durationMs: STAT_MS, songId: themeSongId },
    { kind: 'totalPlays', value: stats.total_plays, durationMs: STAT_MS, songId: themeSongId },
    {
      kind: 'totalMinutes',
      value: stats.total_minutes,
      hours: Math.round(stats.total_minutes / 60),
      durationMs: STAT_MS,
      songId: themeSongId,
    },
  ]
  if (stats.top_artists.length > 0) {
    slides.push({ kind: 'topArtists', items: stats.top_artists.slice(0, 5), durationMs: LIST_MS, songId: themeSongId })
  }
  if (stats.top_tracks.length > 0) {
    slides.push({
      kind: 'topTracks',
      items: stats.top_tracks.slice(0, 10),
      durationMs: LIST_MS,
      songId: themeSongId,
    })
  }
  if (stats.top_albums.length > 0) {
    slides.push({ kind: 'topAlbum', item: stats.top_albums[0], durationMs: SPOTLIGHT_MS, songId: albumSongId })
    slides.push({
      kind: 'topAlbumsList',
      items: stats.top_albums.slice(0, 5),
      durationMs: LIST_MS,
      songId: albumSongId,
    })
  }
  slides.push({
    kind: 'outro',
    distinctArtists: stats.distinct_artists,
    hasPlaylist: !!wrap.navidrome_playlist_id,
    durationMs: STAT_MS,
    songId: albumSongId,
  })
  return slides
}

function useCountUp(target: number, durationMs: number): number {
  const [value, setValue] = useState(0)
  useEffect(() => {
    let raf = 0
    const start = performance.now()
    function tick(now: number) {
      const progress = Math.min(1, (now - start) / durationMs)
      const eased = 1 - Math.pow(1 - progress, 3)
      setValue(Math.round(target * eased))
      if (progress < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [target, durationMs])
  return value
}

function formatNumber(n: number, localeTag: string): string {
  return n.toLocaleString(localeTag)
}

function Avatar({
  src,
  fallback,
  className,
  delayMs = 0,
}: {
  src: string | null
  fallback: string
  className: string
  delayMs?: number
}) {
  const [failed, setFailed] = useState(false)
  const style = { animationDelay: `${delayMs}ms` }
  if (!src || failed) {
    return (
      <div className={`${className} animate-wrap-pop-in flex items-center justify-center bg-white/10 text-lg`} style={style}>
        {fallback}
      </div>
    )
  }
  return (
    <img
      src={src}
      alt=""
      onError={() => setFailed(true)}
      className={`${className} animate-wrap-pop-in object-cover bg-white/10`}
      style={style}
    />
  )
}

function RankedRow({ rank, image, title, subtitle, delayMs }: { rank: number; image: string | null; title: string; subtitle: string; delayMs: number }) {
  return (
    <div className="flex items-center gap-3 w-full animate-wrap-fade-in-up" style={{ animationDelay: `${delayMs}ms` }}>
      <span className="text-sm font-bold w-5 text-white/70 shrink-0">{rank}</span>
      <Avatar src={image} fallback="🎵" className="w-12 h-12 rounded-full shrink-0" delayMs={delayMs} />
      <div className="min-w-0 text-left">
        <div className="text-sm font-semibold truncate">{title}</div>
        <div className="text-xs text-white/60 truncate">{subtitle}</div>
      </div>
    </div>
  )
}

function SlideContent({
  slide,
  t,
  localeTag,
}: {
  slide: Slide
  t: (k: TranslationKey, v?: Record<string, string | number>) => string
  localeTag: string
}) {
  // Appeles inconditionnellement (regle des hooks) meme si une seule des deux
  // valeurs sert vraiment selon slide.kind - la cible vaut 0 sinon, inoffensif
  // puisque son resultat n'est jamais rendu dans les autres branches.
  const playsValue = useCountUp(slide.kind === 'totalPlays' ? slide.value : 0, slide.durationMs * 0.6)
  const minutesValue = useCountUp(slide.kind === 'totalMinutes' ? slide.value : 0, slide.durationMs * 0.6)

  switch (slide.kind) {
    case 'intro':
      return (
        <>
          <p className="text-xl font-semibold animate-wrap-fade-in-up">{t('wrap.story.yourWrap')}</p>
          <p
            className="text-4xl sm:text-5xl font-extrabold mt-2 animate-wrap-fade-in-up"
            style={{ animationDelay: '120ms' }}
          >
            {slide.periodLabel}
          </p>
          <p className="text-xs text-white/50 mt-10 animate-wrap-fade-in-up" style={{ animationDelay: '280ms' }}>
            MusicReleasarr
          </p>
        </>
      )
    case 'totalPlays':
      return (
        <>
          <p className="text-lg font-semibold animate-wrap-fade-in-up">{t('wrap.story.totalPlaysTitle')}</p>
          <p className="text-6xl font-extrabold mt-4 tabular-nums">{formatNumber(playsValue, localeTag)}</p>
        </>
      )
    case 'totalMinutes':
      return (
        <>
          <p className="text-lg font-semibold animate-wrap-fade-in-up">{t('wrap.story.minutesTitle')}</p>
          <p className="text-6xl font-extrabold mt-4 tabular-nums">{formatNumber(minutesValue, localeTag)}</p>
          <p className="text-sm text-white/60 mt-3 animate-wrap-fade-in-up" style={{ animationDelay: '200ms' }}>
            {t('wrap.story.minutesSub', { hours: formatNumber(slide.hours, localeTag) })}
          </p>
        </>
      )
    case 'topArtists':
      return (
        <div className="w-full max-w-xs">
          <p className="text-lg font-semibold mb-6 animate-wrap-fade-in-up">{t('wrap.story.topArtistsTitle')}</p>
          <div className="flex flex-col gap-4">
            {slide.items.map((a, i) => (
              <RankedRow
                key={a.name}
                rank={i + 1}
                image={a.image_url}
                title={a.name}
                subtitle={`${formatNumber(a.plays, localeTag)} ${t('wrap.story.playsSuffix')}`}
                delayMs={120 + i * 140}
              />
            ))}
          </div>
        </div>
      )
    case 'topTracks':
      return (
        <div className="w-full max-w-xs max-h-full overflow-y-auto">
          <p className="text-lg font-semibold mb-6 animate-wrap-fade-in-up">{t('wrap.story.topTracksTitle')}</p>
          <div className="flex flex-col gap-4">
            {slide.items.map((tr, i) => (
              <RankedRow
                key={`${tr.artist}-${tr.track}`}
                rank={i + 1}
                image={tr.image_url}
                title={tr.track}
                subtitle={`${tr.artist} · ${formatNumber(tr.plays, localeTag)} ${t('wrap.story.playsSuffix')}`}
                delayMs={120 + i * 90}
              />
            ))}
          </div>
        </div>
      )
    case 'topAlbum':
      return (
        <>
          <p className="text-lg font-semibold animate-wrap-fade-in-up">{t('wrap.story.topAlbumTitle')}</p>
          <Avatar src={slide.item.image_url} fallback="💿" className="w-44 h-44 rounded-xl shadow-2xl mt-6" delayMs={120} />
          <p className="text-2xl font-extrabold mt-5 animate-wrap-fade-in-up" style={{ animationDelay: '260ms' }}>
            {slide.item.album}
          </p>
          <p className="text-sm text-white/60 animate-wrap-fade-in-up" style={{ animationDelay: '320ms' }}>
            {slide.item.artist}
          </p>
        </>
      )
    case 'topAlbumsList':
      return (
        <div className="w-full max-w-xs">
          <p className="text-lg font-semibold mb-6 animate-wrap-fade-in-up">{t('wrap.story.topAlbumsListTitle')}</p>
          <div className="flex flex-col gap-4">
            {slide.items.map((al, i) => (
              <RankedRow
                key={`${al.artist}-${al.album}`}
                rank={i + 1}
                image={al.image_url}
                title={al.album}
                subtitle={`${al.artist} · ${formatNumber(al.plays, localeTag)} ${t('wrap.story.playsSuffix')}`}
                delayMs={120 + i * 140}
              />
            ))}
          </div>
        </div>
      )
    case 'outro':
      return (
        <>
          <p className="text-3xl font-extrabold animate-wrap-fade-in-up">{t('wrap.story.outroTitle')}</p>
          <p className="text-sm text-white/70 mt-3 animate-wrap-fade-in-up" style={{ animationDelay: '150ms' }}>
            {t('wrap.story.outroSub', { count: slide.distinctArtists })}
          </p>
          {slide.hasPlaylist && (
            <p
              className="mt-8 text-sm font-semibold bg-white/15 rounded-full px-4 py-2 animate-wrap-fade-in-up"
              style={{ animationDelay: '320ms' }}
            >
              {t('wrap.story.playlistReady')}
            </p>
          )}
        </>
      )
  }
}

export default function WrapStoryPlayer({ wrap, periodLabel, onClose }: { wrap: Wrap; periodLabel: string; onClose: () => void }) {
  const { t, language } = useLanguage()
  const player = usePlayer()
  const slides = useMemo(() => buildSlides(wrap, periodLabel), [wrap, periodLabel])
  const [index, setIndex] = useState(0)
  const audioRef = useRef<HTMLAudioElement>(null)
  // Piste jouee par le slide PRECEDENT - permet de ne pas reinitialiser la
  // lecture quand deux slides consecutifs partagent la meme musique (voir
  // l'effet audio plus bas).
  const lastSongIdRef = useRef<string | null>(null)

  const slide = slides[index]

  // Un seul lecteur audio global dans l'app (iframe YouTube, voir
  // PlayerContext) - aucune coordination existante, on le coupe nous-memes
  // pour ne pas superposer deux sources sonores.
  useEffect(() => {
    player.close()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const goNext = useCallback(() => setIndex((i) => Math.min(slides.length - 1, i + 1)), [slides.length])
  const goPrev = useCallback(() => setIndex((i) => Math.max(0, i - 1)), [])

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose()
      else if (e.key === 'ArrowRight') goNext()
      else if (e.key === 'ArrowLeft') goPrev()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [goNext, goPrev, onClose])

  // Musique de fond : ne redemarre que si le slide change de piste (sinon
  // elle continue de jouer normalement, sans coupure, entre deux slides qui
  // partagent le meme morceau) - boucle tant que le slide reste affiche,
  // l'utilisateur controlant lui-meme le rythme (pas de defilement force).
  useEffect(() => {
    const audio = audioRef.current
    if (!audio || !slide) return
    if (slide.songId === lastSongIdRef.current) return
    lastSongIdRef.current = slide.songId
    if (slide.songId) {
      audio.src = wrapPreviewAudioUrl(slide.songId)
      audio.loop = true
      audio.volume = 0.8
      audio.play().catch(() => {})
    } else {
      audio.pause()
      audio.removeAttribute('src')
    }
  }, [slide])

  useEffect(() => {
    return () => {
      audioRef.current?.pause()
    }
  }, [])

  if (!slide) return null
  const localeTag = language === 'fr' ? 'fr-FR' : 'en-US'

  return (
    <div className="fixed inset-0 bg-black z-50 flex items-center justify-center">
      {/* eslint-disable-next-line jsx-a11y/media-has-caption */}
      <audio ref={audioRef} />
      <div
        className="relative w-full h-full sm:w-[420px] sm:h-[90vh] sm:max-h-[860px] sm:rounded-2xl overflow-hidden text-white select-none"
        style={{ background: GRADIENTS[index % GRADIENTS.length] }}
      >
        {/* Indicateur de position, pas une barre de progression temporisee -
            on avance seulement au tap, jamais automatiquement. */}
        <div className="absolute top-0 left-0 right-0 flex gap-1 p-3 z-20">
          {slides.map((_, i) => (
            <div key={i} className={`flex-1 h-1 rounded-full ${i <= index ? 'bg-white' : 'bg-white/25'}`} />
          ))}
        </div>

        <button
          onClick={onClose}
          aria-label={t('wrap.story.close')}
          className="absolute top-5 right-3 z-20 w-8 h-8 flex items-center justify-center text-white/80 hover:text-white text-xl"
        >
          ✕
        </button>

        <div key={index} className="absolute inset-0 flex flex-col items-center justify-center px-8 text-center">
          <SlideContent slide={slide} t={t} localeTag={localeTag} />
        </div>

        <button
          aria-label={t('wrap.story.previous')}
          className="absolute left-0 top-0 bottom-0 w-1/3 z-10"
          onClick={goPrev}
        />
        <button
          aria-label={t('wrap.story.next')}
          className="absolute right-0 top-0 bottom-0 w-2/3 z-10"
          onClick={goNext}
        />
      </div>
    </div>
  )
}
