import { useSearchParams } from 'react-router-dom'
import FollowedListPage from './FollowedListPage'
import RecommendedArtistsPage from './RecommendedArtistsPage'
import RecommendedArtistsListenbrainzPage from './RecommendedArtistsListenbrainzPage'
import RecommendedArtistsSimilarUsersPage from './RecommendedArtistsSimilarUsersPage'
import SimilarUsersFeedPage from './SimilarUsersFeedPage'
import { useLanguage } from '../context/LanguageContext'

type Tab = 'followed' | 'recommended' | 'recommended-lb' | 'recommended-similar-users' | 'similar-users-feed'

const TAB_VALUES: Tab[] = ['recommended', 'recommended-lb', 'recommended-similar-users', 'similar-users-feed']

const tabClass = (active: boolean) =>
  `px-3 py-1.5 rounded-md text-sm font-medium whitespace-nowrap ${
    active ? 'bg-app-surface-hover text-app-text' : 'text-app-text-muted hover:text-app-text hover:bg-app-surface'
  }`

export default function ArtistsPage() {
  const { t } = useLanguage()
  const [params, setParams] = useSearchParams()
  const tabParam = params.get('tab')
  const tab: Tab = (TAB_VALUES as string[]).includes(tabParam ?? '') ? (tabParam as Tab) : 'followed'

  function setTab(next: Tab) {
    const nextParams = new URLSearchParams(params)
    if (next === 'followed') nextParams.delete('tab')
    else nextParams.set('tab', next)
    setParams(nextParams, { replace: true })
  }

  return (
    <div>
      <div className="flex gap-1 mb-4 border-b border-app-border pb-2 overflow-x-auto">
        <button onClick={() => setTab('followed')} className={tabClass(tab === 'followed')}>
          {t('artists.tabFollowed')}
        </button>
        <button onClick={() => setTab('recommended')} className={tabClass(tab === 'recommended')}>
          {t('artists.tabRecommendedLastfm')}
        </button>
        <button onClick={() => setTab('recommended-lb')} className={tabClass(tab === 'recommended-lb')}>
          {t('artists.tabRecommendedListenbrainz')}
        </button>
        <button onClick={() => setTab('recommended-similar-users')} className={tabClass(tab === 'recommended-similar-users')}>
          {t('artists.tabRecommendedSimilarUsers')}
        </button>
        <button onClick={() => setTab('similar-users-feed')} className={tabClass(tab === 'similar-users-feed')}>
          {t('artists.tabSimilarUsersFeed')}
        </button>
      </div>
      {tab === 'followed' && <FollowedListPage />}
      {tab === 'recommended' && <RecommendedArtistsPage />}
      {tab === 'recommended-lb' && <RecommendedArtistsListenbrainzPage />}
      {tab === 'recommended-similar-users' && <RecommendedArtistsSimilarUsersPage />}
      {tab === 'similar-users-feed' && <SimilarUsersFeedPage />}
    </div>
  )
}
