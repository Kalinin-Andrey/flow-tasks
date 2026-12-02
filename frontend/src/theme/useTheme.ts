import { useContext } from 'react'
import { ThemeContext, type ThemeContextValue } from './context.ts'

export function useTheme(): ThemeContextValue {
  const value = useContext(ThemeContext)
  if (!value) throw new Error('useTheme используется внутри ThemeProvider')
  return value
}
