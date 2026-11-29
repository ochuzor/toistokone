import { useState, type FormEvent } from 'react'

import { changePassword, type CurrentUser } from '../lib/api'

export default function ChangePassword({ onChanged, onSignOut }: { onChanged: (user: CurrentUser) => void; onSignOut: () => void }) {
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [error, setError] = useState<string | null>(null)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (newPassword !== confirmation) { setError('The new passwords do not match.'); return }
    void changePassword(currentPassword, newPassword).then(onChanged).catch((caught) => setError(caught instanceof Error ? caught.message : 'Unable to change password.'))
  }

  return <section className="card login-card"><p className="eyebrow">First sign-in</p><h1>Choose your password</h1><p className="login-intro">Set a password that only you know before continuing to practice.</p><form className="login-form" onSubmit={submit}><label>Temporary password<input autoComplete="current-password" type="password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} required /></label><label>New password<input autoComplete="new-password" minLength={10} type="password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} required /></label><label>Confirm new password<input autoComplete="new-password" minLength={10} type="password" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} required /></label>{error && <p className="error" role="alert">{error}</p>}<button className="button">Save password</button><button className="text-button" onClick={onSignOut} type="button">Sign out</button></form></section>
}
