import { BrowserRouter, Route, Routes } from 'react-router-dom'
import AuthGate from './components/AuthGate'
import Layout from './components/Layout'
import DashboardPage from './pages/DashboardPage'
import ArtistsPage from './pages/ArtistsPage'
import SearchPage from './pages/SearchPage'
import CalendarPage from './pages/CalendarPage'
import ArtistPage from './pages/ArtistPage'
import SettingsPage from './pages/SettingsPage'
import MetubePage from './pages/MetubePage'
import BacklogPage from './pages/BacklogPage'
import NavidromePage from './pages/NavidromePage'
import LyricsPage from './pages/LyricsPage'
import WrapPage from './pages/WrapPage'
import { PlayerProvider } from './context/PlayerContext'
import { ThemeProvider } from './context/ThemeContext'
import { LanguageProvider } from './context/LanguageContext'
import { ToastProvider } from './context/ToastContext'

export default function App() {
  return (
    <ThemeProvider>
      <LanguageProvider>
        <AuthGate>
          <PlayerProvider>
            <ToastProvider>
              <BrowserRouter>
                <Routes>
                  <Route element={<Layout />}>
                    <Route index element={<DashboardPage />} />
                    <Route path="artists" element={<ArtistsPage />} />
                    <Route path="search" element={<SearchPage />} />
                    <Route path="calendar" element={<CalendarPage />} />
                    <Route path="artists/:id" element={<ArtistPage />} />
                    <Route path="metube" element={<MetubePage />} />
                    <Route path="backlog" element={<BacklogPage />} />
                    <Route path="navidrome" element={<NavidromePage />} />
                    <Route path="lyrics" element={<LyricsPage />} />
                    <Route path="wrap" element={<WrapPage />} />
                    <Route path="settings" element={<SettingsPage />} />
                  </Route>
                </Routes>
              </BrowserRouter>
            </ToastProvider>
          </PlayerProvider>
        </AuthGate>
      </LanguageProvider>
    </ThemeProvider>
  )
}
