import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import { RequireAdmin } from './components/RequireAdmin';
import { RequireUser } from './components/RequireUser';
import { ThemeProvider } from './context/ThemeContext';
import { AuthProvider } from './context/AuthContext';
import { FeedbackProvider } from './context/FeedbackContext';
import { AIQueryPage } from './pages/AIQueryPage';
import { AdminBankSettingsPage } from './pages/AdminBankSettingsPage';
import { AdminUsersPage } from './pages/AdminUsersPage';
import { AlertRulesPage } from './pages/AlertRulesPage';
import { AlertsPage } from './pages/AlertsPage';
import { ConfirmEmailPage } from './pages/ConfirmEmailPage';
import { DashboardPage } from './pages/DashboardPage';
import { DataImportPage } from './pages/DataImportPage';
import { ForgotPasswordPage } from './pages/ForgotPasswordPage';
import { InvitePage } from './pages/InvitePage';
import { LoginPage } from './pages/LoginPage';
import { ResetPasswordPage } from './pages/ResetPasswordPage';
import { TransactionsPage } from './pages/TransactionsPage';
import { CreditCardsPage } from './pages/CreditCardsPage';
import { NextCyclePage } from './pages/NextCyclePage';
import { VerificationPage } from './pages/VerificationPage';
import { OwnersPage } from './pages/OwnersPage';
import { PropertiesPage } from './pages/PropertiesPage';
import { ReportsPage } from './pages/ReportsPage';
import { ErrorBoundary } from './components/ErrorBoundary';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export default function App() {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <FeedbackProvider>
            <ErrorBoundary>
              <BrowserRouter>
                <Routes>
                <Route path="login" element={<LoginPage />} />
                <Route path="invite" element={<InvitePage />} />
                <Route path="confirm-email" element={<ConfirmEmailPage />} />
                <Route path="forgot-password" element={<ForgotPasswordPage />} />
                <Route path="reset-password" element={<ResetPasswordPage />} />
                <Route
                  path="admin/users"
                  element={
                    <RequireAdmin>
                      <div className="mx-auto max-w-3xl px-4 py-8">
                        <AdminUsersPage />
                      </div>
                    </RequireAdmin>
                  }
                />
                <Route
                  element={
                    <RequireUser>
                      <AppShell />
                    </RequireUser>
                  }
                >
                  <Route index element={<DashboardPage />} />
                  <Route path="properties" element={<PropertiesPage />} />
                  <Route path="owners" element={<OwnersPage />} />
                  <Route path="transactions" element={<TransactionsPage />} />
                  <Route path="verification" element={<VerificationPage />} />
                  <Route path="next-cycle" element={<NextCyclePage />} />
                  <Route path="unassigned" element={<Navigate to="/transactions" replace />} />
                  <Route path="credit-cards" element={<CreditCardsPage />} />
                  <Route path="alerts" element={<AlertsPage />} />
                  <Route path="reports" element={<ReportsPage />} />
                  <Route
                    path="data-import"
                    element={
                      <RequireAdmin>
                        <DataImportPage />
                      </RequireAdmin>
                    }
                  />
                  <Route
                    path="admin/alert-rules"
                    element={
                      <RequireAdmin>
                        <AlertRulesPage />
                      </RequireAdmin>
                    }
                  />
                  <Route
                    path="admin/bank-settings"
                    element={
                      <RequireAdmin>
                        <AdminBankSettingsPage />
                      </RequireAdmin>
                    }
                  />
                  <Route path="ai" element={<AIQueryPage />} />
                  <Route path="*" element={<Navigate to="/" replace />} />
                </Route>
              </Routes>
            </BrowserRouter>
          </ErrorBoundary>
          </FeedbackProvider>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
