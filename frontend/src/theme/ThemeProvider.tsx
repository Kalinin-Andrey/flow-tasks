import { useEffect, useState, type ReactNode } from 'react'
import { ThemeContext } from './context.ts'
import { applyTheme, readTheme, themeStorageKey, type ThemeName } from './theme.ts'

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<ThemeName>(readTheme)

  useEffect(() => {
    applyTheme(theme)
    localStorage.setItem(themeStorageKey, theme)
  }, [theme])

  return <ThemeContext.Provider value={{ theme, setTheme }}>{children}</ThemeContext.Provider>
}
