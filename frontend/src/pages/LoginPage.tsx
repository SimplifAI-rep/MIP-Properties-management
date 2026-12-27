import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { AdminLoginModal } from '../components/AdminLoginModal';
import { useAuth } from '../context/AuthContext';
import { getUserErrorMessage } from '../utils/errors';

export function LoginPage() {
  const { isSignedIn, ready, signIn, isAdmin } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [adminOpen, setAdminOpen] = useState(false);

  if (ready && isSignedIn) {
    const from = (location.state as { from?: string } | null)?.from || '/';
    return <Navigate to={from} replace />;
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      await signIn(username.trim(), password);
      navigate('/', { replace: true });
    } catch (err) {
      setError(getUserErrorMessage(err, 'Could not sign in. Please try again.'));
    } finally {
      setPending(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <div className="panel-padded w-full max-w-md space-y-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">SimplifAI</p>
          <h1 className="page-heading mt-1">Sign in</h1>
          <p className="page-desc">Use the username and password from your invite.</p>
        </div>
        <form className="space-y-3" onSubmit={handleSubmit}>
          <label className="block text-sm">
            <span className="label-text">Username</span>
            <input
              className="field"
              value={username}
              autoComplete="username"
              onChange={(event) => setUsername(event.target.value)}
            />
          </label>
          <label className="block text-sm">
            <span className="label-text">Password</span>
            <input
              type="password"
              className="field"
              value={password}
              autoComplete="current-password"
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          {error ? <p className="text-sm text-negative">{error}</p> : null}
          <button type="submit" className="btn-primary w-full" disabled={pending || !username || !password}>
            {pending ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
          <Link to="/forgot-password" className="underline-offset-2 hover:underline">
            Forgot password
          </Link>
          <button type="button" className="text-sm underline-offset-2 hover:underline" onClick={() => setAdminOpen(true)}>
            {isAdmin ? 'Admin signed in' : 'Admin invite'}
          </button>
        </div>
        {isAdmin ? (
          <p className="text-sm">
            <Link to="/admin/users" className="underline-offset-2 hover:underline">
              Open Users to send an invite
            </Link>
          </p>
        ) : null}
      </div>
      <AdminLoginModal open={adminOpen} onClose={() => setAdminOpen(false)} />
    </div>
  );
}
