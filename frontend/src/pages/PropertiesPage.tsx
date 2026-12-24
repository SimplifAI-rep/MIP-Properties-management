import { Fragment, useDeferredValue, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { TransactionTable } from '../components/TransactionTable';
import { EntityFeedbackButton } from '../components/ui/EntityFeedbackButton';
import { MoneyValue } from '../components/ui/MoneyValue';
import {
  EmptyState,
  ErrorState,
  formatCurrency,
  InlineError,
  LoadingState,
} from '../components/ui/States';
import { TableSearchField } from '../components/ui/TableSearchField';
import { Tooltip } from '../components/ui/Tooltip';
import type { OwnerSummary, Property, PropertyDetail } from '../types';
import {
  ownerTransactionsState,
  propertyTransactionsState,
} from '../utils/transactionsNav';
import { mergeAndSortTransactions } from '../utils/transactionView';
import { getUserErrorMessage } from '../utils/errors';
import { matchesSearch } from '../utils/searchText';

const PROPERTY_COL_COUNT = 9;

function formatPropertyFeedback(property: Property): string {
  return [
    'Feedback about this property:',
    `Property: ${property.name}`,
    `Prop ID: ${property.client_prop_id}`,
    `Property UUID: ${property.id}`,
    `Owner: ${property.owner_name}`,
    `Status: ${property.status}`,
    `Incoming: ${property.total_incoming ?? '0'}`,
    `Outgoing: ${property.total_outgoing ?? '0'}`,
    `Balance: ${property.net_balance ?? '0'}`,
  ].join('\n');
}

function recentPropertyTransactions(detail: PropertyDetail) {
  return mergeAndSortTransactions(
    detail.recent_deposits ?? [],
    detail.recent_expenses ?? [],
    10,
  );
}

function statusBadgeClass(status: string) {
  return status === 'active' ? 'badge-deposit' : 'badge-neutral';
}

function PropertyStatusSelect({
  property,
  disabled,
  onChange,
}: {
  property: Pick<Property, 'id' | 'status'>;
  disabled?: boolean;
  onChange: (status: 'active' | 'inactive') => void;
}) {
  const value = property.status === 'active' ? 'active' : 'inactive';
  return (
    <label className="inline-flex items-center gap-2" onClick={(event) => event.stopPropagation()}>
      <span className={`${statusBadgeClass(value)} pointer-events-none`}>
        {value === 'active' ? 'Active' : 'Inactive'}
      </span>
      <select
        className="field py-1 text-xs"
        value={value}
        disabled={disabled}
        aria-label="Property status"
        onChange={(event) => onChange(event.target.value as 'active' | 'inactive')}
        onClick={(event) => event.stopPropagation()}
      >
        <option value="active">Active</option>
        <option value="inactive">Inactive</option>
      </select>
    </label>
  );
}

function PropertyExpandedDetails({
  detail,
  isLoading,
  isError,
  error,
  statusError,
  statusPending,
  onStatusChange,
  onNavigateTransactions,
}: {
  detail: PropertyDetail | undefined;
  isLoading: boolean;
  isError: boolean;
  error: unknown;
  statusError: unknown;
  statusPending: boolean;
  onStatusChange: (status: 'active' | 'inactive') => void;
  onNavigateTransactions: () => void;
}) {
  if (isLoading) {
    return <LoadingState label="Loading property..." />;
  }
  if (isError || !detail) {
    return (
      <ErrorState
        message="We couldn't load this property's details. Please try again."
        error={error}
        report={isError}
      />
    );
  }

  return (
    <div className="space-y-4" onClick={(event) => event.stopPropagation()}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-baseline gap-x-5 gap-y-1">
            <h3 className="detail-title">{detail.name}</h3>
            <span className="text-base text-slate-600 dark:text-slate-300">
              Incoming:{' '}
              <span className="amount-deposit text-lg font-semibold">
                {formatCurrency(detail.total_incoming ?? '0')}
              </span>
            </span>
            <span className="text-base text-slate-600 dark:text-slate-300">
              Outgoing:{' '}
              <span className="amount-expense text-lg font-semibold">
                {formatCurrency(detail.total_outgoing ?? '0')}
              </span>
            </span>
            <span className="text-lg font-semibold">
              Balance: <MoneyValue amount={detail.net_balance ?? '0'} />
            </span>
          </div>
          {detail.address ? <p className="muted-text">{detail.address}</p> : null}
          {detail.note ? <p className="muted-text">Note: {detail.note}</p> : null}
          <p className="mt-1 font-mono text-xs text-muted">Prop ID: {detail.client_prop_id}</p>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <Link
              to="/transactions"
              state={ownerTransactionsState(detail.owner_id)}
              className="nav-text-link text-sm"
            >
              Owner: {detail.owner.name}
            </Link>
            <div>
              <span className="label-text">Status</span>
              <div className="mt-1">
                <PropertyStatusSelect
                  property={detail}
                  disabled={statusPending}
                  onChange={onStatusChange}
                />
              </div>
            </div>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/transactions"
            state={propertyTransactionsState(detail.id, detail.client_prop_id)}
            className="btn-primary inline-flex"
          >
            View transactions
          </Link>
          <EntityFeedbackButton message={formatPropertyFeedback(detail)} />
        </div>
      </div>

      {statusError ? (
        <InlineError
          message={getUserErrorMessage(
            statusError,
            'Could not update property status. Please try again.',
          )}
          error={statusError}
        />
      ) : null}

      <div>
        <h4 className="subheading">
          <Tooltip content="Bank accounts linked for advance matching.">Bank accounts</Tooltip>
        </h4>
        <ul className="mt-2 flex flex-wrap gap-2 text-sm text-slate-600 dark:text-slate-300">
          {detail.bank_accounts.length === 0 ? (
            <li className="muted-text">No bank accounts linked.</li>
          ) : (
            detail.bank_accounts.map((account) => (
              <li key={account.id} className="list-item-muted">
                <p className="font-medium">{account.bank_name}</p>
                <p>{account.account_number}</p>
              </li>
            ))
          )}
        </ul>
      </div>

      <div className="w-full min-w-0">
        <h4 className="subheading">Recent transactions</h4>
        <div className="mt-2 w-full min-w-0">
          <TransactionTable
            rows={recentPropertyTransactions(detail)}
            emptyMessage="No recent transactions."
            showActions={false}
            onRowClick={onNavigateTransactions}
            className="w-full overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-700"
          />
        </div>
      </div>
    </div>
  );
}

export function PropertiesPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [statusError, setStatusError] = useState<unknown>(null);
  const [search, setSearch] = useState('');
  const deferredSearch = useDeferredValue(search);
  const [newOwnerId, setNewOwnerId] = useState('');
  const [newPropId, setNewPropId] = useState('');
  const [newName, setNewName] = useState('');
  const [newAddress, setNewAddress] = useState('');
  const [newCity, setNewCity] = useState('');
  const [newNote, setNewNote] = useState('');
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [createMessage, setCreateMessage] = useState<string | null>(null);
  const [createError, setCreateError] = useState<string | null>(null);

  const propertiesQuery = useQuery({
    queryKey: ['properties'],
    queryFn: api.getProperties,
  });

  const ownersQuery = useQuery({
    queryKey: ['owners'],
    queryFn: api.getOwners,
  });

  const detailQuery = useQuery({
    queryKey: ['property', expandedId],
    queryFn: () => api.getProperty(expandedId!),
    enabled: !!expandedId,
  });

  const createMutation = useMutation({
    mutationFn: api.createProperty,
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: ['properties'] });
      void queryClient.invalidateQueries({ queryKey: ['owners'] });
      resetPropertyForm();
      setCreateMessage(`Added ${created.client_prop_id}.`);
      setCreateError(null);
    },
    onError: (error) => {
      setCreateError(getUserErrorMessage(error));
      setCreateMessage(null);
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: string;
      payload: {
        owner_id: string;
        client_prop_id: string;
        name: string;
        address: string | null;
        city: string | null;
      };
    }) => api.updateProperty(id, payload),
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ['properties'] });
      void queryClient.invalidateQueries({ queryKey: ['property', updated.id] });
      void queryClient.invalidateQueries({ queryKey: ['owners'] });
      resetPropertyForm();
      setCreateMessage(`Updated ${updated.client_prop_id}.`);
      setCreateError(null);
    },
    onError: (error) => {
      setCreateError(getUserErrorMessage(error));
      setCreateMessage(null);
    },
  });

  function resetPropertyForm() {
    setEditingId(null);
    setShowCreateForm(false);
    setNewOwnerId('');
    setNewPropId('');
    setNewName('');
    setNewAddress('');
    setNewCity('');
    setNewNote('');
  }

  function startEditProperty(property: Property) {
    setEditingId(property.id);
    setShowCreateForm(true);
    setNewOwnerId(property.owner_id);
    setNewPropId(property.client_prop_id);
    setNewName(property.name);
    setNewAddress(property.address ?? '');
    setNewCity(property.city ?? '');
    setNewNote(property.note ?? '');
    setCreateMessage(null);
    setCreateError(null);
  }

  const formPending = createMutation.isPending || updateMutation.isPending;

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: 'active' | 'inactive' }) =>
      api.updatePropertyStatus(id, status),
    onSuccess: (updated) => {
      setStatusError(null);
      queryClient.setQueryData<Property[]>(['properties'], (current) =>
        (current ?? []).map((item) => (item.id === updated.id ? { ...item, ...updated } : item)),
      );
      queryClient.setQueryData(['property', updated.id], (current: Property | undefined) =>
        current ? { ...current, status: updated.status } : current,
      );
      queryClient.invalidateQueries({ queryKey: ['property', updated.id] });
      queryClient.invalidateQueries({ queryKey: ['owners'] });
    },
    onError: (error) => setStatusError(error),
  });

  function setStatus(property: Pick<Property, 'id' | 'status'>, status: 'active' | 'inactive') {
    if (property.status === status) return;
    statusMutation.mutate({ id: property.id, status });
  }

  function toggleExpand(propertyId: string) {
    setStatusError(null);
    setExpandedId((current) => (current === propertyId ? null : propertyId));
  }

  const owners = ownersQuery.data ?? [];
  const properties = useMemo(() => {
    const rows = propertiesQuery.data ?? [];
    if (!deferredSearch.trim()) return rows;
    return rows.filter((property) =>
      matchesSearch(deferredSearch, [
        property.client_prop_id,
        property.name,
        property.owner_name,
        property.address,
        property.city,
        property.status,
        property.note,
      ]),
    );
  }, [propertiesQuery.data, deferredSearch]);

  if (propertiesQuery.isLoading) return <LoadingState />;
  if (propertiesQuery.isError) {
    return (
      <ErrorState
        message="We couldn't load properties. Please try again in a moment."
        error={propertiesQuery.error}
      />
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="page-heading">Properties</h2>
        <p className="page-desc">
          View properties, company-float incoming/outgoing/balance, and linked accounts. Click a row
          to open filtered transactions, or Details to expand under the row.
        </p>
      </div>

      <div className="filter-panel">
        <TableSearchField
          value={search}
          onChange={setSearch}
          placeholder="Prop ID, name, owner, address, city, note…"
        />
      </div>

      <div className="flex justify-end">
        {showCreateForm ? null : (
          <button
            type="button"
            className="btn-primary"
            onClick={() => {
              resetPropertyForm();
              setShowCreateForm(true);
            }}
          >
            Add
          </button>
        )}
      </div>

      {showCreateForm ? (
      <section className="panel p-4 sm:p-5 space-y-3">
        <h3 className="section-title text-sm">{editingId ? 'Edit property' : 'Add a property'}</h3>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <label className="text-sm">
            <span className="label-text">Owner</span>
            <select
              className="field"
              value={newOwnerId}
              onChange={(event) => setNewOwnerId(event.target.value)}
            >
              <option value="">Select owner</option>
              {owners.map((owner: OwnerSummary) => (
                <option key={owner.id} value={owner.id}>
                  {owner.name}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="label-text">
              <Tooltip content="Client property code, for example 618 or C19.">Prop ID</Tooltip>
            </span>
            <input
              className="field font-mono"
              value={newPropId}
              onChange={(event) => setNewPropId(event.target.value)}
              placeholder="618"
            />
          </label>
          <label className="text-sm">
            <span className="label-text">Name</span>
            <input
              className="field"
              value={newName}
              onChange={(event) => setNewName(event.target.value)}
              placeholder="Property name"
            />
          </label>
          <label className="text-sm">
            <span className="label-text">Address (optional)</span>
            <input
              className="field"
              value={newAddress}
              onChange={(event) => setNewAddress(event.target.value)}
              placeholder="Street address"
            />
          </label>
          <label className="text-sm">
            <span className="label-text">City (optional)</span>
            <input
              className="field"
              value={newCity}
              onChange={(event) => setNewCity(event.target.value)}
              placeholder="City"
            />
          </label>
          <label className="text-sm sm:col-span-2">
            <span className="label-text">Note (optional)</span>
            <input
              className="field"
              value={newNote}
              onChange={(event) => setNewNote(event.target.value)}
              placeholder="Note"
            />
          </label>
          <div className="flex items-end gap-2">
            <button
              type="button"
              className="btn-primary"
              disabled={formPending}
              onClick={() => {
                if (!newOwnerId) {
                  setCreateError('Select an owner.');
                  setCreateMessage(null);
                  return;
                }
                const clientPropId = newPropId.trim();
                const name = newName.trim();
                if (!clientPropId) {
                  setCreateError('Enter a property ID.');
                  setCreateMessage(null);
                  return;
                }
                if (!name) {
                  setCreateError('Enter a property name.');
                  setCreateMessage(null);
                  return;
                }
                const payload = {
                  owner_id: newOwnerId,
                  client_prop_id: clientPropId,
                  name,
                  address: newAddress.trim() || null,
                  city: newCity.trim() || null,
                  note: newNote.trim() || null,
                };
                if (editingId) {
                  updateMutation.mutate({ id: editingId, payload });
                  return;
                }
                createMutation.mutate({ ...payload, status: 'active' });
              }}
            >
              {formPending
                ? editingId
                  ? 'Saving…'
                  : 'Adding…'
                : editingId
                  ? 'Save property'
                  : 'Add property'}
            </button>
            <button type="button" className="btn-secondary" onClick={resetPropertyForm}>
              Cancel
            </button>
          </div>
        </div>
        {createMessage ? <p className="text-sm text-positive">{createMessage}</p> : null}
        {createError ? <p className="text-sm text-negative">{createError}</p> : null}
      </section>
      ) : null}

      <section className="panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="table-shell">
            <thead className="table-head">
              <tr>
                <th className="px-5 py-3 font-medium">
                  <Tooltip content="Client property ID from the source files.">ID</Tooltip>
                </th>
                <th className="px-5 py-3 font-medium">Property</th>
                <th className="px-5 py-3 font-medium">Owner</th>
                <th className="px-5 py-3 font-medium">Note</th>
                <th className="px-5 py-3 font-medium">
                  <Tooltip content="Company-float advances (excludes rental income).">
                    Incoming
                  </Tooltip>
                </th>
                <th className="px-5 py-3 font-medium">
                  <Tooltip content="Company-float expenses (excludes resident/owner paid).">
                    Outgoing
                  </Tooltip>
                </th>
                <th className="px-5 py-3 font-medium">
                  <Tooltip content="Same as Transactions Balance: Inflow − Expenses. Rental income and He/She paid are excluded.">
                    Balance
                  </Tooltip>
                </th>
                <th className="px-5 py-3 font-medium">
                  <Tooltip content="Set active or inactive. Data import also refreshes this from the current client list.">
                    Status
                  </Tooltip>
                </th>
                <th className="px-5 py-3 font-medium" />
              </tr>
            </thead>
            <tbody>
              {properties.map((property) => {
                const expanded = expandedId === property.id;
                return (
                  <Fragment key={property.id}>
                    <tr
                      onClick={() =>
                        navigate('/transactions', {
                          state: propertyTransactionsState(property.id, property.client_prop_id),
                        })
                      }
                      className={`table-row-link ${expanded ? 'table-row-selected' : ''}`}
                    >
                      <td className="px-5 py-3 font-mono text-xs">{property.client_prop_id}</td>
                      <td className="px-5 py-3 font-medium">
                        {property.name}
                        {property.city ? (
                          <span className="mt-0.5 block text-xs font-normal opacity-70">
                            {property.city}
                          </span>
                        ) : null}
                      </td>
                      <td
                        className="px-5 py-3"
                        onClick={(event) => {
                          event.stopPropagation();
                          navigate('/transactions', {
                            state: ownerTransactionsState(property.owner_id),
                          });
                        }}
                      >
                        <span className="nav-text-link">{property.owner_name}</span>
                      </td>
                      <td className="px-5 py-3 muted-text">
                        {property.note?.trim() ? property.note : '—'}
                      </td>
                      <td className="px-5 py-3 amount-deposit">
                        {formatCurrency(property.total_incoming ?? '0')}
                      </td>
                      <td className="px-5 py-3 amount-expense">
                        {formatCurrency(property.total_outgoing ?? '0')}
                      </td>
                      <td className="px-5 py-3 font-medium">
                        <MoneyValue amount={property.net_balance ?? '0'} />
                      </td>
                      <td className="px-5 py-3" onClick={(event) => event.stopPropagation()}>
                        <PropertyStatusSelect
                          property={property}
                          disabled={statusMutation.isPending}
                          onChange={(status) => setStatus(property, status)}
                        />
                      </td>
                      <td className="px-5 py-3">
                        <div
                          className="flex flex-nowrap items-center gap-1.5 whitespace-nowrap"
                          onClick={(event) => event.stopPropagation()}
                        >
                          <button
                            type="button"
                            className="btn-secondary shrink-0 text-xs"
                            aria-expanded={expanded}
                            onClick={() => toggleExpand(property.id)}
                          >
                            {expanded ? 'Close' : 'Details'}
                          </button>
                          <button
                            type="button"
                            className="btn-secondary shrink-0 text-xs"
                            onClick={() => startEditProperty(property)}
                          >
                            Edit
                          </button>
                          <EntityFeedbackButton message={formatPropertyFeedback(property)} />
                        </div>
                      </td>
                    </tr>
                    {expanded ? (
                      <tr className="bg-slate-50/80 dark:bg-slate-900/40">
                        <td colSpan={PROPERTY_COL_COUNT} className="w-full px-5 py-4">
                          <PropertyExpandedDetails
                            detail={detailQuery.data}
                            isLoading={detailQuery.isLoading}
                            isError={detailQuery.isError}
                            error={detailQuery.error}
                            statusError={statusError}
                            statusPending={statusMutation.isPending}
                            onStatusChange={(status) => {
                              if (detailQuery.data) setStatus(detailQuery.data, status);
                            }}
                            onNavigateTransactions={() =>
                              navigate('/transactions', {
                                state: propertyTransactionsState(
                                  property.id,
                                  property.client_prop_id,
                                ),
                              })
                            }
                          />
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
        {properties.length === 0 ? (
          <div className="p-5">
            <EmptyState
              message={
                deferredSearch.trim()
                  ? 'No properties match your search.'
                  : 'No properties found. Import client Excel data from Data import.'
              }
            />
          </div>
        ) : null}
      </section>
    </div>
  );
}
