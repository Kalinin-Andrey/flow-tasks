import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { ApiError } from '../api/http.ts'
import { AuthProvider } from '../auth/AuthProvider.tsx'
import { RequireAuth } from '../auth/RequireAuth.tsx'
import { DashboardPage } from '../pages/DashboardPage.tsx'
import { HealthPage } from '../pages/HealthPage.tsx'
import { LoginPage } from '../pages/LoginPage.tsx'
import { TasksPage } from '../pages/TasksPage.tsx'
import { ThemeProvider } from '../theme/ThemeProvider.tsx'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: (failureCount, error) => {
        if (error instanceof ApiError && (error.status === 401 || error.status === 404)) return false
        return failureCount < 1
      },
    },
  },
})

export function App() {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <AuthProvider>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route
                path="/"
                element={
                  <RequireAuth>
                    <DashboardPage />
                  </RequireAuth>
                }
              />
              <Route
                path="/list"
                element={
                  <RequireAuth>
                    <TasksPage />
                  </RequireAuth>
                }
              />
              <Route
                path="/status"
                element={
                  <RequireAuth>
                    <HealthPage />
                  </RequireAuth>
                }
              />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </AuthProvider>
        </BrowserRouter>
      </QueryClientProvider>
    </ThemeProvider>
  )
}
