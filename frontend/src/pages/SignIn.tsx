import { useState, type FormEvent } from 'react'
import { Check, Eye, EyeOff, X } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, type User } from '../api'
import { useSession } from '../session'

/** A field of answers with one bad corner. It is a drawing of the idea, not a result. */
const GRID = Array.from({ length: 96 }, (_, i) => { const x = i % 12, y = Math.floor(i / 12), near = x > 6 && x < 11 && y > 1 && y < 6, n = (i * 7919) % 100; return near ? n < 64 : n < 7 })
export default function SignIn({ mode }: { mode: 'login' | 'register' }) {
  const { user, setUser } = useSession(), go = useNavigate(), state = useLocation().state as { from?: string } | null
  const [f, setF] = useState({ name: '', email: '', password: '' }), [error, setError] = useState(''), [busy, setBusy] = useState(false), [see, setSee] = useState(false), up = mode === 'register', keep = up && user?.guest
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value })
  const run = async (work: () => Promise<{ user: User }>) => { setBusy(true); setError(''); try { const r = await work(); setUser(r.user); go(state?.from ?? '/', { replace: true }) } catch (e) { setError((e as Error).message); setBusy(false) } }
  const send = (e: FormEvent) => { e.preventDefault(); run(() => (up ? api.register(f) : api.login(f))) }
  return (
    <main className="signin"><div className="signin-form"><form onSubmit={send}><span className="brand"><img src="/logo.svg" width={46} height={46} alt="" /><span>BugHunter</span></span><h1>{keep ? 'Keep your work' : up ? 'Create your account' : 'Sign in'}</h1><p className="muted">{keep ? 'Your projects move into the new account.' : up ? 'It stays on this computer. No email is sent.' : 'Find out where your model is wrong, and why.'}</p>
      {up && <label className="field"><span>Name</span><input value={f.name} onChange={set('name')} autoComplete="name" required maxLength={80} /></label>}
      <label className="field"><span>Email</span><input type="email" value={f.email} onChange={set('email')} autoComplete="email" required /></label>
      <div className="field"><label htmlFor="pw">Password</label><span className="with-icon"><input id="pw" type={see ? 'text' : 'password'} value={f.password} onChange={set('password')} autoComplete={up ? 'new-password' : 'current-password'} required minLength={up ? 8 : 1} /><button type="button" className="icon" aria-label={see ? 'Hide password' : 'Show password'} onClick={() => setSee(!see)}>{see ? <EyeOff size={18} /> : <Eye size={18} />}</button></span>{up && <small>At least 8 characters</small>}</div>
      {error && <p className="alert" role="alert">{error}</p>}
      <div className="row"><button className="btn main big" disabled={busy}>{up ? 'Create account' : 'Sign in'}</button>{!user && <button type="button" className="btn big" disabled={busy} onClick={() => run(api.guest)}>Continue as a guest</button>}</div>
      <p className="muted">{up ? <>You have an account? <Link to="/login" state={state}>Sign in</Link></> : <>New here? <Link to="/register" state={state}>Create an account</Link></>}</p><small className="muted">© 2027 Muhammad Saad Jadoon. All rights reserved.</small></form></div>
      <section className="signin-art" aria-hidden="true"><div className="field-of">{GRID.map((bad, i) => <i key={i} className={bad ? 'bad' : ''}>{bad ? <X size={16} strokeWidth={3} /> : <Check size={16} strokeWidth={3} />}</i>)}<b /></div><h2>Mistakes are not spread evenly. They live somewhere.</h2></section></main>
  )
}
