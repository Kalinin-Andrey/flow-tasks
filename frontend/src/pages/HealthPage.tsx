import { useQuery } from '@tanstack/react-query'
import { errorText } from '../api/error-text.ts'
import { request } from '../api/http.ts'
import { AppShell } from '../components/layout/AppShell.tsx'
import { Spinner } from '../components/ui/Spinner.tsx'
import type { HealthStatus } from '../types/health.ts'

export function HealthPage() {
  const health = useQuery({
    queryKey: ['health'],
    queryFn: () => request<HealthStatus>('/health'),
  })

  return (
    <AppShell>
      <main>
        <h1>Состояние сервиса</h1>
        <p className="lede">Ответ backend GET /health.</p>
        {health.isPending ? <Spinner /> : null}
        {health.error ? <p className="error">{errorText(health.error)}</p> : null}
        {health.isSuccess ? (
          <article className="stat">
            <span className="field__label">status</span>
            <strong>{health.data.status}</strong>
          </article>
        ) : null}
      </main>
    </AppShell>
  )
}
