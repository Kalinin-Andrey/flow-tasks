import { useState } from 'react'
import { Navigate } from 'react-router'
import { authConfigured } from '../auth/credentials.ts'
import { useAuth } from '../auth/useAuth.ts'
import { Button } from '../components/ui/Button.tsx'
import { Card } from '../components/ui/Card.tsx'
import { Stack } from '../components/ui/Stack.tsx'
import { TextField } from '../components/ui/TextField.tsx'
import { ThemeToggle } from '../components/ui/ThemeToggle.tsx'

export function LoginPage() {
  const { token, login } = useAuth()
  const [loginName, setLoginName] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')

  if (token) return <Navigate to="/" replace />

  return (
    <div className="shell">
      <header className="topbar">
        <span className="brand">FlowTasks</span>
        <ThemeToggle />
      </header>
      <main>
        <Card title="Вход">
          <form
            onSubmit={(event) => {
              event.preventDefault()
              if (!authConfigured()) {
                setError('Логин и пароль не заданы в окружении')
                return
              }
              if (!loginName.trim() || !password) {
                setError('Введите логин и пароль')
                return
              }
              const ok = login(loginName.trim(), password)
              if (!ok) setError('Неверный логин или пароль')
            }}
          >
            <Stack>
              <TextField
                label="Логин"
                name="login"
                autoComplete="username"
                value={loginName}
                onChange={(event) => setLoginName(event.target.value)}
              />
              <TextField
                label="Пароль"
                name="password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
              {error ? <p className="error">{error}</p> : null}
              <Button type="submit">Войти</Button>
            </Stack>
          </form>
        </Card>
      </main>
    </div>
  )
}
