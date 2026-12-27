import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { LoadingState } from './ui/States';

export function RequireUser({ children }: { children: ReactNode }) {
  const { isSignedIn, ready } = useAuth();
  const location = useLocation();

  if (!ready) {
    return <LoadingState label="Checking sign-in…" />;
  }
  if (!isSignedIn) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return children;
}
