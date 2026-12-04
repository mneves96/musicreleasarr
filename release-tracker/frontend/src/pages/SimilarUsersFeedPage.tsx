import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, type SimilarUserListen } from '../api'
import { usePlayer } from '../context/PlayerContext'
import { useLanguage } from '../context/LanguageContext'
import { LoadingBlock } from '../components/Spinner'
import PlayGlyph from '../components/PlayGlyph'

// Equivalent fait-maison du "Network Feed" de listenbrainz.org ("What are
// similar users listening to?") : liste BRUTE des dernieres ecoutes
// d'utilisateurs au gout proche du notre (voir
// GET /artists/similar-users-feed), pas agregee par artiste contrairement a
// RecommendedArtistsSimilarUsersPage.tsx. Volontairement leger au chargement
// (pas de resolution MusicBrainz/YouTube pour toute la liste) - "lire" et
// "aller a l'artiste" resolvent a la demande, au clic sur une seule ligne.
export default function SimilarUsersFeedPage() {
  const { t, language } = useLanguage()
  const { playQueue } = usePlayer()
  const navigate = useNavigate()
  const [items, setItems] = useState<SimilarUserListen[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [playingKey, setPlayingKey] = useState<string | null>(null)
  const [navigatingKey, setNavigatingKey] = useState<string | null>(null)
  const [rowError, setRowError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    api.getSimilarUsersFeed()
      .then((data) => {
        if (!cancelled) setItems(data)
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : t('common.error'))
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function play(item: SimilarUserListen, key: string) {
    setRowError(null)
    setPlayingKey(key)
    try {
      const { video_id } = await api.resolveTrackPlay(item.artist, item.title)
      if (!video_id) {
        setRowError(t('similarUsersFeed.trackNotFound'))
        return
      }
      // Pas d'artist_id interne connu ici (resolu a la demande separement,
      // voir goToArtist) - 0 en placeholder, seul le lien "voir l'artiste"
      // depuis la mini-barre de lecture en patirait, cas marginal.
      playQueue(
        [{ video_id, title: item.title, artist_id: 0, artist_name: item.artist, album_title: item.album ?? '', cover_url: item.cover_url }],
        0
      )
    } catch (err) {
      setRowError(err instanceof Error ? err.message : t('common.error'))
    } finally {
      setPlayingKey(null)
    }
  }

  async function goToArtist(item: SimilarUserListen, key: string) {
    setRowError(null)
    setNavigatingKey(key)
    try {
      const artist = await api.resolveArtistPreview(item.artist)
      navigate(`/artists/${artist.id}`)
    } catch (err) {
      setRowError(err instanceof Error ? err.message : t('similarUsersFeed.artistNotFound'))
    } finally {
      setNavigatingKey(null)
    }
  }

  if (error) return <p className="text-app-text-muted text-sm">{error}</p>
  if (items === null) return <LoadingBlock />

  const localeTag = language === 'fr' ? 'fr-FR' : 'en-US'

  return (
    <div>
      <h1 className="text-xl font-semibold mb-1">{t('artists.tabSimilarUsersFeed')}</h1>
      <p className="text-sm text-app-text-faint mb-4">{t('similarUsersFeed.subtitle')}</p>
      {rowError && <p className="text-xs text-red-400 mb-3">{rowError}</p>}

      {items.length === 0 ? (
        <p className="text-sm text-app-text-faint">{t('similarUsersFeed.empty')}</p>
      ) : (
        <div className="flex flex-col gap-1.5">
          {items.map((item, i) => {
            const key = `${item.listened_by}-${item.listened_at}-${i}`
            return (
              <div key={key} className="flex items-center gap-3 bg-app-surface border border-app-border rounded-lg px-3 py-2">
                {item.cover_url ? (
                  <img src={item.cover_url} alt="" className="w-10 h-10 rounded object-cover bg-app-surface-hover shrink-0" />
                ) : (
                  <div className="w-10 h-10 rounded bg-app-surface-hover flex items-center justify-center text-base shrink-0">🎧</div>
                )}
                <div className="min-w-0 flex-1">
                  <div className="text-sm truncate">
                    <span className="font-medium">{item.title}</span>
                    <button
                      onClick={() => goToArtist(item, key)}
                      disabled={navigatingKey === key}
                      className="text-app-text-muted hover:text-app-accent-text hover:underline disabled:opacity-50"
                    >
                      {' '}
                      - {item.artist}
                    </button>
                    {item.album && <span className="text-app-text-faint"> · {item.album}</span>}
                  </div>
                  <div className="text-xs text-app-text-faint truncate">
                    {t('similarUsersFeed.listenedBy', {
                      user: item.listened_by,
                      date: item.listened_at ? new Date(item.listened_at * 1000).toLocaleString(localeTag) : '?',
                    })}
                  </div>
                </div>
                <button
                  onClick={() => play(item, key)}
                  disabled={playingKey === key}
                  className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md bg-app-surface-hover hover:bg-app-border-strong disabled:opacity-50 shrink-0"
                >
                  <PlayGlyph className="w-3.5 h-3.5" />
                  {t('player.play')}
                </button>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
