import { createContext, useContext } from 'react'
import type { FullProject, Project, Result, User } from './api'

export interface Session { user: User | null; setUser: (u: User | null) => void; toast: (text: string, bad?: boolean) => void; dark: boolean; setDark: (on: boolean) => void; projects: Project[]; refresh: () => void }
export const SessionContext = createContext<Session | null>(null)
export function useSession(): Session {
  const s = useContext(SessionContext)
  if (!s) throw new Error('useSession must be used inside the app')
  return s
}

/** The open project, for all its pages. */
export interface Desk { p: FullProject; r: Result; act: (work: () => Promise<unknown>, ok?: string) => Promise<boolean>; reload: () => Promise<void> }
export const DeskContext = createContext<Desk | null>(null)
export function useDesk(): Desk {
  const d = useContext(DeskContext)
  if (!d) throw new Error('useDesk must be used inside a project')
  return d
}
