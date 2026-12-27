import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { InlineError, LoadingState } from '../components/ui/States';

export function AdminUsersPage() {
  const queryClient = useQueryClient();
  const [email, setEmail] = useState('');
  const usersQuery = useQuery({ queryKey: ['admin-users'], queryFn: api.listUsers });
  const invitesQuery = useQuery({ queryKey: ['admin-invites'], queryFn: api.listInvites });
  const inviteMutation = useMutation({
    mutationFn: () => api.createInvite(email.trim()),
    onSuccess: () => {
      setEmail('');
      void queryClient.invalidateQueries({ queryKey: ['admin-invites'] });
    },
  });

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    inviteMutation.mutate();
  };

  return (
    <div className="space-y-4">
      <div>
        <h2 className="page-heading">Users</h2>
        <p className="page-desc">Invite people by email. Public signup is closed.</p>
        <p className="mt-2 text-sm">
          <Link to="/login" className="underline-offset-2 hover:underline">
            Back to sign in
          </Link>
        </p>
      </div>
      <form className="panel-padded flex flex-col gap-3 sm:flex-row sm:items-end" onSubmit={handleSubmit}>
        <label className="block min-w-0 flex-1 text-sm">
          <span className="label-text">Invite email</span>
          <input
            type="email"
            className="field"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>
        <button type="submit" className="btn-primary" disabled={inviteMutation.isPending || !email.trim()}>
          {inviteMutation.isPending ? 'Sending…' : 'Send invite'}
        </button>
      </form>
      {inviteMutation.error ? <InlineError error={inviteMutation.error} /> : null}
      {inviteMutation.isSuccess ? <p className="text-sm">Invite sent.</p> : null}

      <section className="panel overflow-hidden">
        <h3 className="border-b border-slate-200 px-4 py-3 font-medium dark:border-slate-700">Accounts</h3>
        {usersQuery.isLoading ? <LoadingState label="Loading users…" /> : null}
        {usersQuery.error ? <InlineError error={usersQuery.error} /> : null}
        <ul className="divide-y divide-slate-200 dark:divide-slate-700">
          {(usersQuery.data ?? []).map((user) => (
            <li key={user.id} className="px-4 py-3 text-sm">
              <span className="font-medium">{user.username}</span>
              <span className="muted-text"> · {user.email}</span>
            </li>
          ))}
          {usersQuery.data?.length === 0 ? (
            <li className="px-4 py-3 text-sm muted-text">No accounts yet.</li>
          ) : null}
        </ul>
      </section>

      <section className="panel overflow-hidden">
        <h3 className="border-b border-slate-200 px-4 py-3 font-medium dark:border-slate-700">Invites</h3>
        {invitesQuery.isLoading ? <LoadingState label="Loading invites…" /> : null}
        {invitesQuery.error ? <InlineError error={invitesQuery.error} /> : null}
        <ul className="divide-y divide-slate-200 dark:divide-slate-700">
          {(invitesQuery.data ?? []).map((invite) => (
            <li key={invite.id} className="px-4 py-3 text-sm">
              {invite.email}
              <span className="muted-text">
                {' '}
                · {invite.accepted_at ? 'accepted' : 'pending'}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
