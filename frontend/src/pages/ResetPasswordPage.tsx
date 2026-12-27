import { useMemo, useState, type FormEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { getUserErrorMessage } from '../utils/errors';

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = useMemo(() => params.get('token')?.trim() || '', [params]);
  const navigate = useNavigate();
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
      await api.resetPassword(token, password);
      navigate('/login', { replace: true });
    } catch (err) {
      setError(getUserErrorMessage(err, 'Could not reset the password.'));
    } finally {
      setPending(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <div className="panel-padded w-full max-w-md space-y-4">
        <div>
          <h1 className="page-heading">Reset password</h1>
          <p className="page-desc">Choose a new password with at least 10 characters, including a letter and a number.</p>
        </div>
        {!token ? (
          <p className="text-sm text-negative">This reset link is missing a token.</p>
        ) : (
          <form className="space-y-3" onSubmit={handleSubmit}>
            <label className="block text-sm">
              <span className="label-text">New password</span>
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
            <button type="submit" className="btn-primary w-full" disabled={pending || !password || !confirm}>
              {pending ? 'Saving…' : 'Update password'}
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
