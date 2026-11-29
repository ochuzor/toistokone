import { useEffect, useState, type FormEvent } from 'react'

import { createAdminUser, deactivateAdminUser, fetchAdminUsers, resetAdminUserPassword, type AdminUser, type TemporaryPassword } from '../lib/api'

export default function AdminUsers() {
  const [users, setUsers] = useState<AdminUser[]>([])
  const [username, setUsername] = useState('')
  const [temporaryPassword, setTemporaryPassword] = useState<TemporaryPassword | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const refresh = () => void fetchAdminUsers().then(setUsers).catch((caught) => setError(caught instanceof Error ? caught.message : 'Unable to load learner accounts.')).finally(() => setLoading(false))
  useEffect(refresh, [])
  const create = (event: FormEvent) => { event.preventDefault(); setError(null); void createAdminUser(username).then((created) => { setTemporaryPassword(created); setUsername(''); refresh() }).catch((caught) => setError(caught instanceof Error ? caught.message : 'Unable to create learner.')) }
  const reset = (user: AdminUser) => { if (!window.confirm(`Reset the password for ${user.username}?`)) return; setError(null); void resetAdminUserPassword(user.id).then((updated) => { setTemporaryPassword(updated); refresh() }).catch((caught) => setError(caught instanceof Error ? caught.message : 'Unable to reset password.')) }
  const deactivate = (user: AdminUser) => { if (!window.confirm(`Deactivate ${user.username}? They will no longer be able to sign in.`)) return; setError(null); void deactivateAdminUser(user.id).then(refresh).catch((caught) => setError(caught instanceof Error ? caught.message : 'Unable to deactivate learner.')) }

  return <section className="card admin-card"><p className="eyebrow">Class administration</p><h1>Learner accounts</h1><p className="login-intro">Create named accounts for classmates. New and reset passwords are shown once, so share them securely.</p><form className="admin-create-form" onSubmit={create}><label>New learner username<input value={username} onChange={(event) => setUsername(event.target.value)} required /></label><button className="button">Create learner</button></form>{temporaryPassword && <section className="temporary-password" aria-live="polite"><strong>{temporaryPassword.username}’s temporary password</strong><code>{temporaryPassword.temporary_password}</code><p>Copy this now. They must replace it at their first sign-in.</p><button className="text-button" onClick={() => setTemporaryPassword(null)}>Hide password</button></section>}{error && <p className="error" role="alert">{error}</p>}{loading ? <p>Loading accounts…</p> : <ul className="admin-user-list">{users.map((user) => <li key={user.id}><div><strong>{user.username}</strong><small>{user.is_admin ? 'Administrator' : user.is_active ? user.must_change_password ? 'Temporary password pending' : 'Active learner' : 'Deactivated'}</small></div>{!user.is_admin && user.is_active && <div><button className="text-button" onClick={() => reset(user)}>Reset password</button><button className="text-button danger-button" onClick={() => deactivate(user)}>Deactivate</button></div>}</li>)}</ul>}</section>
}
