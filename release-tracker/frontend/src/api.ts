import type { TranslationKey } from './i18n/en'

export type ReleaseType = 'album' | 'ep' | 'single' | 'compilation' | 'other'
export type OwnershipStatus = 'unknown' | 'owned' | 'missing'
export type DownloadStatus = 'not_requested' | 'queued' | 'downloaded' | 'failed'

export interface ArtistSearchResult {
  musicbrainz_id: string
  name: string
  disambiguation: string | null
  image_url: string | null
  already_followed: boolean
  country: string | null
  area_name: string | null
  artist_type: string | null
}

export interface ArtistSearchPage {
  results: ArtistSearchResult[]
  total: number
  offset: number
  limit: number
}

export interface ArtistSearchFilters {
  country?: string
  type?: string
  tag?: string
}

export interface Artist {
  id: number
  name: string
  image_url: string | null
  musicbrainz_id: string
  deezer_id: string | null
  lastfm_url: string | null
  spotify_id: string | null
  ytmusic_url: string | null
  country: string | null
  area_name: string | null
  bio: string | null
  album_count: number
  release_count: number
  latest_release_date: string | null
  is_followed: boolean
  is_recommended: boolean
  recommended_because: { id: number | null; name: string }[]
  is_recommended_lb: boolean
  recommended_because_lb: { id: number | null; name: string }[]
  is_recommended_similar_users: boolean
  recommended_because_similar_users: { id: number | null; name: string }[]
  notify_enabled: boolean
  auto_download: boolean
  followed_release_types: ReleaseType[]
}

export interface Release {
  id: number
  artist_id: number
  artist_name: string
  artist_image_url: string | null
  title: string
  release_type: ReleaseType
  release_date: string | null
  cover_url: string | null
  musicbrainz_id: string
  deezer_id: string | null
  lastfm_url: string | null
  spotify_id: string | null
  youtube_music_url: string | null
  ownership_status: OwnershipStatus
  download_status: DownloadStatus
  download_error: string | null
  notified_at: string | null
}

export interface ArtistWithReleases extends Artist {
  releases: Release[]
}

export type ArtistSortBy = 'name' | 'albums' | 'latest'

export interface ArtistPage {
  results: Artist[]
  total: number
  offset: number
  limit: number
}

export interface ReleasePage {
  results: Release[]
  total: number
  offset: number
  limit: number
}

export interface Track {
  title: string
  video_id: string
  duration: string | null
  owned: boolean | null
  featured_artists: string[]
}

export interface TopTrack {
  title: string
  playcount: number | null
  listeners: number | null
  album_title: string | null
  release_date: string | null
  cover_url: string | null
  video_id: string | null
  release_id: number | null
  featured_artists: string[]
}

export interface SimilarArtist {
  name: string
  image_url: string | null
  musicbrainz_id: string
  country: string | null
  area_name: string | null
}

export interface SimilarUserListen {
  title: string
  artist: string
  album: string | null
  cover_url: string | null
  listened_by: string
  listened_at: number | null
}

export type TaggingStatus = 'needs_review' | 'done' | 'error'

export interface TaggingItem {
  id: number
  release_id: number | null
  artist_name: string | null
  release_title: string | null
  release_cover_url: string | null
  release_date: string | null
  source_folder: string
  source_path: string
  relative_path: string
  original_filename: string
  status: TaggingStatus
  suggested_track_title: string | null
  suggested_track_number: number | null
  suggested_disc_number: number | null
  match_score: number | null
  target_path: string | null
  error_message: string | null
  created_at: string
}

export interface TrackChoice {
  title: string
  position: number
  disc_number: number
  recording_id: string | null
  release_mbid: string | null
  artist_credit: string | null
}

export interface TaggingConfirmPayload {
  track_title: string
  track_number?: number | null
  disc_number?: number | null
  recording_id?: string | null
  release_mbid?: string | null
  track_artist_credit?: string | null
}

export interface ReleaseGroupChoice {
  musicbrainz_id: string
  title: string
  release_type: ReleaseType
  release_date: string | null
}

export type TaggingSearchScope = 'followed' | 'musicbrainz'

export interface ReleaseCreatePayload {
  artist_musicbrainz_id: string
  artist_name: string
  release_group_musicbrainz_id: string
  release_title: string
  release_type: ReleaseType
  release_date?: string | null
}

export interface ReleaseCard {
  release_id: number
  artist_name: string
  release_title: string
  cover_url: string | null
  release_date: string | null
  release_type: ReleaseType
}

export interface Settings {
  metube_url: string | null
  metube_public_url: string | null
  navidrome_url: string | null
  navidrome_username: string | null
  navidrome_password: string | null
  lastfm_api_key: string | null
  lastfm_api_secret: string | null
  lastfm_session_key: string | null
  lastfm_username: string | null
  smtp_host: string | null
  smtp_port: number | null
  smtp_user: string | null
  smtp_password: string | null
  smtp_from: string | null
  smtp_to: string | null
  notify_email_enabled: boolean
  pushbullet_token: string | null
  notify_pushbullet_enabled: boolean
  scan_cron: string
  lastfm_recommendations_cron: string
  listenbrainz_username: string | null
  listenbrainz_recommendations_cron: string
  calendar_token: string | null
  tagging_downloads_path: string
  tagging_library_path: string
}

export interface GenreStat {
  name: string
  song_count: number
  percent: number
}

export interface NavidromeStats {
  artist_count: number
  album_count: number
  song_count: number
  scanning: boolean
  last_scan_count: number | null
  top_genres: GenreStat[]
  web_url: string | null
}

export interface NowPlayingEntry {
  username: string | null
  title: string | null
  artist: string | null
  album: string | null
  minutes_ago: number | null
  player_name: string | null
  cover_art_id: string | null
}

export interface RecentlyPlayedAlbum {
  id: string
  name: string
  artist: string | null
  play_count: number | null
  played: string | null
}

export interface RecentlyAddedAlbum {
  id: string
  name: string
  artist: string | null
  cover_art_id: string | null
  created: string | null
}

export interface StarredAlbum {
  id: string
  name: string
  artist: string | null
  cover_art_id: string | null
}

export interface NavidromeStarred {
  artist_names: string[]
  albums: StarredAlbum[]
  song_count: number
}

export interface AlbumDecade {
  decade: string
  count: number
}

export interface LastfmScrobbleStats {
  username: string
  playcount: number
  url: string | null
}

export interface ListenbrainzScrobbleStats {
  username: string
  listen_count: number
}

export interface ScrobblingStats {
  lastfm: LastfmScrobbleStats | null
  listenbrainz: ListenbrainzScrobbleStats | null
}

export interface RedditPost {
  title: string
  url: string | null
  author: string
  published_at: string | null
  preview: string
}

export interface GithubRelease {
  version: string
  url: string | null
  published_at: string | null
  preview: string
}

export type WrapPeriodType = 'year' | 'month'
export type WrapStatus = 'generating' | 'done' | 'error'

export interface WrapTopArtist {
  name: string
  plays: number
  image_url: string | null
}
export interface WrapTopTrack {
  artist: string
  track: string
  plays: number
  image_url: string | null
  song_id: string | null
}
export interface WrapTopAlbum {
  artist: string
  album: string
  plays: number
  image_url: string | null
  song_id: string | null
}
export interface WrapStats {
  total_plays: number
  distinct_artists: number
  total_minutes: number
  top_artists: WrapTopArtist[]
  top_tracks: WrapTopTrack[]
  top_albums: WrapTopAlbum[]
}

export interface Wrap {
  id: number
  period_type: WrapPeriodType
  period_start: string
  period_end: string
  status: WrapStatus
  error_message: string | null
  navidrome_playlist_id: string | null
  navidrome_username: string | null
  stats_json: WrapStats | null
  created_at: string
}

export interface NavidromeUserMapping {
  navidrome_username: string
  listenbrainz_username: string | null
}

export function wrapPreviewAudioUrl(songId: string): string {
  return `/api/wrap/preview-audio?song_id=${encodeURIComponent(songId)}`
}

export interface AuthStatus {
  needs_setup: boolean
  authenticated: boolean
  username: string | null
}

export interface TestConnectionResult {
  ok: boolean
  message: string
}

export type MetubeStatus = 'pending' | 'preparing' | 'downloading' | 'finished' | 'error' | 'scheduled'

export interface MetubeItem {
  id: string
  title: string | null
  url: string
  status: MetubeStatus
  percent: number | null
  speed: number | null
  eta: number | null
  size: number | null
  msg: string | null
  error: string | null
  filename: string | null
  quality: string | null
  format: string | null
  download_type: string | null
  folder: string | null
}

export interface MetubeHistory {
  queue: MetubeItem[]
  pending: MetubeItem[]
  done: MetubeItem[]
}

export interface MetubeAddPayload {
  url: string
  download_type: 'video' | 'audio' | 'captions' | 'thumbnail'
  quality: string
  format?: string
  folder?: string
  custom_name_prefix?: string
  auto_start?: boolean
}

export type LyricsStatus = 'missing' | 'plain' | 'synced'

export interface LyricsStats {
  total: number
  missing: number
  plain: number
  synced: number
  update_candidates: number
  not_found_recently: number
  errors: number
  last_scan_at: string | null
}

export interface LyricsErrorGroup {
  category: string
  count: number
  example_path: string
  example_detail: string | null
}

export interface LyricsJob {
  kind: 'scan' | 'update' | null
  running: boolean
  processed: number
  total: number
  updated: number
  not_found: number
  errors: number
  started_at: string | null
  finished_at: string | null
  message: string | null
}

export interface LyricsTrack {
  id: number
  path: string
  artist: string | null
  title: string | null
  album: string | null
  status: LyricsStatus
  source: string | null
  lookup_at: string | null
  lookup_result: string | null
  lookup_error: string | null
  lookup_error_detail: string | null
}

export interface LyricsTrackPage {
  items: LyricsTrack[]
  total: number
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const resp = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (resp.status === 401) {
    // La session a expire ou a ete invalidee (changement de mot de passe sur un
    // autre onglet, etc.) - previent AuthGate pour qu'il reaffiche l'ecran de
    // connexion, plutot que de laisser chaque page geter un 401 individuellement.
    window.dispatchEvent(new Event('auth:unauthorized'))
  }
  if (!resp.ok) {
    const body = await resp.text()
    throw new Error(`${resp.status} ${resp.statusText} : ${body}`)
  }
  if (resp.status === 204) return undefined as T
  return resp.json() as Promise<T>
}

const SEARCH_PAGE_SIZE = 20

export const api = {
  searchArtists: (q: string, offset = 0, filters: ArtistSearchFilters = {}) => {
    const params = new URLSearchParams({ q, offset: String(offset), limit: String(SEARCH_PAGE_SIZE) })
    if (filters.country) params.set('country', filters.country)
    if (filters.type) params.set('type', filters.type)
    if (filters.tag) params.set('tag', filters.tag)
    return request<ArtistSearchPage>(`/search/artists?${params.toString()}`)
  },

  listFollowedArtists: (params: { offset?: number; limit?: number; q?: string; sort?: ArtistSortBy } = {}) => {
    const qs = new URLSearchParams()
    qs.set('offset', String(params.offset ?? 0))
    qs.set('limit', String(params.limit ?? 30))
    if (params.q) qs.set('q', params.q)
    if (params.sort) qs.set('sort', params.sort)
    return request<ArtistPage>(`/artists?${qs.toString()}`)
  },

  getRecommendedArtists: (params: { offset?: number; limit?: number; q?: string; sort?: ArtistSortBy } = {}) => {
    const qs = new URLSearchParams()
    qs.set('offset', String(params.offset ?? 0))
    qs.set('limit', String(params.limit ?? 30))
    if (params.q) qs.set('q', params.q)
    if (params.sort) qs.set('sort', params.sort)
    return request<ArtistPage>(`/artists/recommended?${qs.toString()}`)
  },
  refreshRecommendedArtists: () => request<TestConnectionResult>('/artists/recommended/refresh', { method: 'POST' }),

  getRecommendedArtistsListenbrainz: (params: { offset?: number; limit?: number; q?: string; sort?: ArtistSortBy } = {}) => {
    const qs = new URLSearchParams()
    qs.set('offset', String(params.offset ?? 0))
    qs.set('limit', String(params.limit ?? 30))
    if (params.q) qs.set('q', params.q)
    if (params.sort) qs.set('sort', params.sort)
    return request<ArtistPage>(`/artists/recommended-listenbrainz?${qs.toString()}`)
  },
  refreshRecommendedArtistsListenbrainz: (navidromeUsername?: string | null) =>
    request<TestConnectionResult>('/artists/recommended-listenbrainz/refresh', {
      method: 'POST',
      body: JSON.stringify({ navidrome_username: navidromeUsername || null }),
    }),

  getRecommendedArtistsSimilarUsers: (params: { offset?: number; limit?: number; q?: string; sort?: ArtistSortBy } = {}) => {
    const qs = new URLSearchParams()
    qs.set('offset', String(params.offset ?? 0))
    qs.set('limit', String(params.limit ?? 30))
    if (params.q) qs.set('q', params.q)
    if (params.sort) qs.set('sort', params.sort)
    return request<ArtistPage>(`/artists/recommended-similar-users?${qs.toString()}`)
  },
  refreshRecommendedArtistsSimilarUsers: () =>
    request<TestConnectionResult>('/artists/recommended-similar-users/refresh', { method: 'POST' }),

  getSimilarUsersFeed: () => request<SimilarUserListen[]>('/artists/similar-users-feed'),
  resolveTrackPlay: (artist: string, title: string) =>
    request<{ video_id: string | null }>('/artists/resolve-track-play', { method: 'POST', body: JSON.stringify({ artist, title }) }),
  resolveArtistPreview: (artistName: string) =>
    request<Artist>('/artists/resolve-artist-preview', { method: 'POST', body: JSON.stringify({ artist_name: artistName }) }),

  followArtist: (payload: {
    musicbrainz_id: string
    notify_enabled: boolean
    auto_download: boolean
    followed_release_types: ReleaseType[]
  }) => request<Artist>('/artists', { method: 'POST', body: JSON.stringify(payload) }),

  getArtist: (id: number) => request<ArtistWithReleases>(`/artists/${id}`),

  previewArtist: (musicbrainz_id: string) =>
    request<Artist>('/artists/preview', { method: 'POST', body: JSON.stringify({ musicbrainz_id }) }),

  updateArtist: (id: number, payload: Partial<Pick<Artist, 'is_followed' | 'notify_enabled' | 'auto_download' | 'followed_release_types'>>) =>
    request<Artist>(`/artists/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),

  scanArtist: (id: number) => request<TestConnectionResult>(`/artists/${id}/scan`, { method: 'POST' }),

  getArtistTopTracks: (id: number, limit = 5) => request<TopTrack[]>(`/artists/${id}/top-tracks?limit=${limit}`),

  getSimilarArtists: (id: number) => request<SimilarArtist[]>(`/artists/${id}/similar`),

  importFavorites: () => request<TestConnectionResult>('/artists/import-favorites', { method: 'POST' }),

  listReleases: (
    params: { from?: string; to?: string; offset?: number; limit?: number; q?: string; order?: 'asc' | 'desc' } = {}
  ) => {
    const qs = new URLSearchParams()
    if (params.from) qs.set('from', params.from)
    if (params.to) qs.set('to', params.to)
    qs.set('offset', String(params.offset ?? 0))
    qs.set('limit', String(params.limit ?? 40))
    if (params.q) qs.set('q', params.q)
    if (params.order) qs.set('order', params.order)
    return request<ReleasePage>(`/releases?${qs.toString()}`)
  },

  downloadRelease: (id: number) =>
    request<TestConnectionResult>(`/releases/${id}/download`, { method: 'POST' }),

  listTracks: (releaseId: number) => request<Track[]>(`/releases/${releaseId}/tracks`),

  downloadTrack: (releaseId: number, videoId: string) =>
    request<TestConnectionResult>(`/releases/${releaseId}/tracks/${videoId}/download`, {
      method: 'POST',
    }),

  getSettings: () => request<Settings>('/settings'),

  updateSettings: (payload: Partial<Settings>) =>
    request<Settings>('/settings', { method: 'PUT', body: JSON.stringify(payload) }),

  testMetube: () => request<TestConnectionResult>('/settings/test-metube', { method: 'POST' }),
  testNavidrome: () => request<TestConnectionResult>('/settings/test-navidrome', { method: 'POST' }),
  testEmail: () => request<TestConnectionResult>('/settings/test-email', { method: 'POST' }),
  testPushbullet: () => request<TestConnectionResult>('/settings/test-pushbullet', { method: 'POST' }),
  runScanNow: () => request<TestConnectionResult>('/settings/run-scan', { method: 'POST' }),

  lastfmAuthStart: () => request<{ token: string; auth_url: string }>('/settings/lastfm-auth-start', { method: 'POST' }),
  lastfmAuthFinish: (token: string) =>
    request<Settings>('/settings/lastfm-auth-finish', { method: 'POST', body: JSON.stringify({ token }) }),
  lastfmDisconnect: () => request<Settings>('/settings/lastfm-disconnect', { method: 'POST' }),

  metubeHistory: () => request<MetubeHistory>('/metube/history'),
  metubePresets: () => request<{ presets: string[] }>('/metube/presets'),
  metubeAdd: (payload: MetubeAddPayload) =>
    request<{ status: string; msg?: string }>('/metube/add', { method: 'POST', body: JSON.stringify(payload) }),
  metubeDelete: (ids: string[], where: 'queue' | 'done') =>
    request<{ status: string }>('/metube/delete', { method: 'POST', body: JSON.stringify({ ids, where }) }),
  metubeStart: (ids: string[]) =>
    request<{ status: string }>('/metube/start', { method: 'POST', body: JSON.stringify({ ids }) }),

  regenerateCalendarToken: () => request<Settings>('/settings/regenerate-calendar-token', { method: 'POST' }),

  navidromeStats: (genreLimit?: number) =>
    request<NavidromeStats>(`/navidrome/stats${genreLimit ? `?genre_limit=${genreLimit}` : ''}`),
  navidromeNowPlaying: () => request<NowPlayingEntry[]>('/navidrome/now-playing'),
  navidromeRecentlyPlayed: () => request<RecentlyPlayedAlbum[]>('/navidrome/recently-played'),
  navidromeRecentlyAdded: (limit?: number) =>
    request<RecentlyAddedAlbum[]>(`/navidrome/recently-added${limit ? `?limit=${limit}` : ''}`),
  navidromeStarred: () => request<NavidromeStarred>('/navidrome/starred'),
  navidromeAlbumDecades: () => request<AlbumDecade[]>('/navidrome/album-decades'),
  navidromeScan: (full: boolean) =>
    request<TestConnectionResult>('/navidrome/scan', { method: 'POST', body: JSON.stringify({ full }) }),

  scrobblingStats: () => request<ScrobblingStats>('/scrobbling/stats'),
  redditNavidromePosts: () => request<RedditPost[]>('/reddit/navidrome-posts'),
  githubReleases: (project: 'navidrome' | 'metube') => request<GithubRelease[]>(`/github-releases/${project}`),

  wrap: {
    list: () => request<Wrap[]>('/wrap'),
    create: (periodType: WrapPeriodType, navidromeUsername?: string | null) =>
      request<Wrap>('/wrap', {
        method: 'POST',
        body: JSON.stringify({ period_type: periodType, navidrome_username: navidromeUsername || null }),
      }),
    delete: (id: number) => request<{ ok: boolean }>(`/wrap/${id}`, { method: 'DELETE' }),
  },

  getNavidromeUsers: () => request<NavidromeUserMapping[]>('/settings/navidrome-users'),
  updateNavidromeUserMapping: (navidromeUsername: string, listenbrainzUsername: string | null) =>
    request<NavidromeUserMapping>(`/settings/navidrome-users/${encodeURIComponent(navidromeUsername)}`, {
      method: 'PUT',
      body: JSON.stringify({ listenbrainz_username: listenbrainzUsername || null }),
    }),

  lyrics: {
    stats: () => request<LyricsStats>('/lyrics/stats'),
    job: () => request<LyricsJob>('/lyrics/job'),
    errors: () => request<LyricsErrorGroup[]>('/lyrics/errors'),
    scan: (force = false) => request<LyricsJob>('/lyrics/scan', { method: 'POST', body: JSON.stringify({ force }) }),
    update: (force = false) => request<LyricsJob>('/lyrics/update', { method: 'POST', body: JSON.stringify({ force }) }),
    cancel: () => request<LyricsJob>('/lyrics/cancel', { method: 'POST' }),
    tracks: (params: { status?: LyricsStatus; errorsOnly?: boolean; q?: string; limit?: number; offset?: number }) => {
      const qs = new URLSearchParams()
      if (params.status) qs.set('status', params.status)
      if (params.errorsOnly) qs.set('errors_only', 'true')
      if (params.q) qs.set('q', params.q)
      if (params.limit != null) qs.set('limit', String(params.limit))
      if (params.offset != null) qs.set('offset', String(params.offset))
      return request<LyricsTrackPage>(`/lyrics/tracks?${qs.toString()}`)
    },
  },

  tagging: {
    backlog: () => request<TaggingItem[]>('/tagging/backlog'),
    scanNow: () => request<TestConnectionResult>('/tagging/scan', { method: 'POST' }),
    tracklist: (releaseId: number) => request<TrackChoice[]>(`/tagging/releases/${releaseId}/tracklist`),
    confirm: (itemId: number, payload: TaggingConfirmPayload) =>
      request<TaggingItem>(`/tagging/${itemId}/confirm`, { method: 'POST', body: JSON.stringify(payload) }),
    rescan: (itemId: number) => request<TaggingItem>(`/tagging/${itemId}/rescan`, { method: 'POST' }),
    discard: (itemId: number) => request<{ status: string }>(`/tagging/${itemId}`, { method: 'DELETE' }),
    releaseGroups: (artistMusicbrainzId: string) =>
      request<ReleaseGroupChoice[]>(`/tagging/identify/release-groups?artist_musicbrainz_id=${encodeURIComponent(artistMusicbrainzId)}`),
    search: (itemIds: number[], scope: TaggingSearchScope) =>
      request<TaggingItem[]>('/tagging/search', { method: 'POST', body: JSON.stringify({ item_ids: itemIds, scope }) }),
    createRelease: (payload: ReleaseCreatePayload) =>
      request<ReleaseCard>('/tagging/releases', { method: 'POST', body: JSON.stringify(payload) }),
    unlinkRelease: (releaseId: number) =>
      request<TaggingItem[]>(`/tagging/releases/${releaseId}/unlink`, { method: 'POST' }),
    assignItemsToRelease: (releaseId: number, itemIds: number[]) =>
      request<TaggingItem[]>(`/tagging/releases/${releaseId}/assign-items`, {
        method: 'POST',
        body: JSON.stringify({ item_ids: itemIds }),
      }),
  },

  authStatus: () => request<AuthStatus>('/auth/status'),
  authSetup: (username: string, password: string) =>
    request<AuthStatus>('/auth/setup', { method: 'POST', body: JSON.stringify({ username, password }) }),
  authLogin: (username: string, password: string) =>
    request<AuthStatus>('/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) }),
  authLogout: () => request<{ status: string }>('/auth/logout', { method: 'POST' }),
  changePassword: (current_password: string, new_password: string) =>
    request<{ status: string }>('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({ current_password, new_password }),
    }),
}

// URL directe (pas d'appel via request()) : consommee telle quelle en <img
// src>, le proxy backend gere l'authentification Subsonic signee.
export function navidromeCoverArtUrl(coverArtId: string): string {
  return `/api/navidrome/cover-art/${encodeURIComponent(coverArtId)}`
}

// Fonction plutot qu'un Record statique (comme avant l'i18n) : le libelle de
// "other" differe selon la langue (Autre/Other), les autres valeurs sont des
// mots identiques en anglais et en francais - voir useLanguage().
const RELEASE_TYPE_KEYS: Record<ReleaseType, TranslationKey> = {
  album: 'releaseType.album',
  ep: 'releaseType.ep',
  single: 'releaseType.single',
  compilation: 'releaseType.compilation',
  other: 'releaseType.other',
}

export function getReleaseTypeLabels(t: (key: TranslationKey) => string): Record<ReleaseType, string> {
  return {
    album: t(RELEASE_TYPE_KEYS.album),
    ep: t(RELEASE_TYPE_KEYS.ep),
    single: t(RELEASE_TYPE_KEYS.single),
    compilation: t(RELEASE_TYPE_KEYS.compilation),
    other: t(RELEASE_TYPE_KEYS.other),
  }
}

export const ALL_RELEASE_TYPES: ReleaseType[] = ['album', 'ep', 'single', 'compilation']
