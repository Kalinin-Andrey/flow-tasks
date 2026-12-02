import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { apiUrl } from '../../api/http.ts'
import { useAuth } from '../../auth/useAuth.ts'
import { cx } from '../ui/cx.ts'
import { Button } from '../ui/Button.tsx'
import { ThemeToggle } from '../ui/ThemeToggle.tsx'

type AppShellProps = {
  children: ReactNode
  wide?: boolean
}

export function AppShell({ children, wide = false }: AppShellProps) {
  const { logout } = useAuth()
  return (
    <div className={cx('shell', wide && 'shell--wide')}>
      <header className="topbar">
        <Link className="brand" to="/">
          FlowTasks
        </Link>
        <nav className="nav">
          <Link className="nav__link" to="/">
            Доска
          </Link>
          <Link className="nav__link" to="/list">
            Список
          </Link>
          <Link className="nav__link" to="/status">
            Статус
          </Link>
          <a className="nav__link" href={apiUrl('/tasks.csv')}>
            CSV
          </a>
          <ThemeToggle />
          <Button variant="ghost" onClick={logout}>
            Выйти
          </Button>
        </nav>
      </header>
      {children}
    </div>
  )
}
