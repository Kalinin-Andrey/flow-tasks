import { useTheme } from '../../theme/useTheme.ts'
import { Button } from './Button.tsx'

export function ThemeToggle() {
  const { theme, setTheme } = useTheme()
  const next = theme === 'dark' ? 'light' : 'dark'
  const label = theme === 'dark' ? 'Светлая тема' : 'Тёмная тема'
  return (
    <Button variant="ghost" aria-pressed={theme === 'dark'} onClick={() => setTheme(next)}>
      {label}
    </Button>
  )
}
