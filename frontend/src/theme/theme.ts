export type ThemeName = 'light' | 'dark'

export const themeStorageKey = 'flowtasks-theme'

export function readTheme(): ThemeName {
  const stored = localStorage.getItem(themeStorageKey)
  if (stored === 'light' || stored === 'dark') return stored
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function applyTheme(theme: ThemeName): void {
  document.documentElement.dataset.theme = theme
  document.documentElement.style.colorScheme = theme
}
