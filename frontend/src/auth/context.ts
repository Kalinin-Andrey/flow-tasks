import { createContext } from 'react'

export type AuthContextValue = {
  token: string | null
  login: (login: string, password: string) => boolean
  logout: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)
