import { useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router'
import { authenticate } from './credentials.ts'
import { AuthContext } from './context.ts'
import { clearToken, readToken } from './token.ts'

export function AuthProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate()
  const [token, setToken] = useState<string | null>(readToken)

  const login = (loginName: string, password: string) => {
    const ok = authenticate(loginName, password)
    if (!ok) return false
    setToken(readToken())
    navigate('/', { replace: true })
    return true
  }

  const logout = () => {
    clearToken()
    setToken(null)
    navigate('/login', { replace: true })
  }

  return <AuthContext.Provider value={{ token, login, logout }}>{children}</AuthContext.Provider>
}
