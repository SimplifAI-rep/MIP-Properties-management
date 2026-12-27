import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { getUserErrorMessage } from '../utils/errors';

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setPending(true);
    setError(null);
    setMessage(null);
    try {
      const result = await api.forgotPassword(email.trim());
      setMessage(result.message);
    } catch (err) {
      setError(getUserErrorMessage(err, 'Could not send a reset link.'));
    } finally {
      setPending(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <div className="panel-padded w-full max-w-md space-y-4">
        <div>
          <h1 className="page-heading">Forgot password</h1>
          <p className="page-desc">Enter the email on your account. If it exists, we will send a reset link.</p>
        </div>
        <form className="space-y-3" onSubmit={handleSubmit}>
          <label className="block text-sm">
            <span className="label-text">Email</span>
            <input
              type="email"
              className="field"
              value={email}
              autoComplete="email"
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          {error ? <p className="text-sm text-negative">{error}</p> : null}
          {message ? <p className="text-sm">{message}</p> : null}
          <button type="submit" className="btn-primary w-full" disabled={pending || !email}>
            {pending ? 'Sending…' : 'Send reset link'}
          </button>
        </form>
        <Link to="/login" className="text-sm underline-offset-2 hover:underline">
          Back to sign in
        </Link>
      </div>
    </div>
  );
}
