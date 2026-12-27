import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { getUserErrorMessage } from '../utils/errors';

export function ConfirmEmailPage() {
  const [params] = useSearchParams();
  const token = useMemo(() => params.get('token')?.trim() || '', [params]);
  const [message, setMessage] = useState('Confirming your email…');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) {
      setError('This confirmation link is missing a token.');
      return;
    }
    void api
      .confirmEmail(token)
      .then((result) => setMessage(result.message))
      .catch((err) => setError(getUserErrorMessage(err, 'Could not confirm this email.')));
  }, [token]);

  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <div className="panel-padded w-full max-w-md space-y-4">
        <h1 className="page-heading">Confirm email</h1>
        {error ? <p className="text-sm text-negative">{error}</p> : <p className="page-desc">{message}</p>}
        <Link to="/login" className="text-sm underline-offset-2 hover:underline">
          Go to sign in
        </Link>
      </div>
    </div>
  );
}
