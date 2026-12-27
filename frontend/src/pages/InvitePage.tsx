import { useMemo, useState, type FormEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { getUserErrorMessage } from '../utils/errors';

export function InvitePage() {
  const [params] = useSearchParams();
  const token = useMemo(() => params.get('token')?.trim() || '', [params]);
  const { refreshUser } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (password !== confirm) {
      setError('Passwords do not match.');
      return;
    }
    setPending(true);
    setError(null);
    try {
      await api.acceptInvite(token, username.trim(), password);
      await refreshUser();
      navigate('/', { replace: true });
    } catch (err) {
      setError(getUserErrorMessage(err, 'Could not accept this invite.'));
    } finally {
      setPending(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <div className="panel-padded w-full max-w-md space-y-4">
        <div>
          <h1 className="page-heading">Accept invite</h1>
          <p className="page-desc">
            Choose a username and a password with at least 10 characters, including a letter and a number.
          </p>
        </div>
        {!token ? (
          <p className="text-sm text-negative">This invite link is missing a token.</p>
        ) : (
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
                autoComplete="new-password"
                onChange={(event) => setPassword(event.target.value)}
              />
            </label>
            <label className="block text-sm">
              <span className="label-text">Confirm password</span>
              <input
                type="password"
                className="field"
                value={confirm}
                autoComplete="new-password"
                onChange={(event) => setConfirm(event.target.value)}
              />
            </label>
            {error ? <p className="text-sm text-negative">{error}</p> : null}
            <button
              type="submit"
              className="btn-primary w-full"
              disabled={pending || !username || !password || !confirm}
            >
              {pending ? 'Saving…' : 'Create account'}
            </button>
          </form>
        )}
        <Link to="/login" className="text-sm underline-offset-2 hover:underline">
          Back to sign in
        </Link>
      </div>
    </div>
  );
}
