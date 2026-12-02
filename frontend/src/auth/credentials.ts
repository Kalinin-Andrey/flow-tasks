import { writeToken } from './token.ts'

export function authConfigured(): boolean {
  return Boolean(import.meta.env.VITE_AUTH_LOGIN && import.meta.env.VITE_AUTH_PASSWORD)
}

export function authenticate(login: string, password: string): boolean {
  const expectedLogin = import.meta.env.VITE_AUTH_LOGIN ?? ''
  const expectedPassword = import.meta.env.VITE_AUTH_PASSWORD ?? ''
  if (!expectedLogin || !expectedPassword) return false
  if (login !== expectedLogin || password !== expectedPassword) return false
  writeToken(crypto.randomUUID())
  return true
}
