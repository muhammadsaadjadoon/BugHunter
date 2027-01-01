import { useCallback, useEffect, useState } from 'react'
import { Bell, BookOpen, Bug, ChevronsUpDown, CircleAlert, CircleCheck, ClipboardCheck, FlaskConical, FolderKanban, Gauge, House, Inbox, ListX, LogOut, Menu, Moon, PanelLeft, Plus, Search, Sun, TrendingUpDown, UserRound, Wrench, type LucideIcon } from 'lucide-react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { ago, api, type Notice } from '../api'
import { useSession } from '../session'
import Find from './Find'
import { Avatar, useOutside } from './ui'

const PAGES: [string, string, LucideIcon][] = [['/', 'Home', House], ['/projects', 'Projects', FolderKanban], ['/guide', 'Guide', BookOpen], ['/account', 'Account', UserRound]]
export const SECTIONS: [string, string, LucideIcon][] = [['', 'Summary', Gauge], ['stuck', 'Why is it stuck?', TrendingUpDown], ['bugs', 'Bugs', Bug], ['mistakes', 'Mistakes', ListX], ['answers', 'Check answers', ClipboardCheck], ['fixes', 'Fixes', Wrench], ['lab', 'Your own fix', FlaskConical], ['use', 'New rows', Inbox]]

export default function Shell() {
  const { user, setUser, toast, dark, setDark, projects } = useSession(), go = useNavigate(), { pathname } = useLocation()
  const [small, setSmall] = useState(() => { try { return localStorage.getItem('bughunter-side') === 'small' } catch { return false } }), [drawer, setDrawer] = useState(false), [find, setFind] = useState(false), [seenPath, setSeenPath] = useState(pathname)
  const [me, setMe] = useState(false), [bell, setBell] = useState(false), [pick, setPick] = useState(false), [notes, setNotes] = useState<Notice[]>([])
  if (seenPath !== pathname) { setSeenPath(pathname); setDrawer(false); setMe(false); setBell(false); setPick(false) }
  const meRef = useOutside(me, useCallback(() => setMe(false), [])), bellRef = useOutside(bell, useCallback(() => setBell(false), [])), pickRef = useOutside(pick, useCallback(() => setPick(false), []))
  const load = useCallback(() => { api.notices().then(setNotes, () => undefined) }, []), running = projects.filter((p) => p.status === 'running').length
  useEffect(() => { load(); const t = setInterval(load, 15000); return () => clearInterval(t) }, [load, pathname, running])
  useEffect(() => { const f = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setFind(true) } }; window.addEventListener('keydown', f); return () => window.removeEventListener('keydown', f) }, [])
  const fold = () => { setSmall(!small); try { localStorage.setItem('bughunter-side', small ? 'wide' : 'small') } catch { /* storage can be blocked */ } }
  const leave = async () => { try { await api.logout() } catch { /* the cookie is gone either way */ } setUser(null); go('/login') }
  const [, part = '', id = '', sub = ''] = pathname.split('/'), here = part === 'projects' && id ? projects.find((s) => s.id === id) : undefined, open = here ?? projects.find((s) => s.status === 'done') ?? projects[0], fresh = notes.filter((n) => !n.seen).length
  const showBell = () => { setBell(!bell); if (!bell && fresh) { api.seen().then(() => setTimeout(load, 1500), () => toast('Could not update the notifications.', true)) } }
  const title = here ? (here.status === 'done' ? SECTIONS.find(([k]) => k === sub)?.[1] : here.status === 'running' ? 'Hunting' : 'Not finished') : part === 'new' ? 'New project' : PAGES.find(([p]) => p === `/${part}`)?.[1] ?? 'Page', left = open?.summary ? Math.max(0, open.summary.bugs - open.closed) : 0
  return (
    <div className={`app ${small ? 'small' : ''} ${drawer ? 'drawer' : ''}`}>
      <a href="#main" className="skip">Skip to content</a>
      <aside className="side" aria-label="Sidebar">
        <div className="side-head"><Link to="/" className="brand"><img src="/logo.svg" width={38} height={38} alt="" /><span>BugHunter</span></Link></div>
        <div className="scroll"><nav aria-label="Main">{PAGES.map(([p, t, I]) => <NavLink key={p} to={p} end title={t}><i><I size={18} /></i><span>{t}</span></NavLink>)}</nav>
          {open && <section className="group"><div ref={pickRef} className="switch"><button type="button" aria-expanded={pick} aria-label={`Open project: ${open.name}`} title={open.name} onClick={() => setPick(!pick)}><span><small>Project</small><strong>{open.name}</strong></span><ChevronsUpDown size={16} /></button>{pick && <div className="menu wide">{projects.slice(0, 12).map((s) => <Link key={s.id} to={`/projects/${s.id}${here && s.status === 'done' && sub ? `/${sub}` : ''}`} aria-current={s.id === open.id ? 'true' : undefined} onClick={() => setPick(false)}><span>{s.name}</span>{s.status === 'running' && <small>{s.progress}%</small>}</Link>)}</div>}</div>
            <nav aria-label="Project pages">{(open.status === 'done' ? SECTIONS : SECTIONS.slice(0, 1)).map(([k, t, I]) => <NavLink key={k} to={`/projects/${open.id}${k ? `/${k}` : ''}`} end title={t}><i><I size={18} /></i><span>{open.status === 'running' ? `Hunting, ${open.progress}%` : open.status === 'failed' ? 'Not finished' : t}</span>{k === 'bugs' && left > 0 && <b>{left}</b>}</NavLink>)}</nav></section>}</div>
        <div ref={meRef} className="me"><button type="button" aria-expanded={me} aria-label="Account menu" onClick={() => setMe(!me)}><Avatar user={user!} size={38} /><span><strong>{user!.name}</strong><small>{user!.guest ? 'Guest, kept for 7 days' : user!.role || user!.email}</small></span></button>
          {me && <div className="menu up">{user!.guest && <Link to="/register" className="btn main">Keep my work</Link>}<Link to="/account"><UserRound size={17} />Account</Link><button type="button" onClick={leave}><LogOut size={17} />Sign out</button></div>}</div>
      </aside>
      <button type="button" className="shade" aria-label="Close the menu" tabIndex={-1} onClick={() => setDrawer(false)} />
      <div className="page">
        <header className="top"><button type="button" className="icon fold" aria-label={small ? 'Open the sidebar' : 'Fold the sidebar'} onClick={fold}><PanelLeft size={20} /></button><button type="button" className="icon burger" aria-label="Open the menu" onClick={() => setDrawer(true)}><Menu size={22} /></button><h1>{here && <small>{here.name}</small>}{title}</h1>
          <button type="button" className="search" aria-label="Search" onClick={() => setFind(true)}><Search size={17} /><span>Search</span><kbd>Ctrl K</kbd></button><button type="button" className="icon" aria-label={dark ? 'Use light colours' : 'Use dark colours'} onClick={() => setDark(!dark)}>{dark ? <Sun size={20} /> : <Moon size={20} />}</button>
          <div ref={bellRef} className="bell"><button type="button" className="icon" aria-label={fresh ? `Notifications, ${fresh} new` : 'Notifications'} aria-expanded={bell} onClick={showBell}><Bell size={20} />{fresh > 0 && <b>{fresh > 9 ? '9+' : fresh}</b>}</button>
            {bell && <div className="menu notices"><h2>Notifications</h2>{notes.length ? notes.slice(0, 8).map((n) => <Link key={n.id} to={`/projects/${n.project_id}`} className={`${n.kind} ${n.seen ? '' : 'new'}`}>{n.kind === 'done' ? <CircleCheck size={19} /> : <CircleAlert size={19} />}<span><strong>{n.project}</strong>{n.text}<small>{ago(n.created)}</small></span></Link>) : <p>Finished hunts appear here.</p>}</div>}</div><Link to="/new" className="btn main"><Plus size={18} /><span>New project</span></Link></header>
        <main id="main" key={part + id}><Outlet /></main>
      </div>
      {find && <Find onClose={() => setFind(false)} />}
    </div>
  )
}
