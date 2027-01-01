import { useCallback, useEffect, useMemo, useState } from 'react'
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { api, type Project, type User } from './api'
import { SessionContext } from './session'
import Shell from './parts/Shell'
import SignIn from './pages/SignIn'
import Home from './pages/Home'
import Projects from './pages/Projects'
import NewProject from './pages/NewProject'
import ProjectPage from './pages/Project'
import Report from './pages/Report'
import Guide from './pages/Guide'
import Account from './pages/Account'

const TITLES: Record<string, string> = { '/login': 'Sign in', '/register': 'Create account', '/': 'Home', '/projects': 'Projects', '/new': 'New project', '/guide': 'Guide', '/account': 'Account' }

/** After signing in, go back to the page the person wanted. */
function GoBack() {
  const from = (useLocation().state as { from?: string } | null)?.from
  return <Navigate to={from ?? '/'} replace />
}

export default function App() {
  const [user, setUser] = useState<User | null>(null), [ready, setReady] = useState(false), [offline, setOffline] = useState(''), [projects, setProjects] = useState<Project[]>([])
  const [notes, setNotes] = useState<{ id: number; text: string; bad: boolean }[]>([]), [dark, setDarkState] = useState(() => document.documentElement.dataset.theme === 'dark')
  const { pathname, search } = useLocation()
  const toast = useCallback((text: string, bad = false) => {
    const id = Date.now() + Math.random()
    setNotes((n) => [...n.slice(-2), { id, text, bad }])
    setTimeout(() => setNotes((n) => n.filter((x) => x.id !== id)), bad ? 7000 : 3200)
  }, [])
  const setDark = useCallback((on: boolean) => {
    document.documentElement.dataset.theme = on ? 'dark' : 'light'
    try { localStorage.setItem('bughunter-theme', on ? 'dark' : 'light') } catch { /* storage can be blocked */ }
    setDarkState(on)
  }, [])
  const refresh = useCallback(() => { api.projects().then(setProjects, () => undefined) }, [])
  useEffect(() => {
    api.me().then((r) => { setUser(r.user); setReady(true) }, (e: Error) => { setOffline(e.message); setReady(true) })
    const out = () => setUser(null)
    window.addEventListener('bughunter-signed-out', out)
    return () => window.removeEventListener('bughunter-signed-out', out)
  }, [])
  const id = user?.id
  useEffect(() => { if (id) refresh(); else setProjects([]) }, [id, refresh])
  const playing = projects.some((s) => s.status === 'running')
  useEffect(() => { if (!playing) return; const t = setInterval(refresh, 1200); return () => clearInterval(t) }, [playing, refresh])
  useEffect(() => { window.scrollTo(0, 0); if (TITLES[pathname]) document.title = `${TITLES[pathname]} | BugHunter` }, [pathname])
  const session = useMemo(() => ({ user, setUser, toast, dark, setDark, projects, refresh }), [user, toast, dark, setDark, projects, refresh])
  const gate = !ready ? <p className="opening" role="status"><img src="/logo.svg" width={54} height={54} alt="" />Opening BugHunter</p> : user ? <Outlet /> : <Navigate to="/login" replace state={{ from: pathname + search }} />
  const signed = ready && user && !user.guest
  return (
    <SessionContext.Provider value={session}>
      {offline && <p className="alert" role="alert">{offline}</p>}
      <Routes>
        <Route path="/login" element={signed ? <GoBack /> : <SignIn key="in" mode="login" />} />
        <Route path="/register" element={signed ? <GoBack /> : <SignIn key="up" mode="register" />} />
        <Route element={gate}>
          <Route path="/projects/:id/report" element={<Report />} />
          <Route element={<Shell />}>
            <Route path="/" element={<Home />} /><Route path="/projects" element={<Projects />} /><Route path="/new" element={<NewProject />} /><Route path="/projects/:id/:tab?" element={<ProjectPage />} />
            <Route path="/guide" element={<Guide />} /><Route path="/account" element={<Account />} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <div className="toasts" aria-live="polite">{notes.map((n) => <p key={n.id} className={n.bad ? 'bad' : ''}>{n.text}</p>)}</div>
    </SessionContext.Provider>
  )
}
