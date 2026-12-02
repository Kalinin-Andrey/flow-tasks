const tokenKey = 'flowtasks-token'

export function readToken(): string | null {
  return localStorage.getItem(tokenKey)
}

export function writeToken(token: string): void {
  localStorage.setItem(tokenKey, token)
}

export function clearToken(): void {
  localStorage.removeItem(tokenKey)
}
