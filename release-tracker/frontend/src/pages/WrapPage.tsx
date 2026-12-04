import { useCallback, useEffect, useRef, useState } from 'react'
import { api, type NavidromeUserMapping, type Wrap, type WrapPeriodType, type WrapStatus } from '../api'
import { LoadingBlock } from '../components/Spinner'
import PlayGlyph from '../components/PlayGlyph'
import WrapStoryPlayer from '../components/WrapStoryPlayer'
import { useLanguage } from '../context/LanguageContext'

const POLL_MS = 3000

const STATUS_DOT: Record<WrapStatus, string> = {
  generating: 'bg-amber-400 animate-pulse',
  done: 'bg-green-500',
  error: 'bg-red-500',
}

function periodLabel(wrap: Wrap, language: string): string {
  const localeTag = language === 'fr' ? 'fr-FR' : 'en-US'
  const start = new Date(wrap.period_start)
  if (wrap.period_type === 'year') return String(start.getUTCFullYear())
  return start.toLocaleDateString(localeTag, { month: 'long', year: 'numeric', timeZone: 'UTC' })
}

export default function WrapPage() {
  const { t, language } = useLanguage()
  const [wraps, setWraps] = useState<Wrap[] | null>(null)
  const [periodType, setPeriodType] = useState<WrapPeriodType>('year')
  const [navidromeUsers, setNavidromeUsers] = useState<NavidromeUserMapping[]>([])
  const [navidromeUsername, setNavidromeUsername] = useState('')
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [playing, setPlaying] = useState<Wrap | null>(null)
  const wasRunningRef = useRef(false)

  const refresh = useCallback(() => api.wrap.list().then(setWraps).catch(() => {}), [])

  useEffect(() => {
    refresh()
  }, [refresh])

  // Liste des mappings utilisateur Navidrome <-> ListenBrainz (voir
  // Reglages > Utilisateurs Navidrome) pour le selecteur "pour qui" - echec
  // silencieux acceptable ici, le selecteur reste alors vide/par defaut.
  useEffect(() => {
    api.getNavidromeUsers().then(setNavidromeUsers).catch(() => {})
  }, [])

  // Sonde seulement tant qu'au moins un wrap est en cours de generation -
  // meme patron que LyricsPage.tsx (job.running), pas un minuteur fixe.
  const running = wraps?.some((w) => w.status === 'generating') ?? false
  useEffect(() => {
    if (!running) return
    wasRunningRef.current = true
    const interval = window.setInterval(() => refresh(), POLL_MS)
    return () => window.clearInterval(interval)
  }, [running, refresh])

  useEffect(() => {
    if (running || !wasRunningRef.current) return
    wasRunningRef.current = false
    refresh()
  }, [running, refresh])

  async function generate() {
    setGenerating(true)
    setError(null)
    try {
      await api.wrap.create(periodType, navidromeUsername || null)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : t('wrap.createFailed'))
    } finally {
      setGenerating(false)
    }
  }

  // Suppression confirmee (pas optimiste-sans-confirmation comme MeTube/
  // Backlog) : un wrap est bien plus coûteux a regenerer qu'une entree de
  // telechargement, et supprime aussi la playlist Navidrome associee.
  async function remove(wrap: Wrap) {
    if (!window.confirm(t('wrap.deleteConfirm'))) return
    setWraps((list) => (list ? list.filter((w) => w.id !== wrap.id) : list))
    try {
      await api.wrap.delete(wrap.id)
    } catch (err) {
      setError(err instanceof Error ? err.message : t('common.error'))
      refresh()
    }
  }

  if (wraps === null) return <LoadingBlock />

  return (
    <div>
      <h1 className="text-xl font-semibold mb-1">{t('wrap.title')}</h1>
      <p className="text-sm text-app-text-faint mb-4">{t('wrap.subtitle')}</p>

      <div className="bg-app-surface border border-app-border rounded-lg p-4 mb-6 flex items-end gap-3 flex-wrap">
        <label className="flex flex-col gap-1 text-xs text-app-text-muted">
          {t('wrap.periodLabel')}
          <select
            value={periodType}
            onChange={(e) => setPeriodType(e.target.value as WrapPeriodType)}
            className="bg-app-bg border border-app-border-strong rounded-md px-3 py-2 text-sm"
          >
            <option value="year">{t('wrap.periodYear')}</option>
            <option value="month">{t('wrap.periodMonth')}</option>
          </select>
        </label>
        {navidromeUsers.length > 0 && (
          <label className="flex flex-col gap-1 text-xs text-app-text-muted">
            {t('wrap.navidromeUserLabel')}
            <select
              value={navidromeUsername}
              onChange={(e) => setNavidromeUsername(e.target.value)}
              className="bg-app-bg border border-app-border-strong rounded-md px-3 py-2 text-sm"
            >
              <option value="">{t('wrap.noUser')}</option>
              {navidromeUsers.map((u) => (
                <option key={u.navidrome_username} value={u.navidrome_username}>
                  {u.navidrome_username}
                </option>
              ))}
            </select>
          </label>
        )}
        <button
          onClick={generate}
          disabled={generating}
          className="px-4 py-2 rounded-md bg-app-accent hover:bg-app-accent-hover disabled:opacity-50 text-sm whitespace-nowrap"
        >
          {generating ? t('wrap.generating') : t('wrap.generate')}
        </button>
        {error && <span className="text-xs text-red-400">{error}</span>}
      </div>

      {wraps.length === 0 ? (
        <p className="text-sm text-app-text-faint">{t('wrap.noWraps')}</p>
      ) : (
        <div className="flex flex-col gap-2">
          {wraps.map((wrap) => (
            <div key={wrap.id} className="flex items-center gap-3 bg-app-surface border border-app-border rounded-lg px-4 py-3">
              <span className={`w-2 h-2 rounded-full shrink-0 ${STATUS_DOT[wrap.status]}`} />
              <div className="min-w-0 flex-1">
                <div className="text-sm font-medium">
                  {periodLabel(wrap, language)}
                  {wrap.navidrome_username && <span className="text-app-text-faint"> · {wrap.navidrome_username}</span>}
                </div>
                <div className="text-xs text-app-text-faint truncate">
                  {wrap.status === 'generating' && t('wrap.statusGenerating')}
                  {wrap.status === 'error' && (wrap.error_message || t('wrap.statusError'))}
                  {wrap.status === 'done' && (
                    <>
                      {t('wrap.statusDone')}
                      {wrap.navidrome_playlist_id && ` · ${t('wrap.playlistLinked')}`}
                    </>
                  )}
                </div>
              </div>
              {wrap.status === 'done' && (
                <button
                  onClick={() => setPlaying(wrap)}
                  className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-md bg-app-surface-hover hover:bg-app-border-strong shrink-0"
                >
                  <PlayGlyph className="w-3.5 h-3.5" />
                  {t('wrap.play')}
                </button>
              )}
              <button
                onClick={() => remove(wrap)}
                className="text-xs px-3 py-1.5 rounded-md bg-app-surface-hover hover:bg-red-900/50 shrink-0"
              >
                {t('wrap.delete')}
              </button>
            </div>
          ))}
        </div>
      )}

      {playing && <WrapStoryPlayer wrap={playing} periodLabel={periodLabel(playing, language)} onClose={() => setPlaying(null)} />}
    </div>
  )
}
