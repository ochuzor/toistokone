import { useState } from 'react'
import { login, type CurrentUser } from '../lib/api'

export default function Login({ onLogin }: { onLogin: (user: CurrentUser) => void }) {
  const [username, setUsername] = useState(''); const [password, setPassword] = useState(''); const [error, setError] = useState<string | null>(null)
  return <section className="card login-card"><p className="eyebrow">ToistoKone</p><h1>Welcome back</h1><p className="login-intro">Sign in to continue your Finnish practice.</p><form className="login-form" onSubmit={(event) => { event.preventDefault(); void login(username, password).then(onLogin).catch((caught) => setError(caught instanceof Error ? caught.message : 'Unable to sign in.')) }}><label>Username<input autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} required /></label><label>Password<input autoComplete="current-password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} required /></label>{error && <p className="error" role="alert">{error}</p>}<button className="button">Sign in</button></form></section>
}
