import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type ArtistSortBy, type NavidromeUserMapping } from '../api'
import ArtistListView from '../components/ArtistListView'
import { useLanguage } from '../context/LanguageContext'

const POLL_INTERVAL_MS = 4000
const POLL_MAX_TICKS = 15 // ~1 minute

// Pendant ListenBrainz de RecommendedArtistsPage.tsx (Last.fm) : meme
// composant ArtistListView, meme mise en page/comportement (rafraichir,
// sonder, filtrer/trier/vue grille-liste, defilement infini). La difference
// est plus profonde que la simple source cote backend : la "graine" des
// recommandations est ici l'ecoute reelle de l'utilisateur (scrobbles,
// Navidrome -> ListenBrainz) plutot que les artistes suivis dans l'app - donc
// necessite un nom d'utilisateur ListenBrainz configure dans Reglages (pas de
// cle API/OAuth, juste le pseudo, les stats/recommandations y sont publiques).
export default function RecommendedArtistsListenbrainzPage() {
  const { t } = useLanguage()
  const [total, setTotal] = useState<number | null>(null)
  const [reloadToken, setReloadToken] = useState(0)
  const [configError, setConfigError] = useState<string | null>(null)
  const [refreshing, setRefreshing] = useState(false)
  const [refreshMessage, setRefreshMessage] = useState<string | null>(null)
  const [navidromeUsers, setNavidromeUsers] = useState<NavidromeUserMapping[]>([])
  const [navidromeUsername, setNavidromeUsername] = useState('')
  const pollRef = useRef<number | null>(null)

  // Meme table de mapping que WrapPage.tsx (voir Reglages > Utilisateurs
  // Navidrome) - choisir un utilisateur ici REMPLACE la liste de
  // recommandations stockee (une seule a la fois, pas un jeu par personne).
  useEffect(() => {
    api.getNavidromeUsers().then(setNavidromeUsers).catch(() => {})
  }, [])

  const fetchPage = useCallback(
    (params: { offset: number; limit: number; q: string; sort: ArtistSortBy }) =>
      api.getRecommendedArtistsListenbrainz(params),
    []
  )

  // Stockees comme de vrais Artist en base et rafraichies chaque nuit par le
  // scheduler (voir Reglages > ListenBrainz) - ce bouton lance le meme
  // rafraichissement a la demande. Il tourne en tache de fond cote serveur,
  // donc on sonde la liste plutot que d'attendre une reponse synchrone.
  async function refresh() {
    setRefreshing(true)
    setRefreshMessage(null)
    try {
      const result = await api.refreshRecommendedArtistsListenbrainz(navidromeUsername || null)
      setRefreshMessage(result.message)

      let ticks = 0
      pollRef.current = window.setInterval(() => {
        ticks += 1
        setReloadToken((t) => t + 1)
        if (ticks >= POLL_MAX_TICKS && pollRef.current) {
          window.clearInterval(pollRef.current)
          pollRef.current = null
        }
      }, POLL_INTERVAL_MS)
    } catch (err) {
      setRefreshMessage(err instanceof Error ? err.message : t('common.error'))
    } finally {
      setRefreshing(false)
    }
  }

  if (configError) {
    return (
      <div className="text-app-text-muted">
        <p>{configError}</p>
        <p className="mt-2">
          {t('recommendations.listenbrainz.configHintPrefix')}{' '}
          <Link to="/settings" className="text-app-accent-text hover:underline">
            {t('common.settings')}
          </Link>{' '}
          {t('recommendations.listenbrainz.configHintSuffix')}
        </p>
      </div>
    )
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
        <h1 className="text-xl font-semibold">{t('artists.tabRecommendedListenbrainz')}{total !== null ? ` (${total})` : ''}</h1>
        <div className="flex items-center gap-2">
          {navidromeUsers.length > 0 && (
            <select
              value={navidromeUsername}
              onChange={(e) => setNavidromeUsername(e.target.value)}
              className="bg-app-bg border border-app-border-strong rounded-md px-3 py-1.5 text-sm"
            >
              <option value="">{t('recommendations.noUser')}</option>
              {navidromeUsers.map((u) => (
                <option key={u.navidrome_username} value={u.navidrome_username}>
                  {u.navidrome_username}
                </option>
              ))}
            </select>
          )}
          <button
            onClick={refresh}
            disabled={refreshing}
            className="text-xs px-3 py-1.5 rounded-md bg-app-accent hover:bg-app-accent-hover disabled:opacity-50 whitespace-nowrap"
          >
            {refreshing ? t('recommendations.refreshing') : t('recommendations.refresh')}
          </button>
        </div>
      </div>
      {refreshMessage && <p className="text-sm text-app-text-muted mb-4">{refreshMessage}</p>}

      <ArtistListView
        storageKeyPrefix="recommendedLbList"
        fetchPage={fetchPage}
        reloadToken={reloadToken}
        onTotalChange={setTotal}
        emptyMessage={<p className="text-app-text-muted text-sm">{t('recommendations.emptyMessage')}</p>}
        emptyFilterMessage={t('recommendations.emptyFilterMessage')}
        onError={(err) => setConfigError(err instanceof Error ? err.message : t('common.error'))}
      />
    </div>
  )
}
