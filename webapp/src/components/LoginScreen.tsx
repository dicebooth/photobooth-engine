import { FormEvent, useState } from 'react'
import { signInWithEmailAndPassword } from 'firebase/auth'
import { initFirebase } from '../services/firebase'

export function LoginScreen() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const auth = await initFirebase()
      await signInWithEmailAndPassword(auth, email.trim(), password)
    } catch {
      setError('Autenticazione fallita. Controlla email e password.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-screen">
      <img src="/icon.svg" alt="" width="72" height="72" />
      <h1>Photobooth</h1>
      <p className="muted">Accedi con il tuo account per selezionare l&apos;evento.</p>

      <form onSubmit={handleLogin} className="auth-form">
        <label className="auth-field">
          <span>Email</span>
          <input
            type="email"
            placeholder="nome@esempio.it"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="email"
            required
          />
        </label>

        <label className="auth-field">
          <span>Password</span>
          <input
            type="password"
            placeholder="Password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
            required
          />
        </label>

        <button className="btn btn-print" type="submit" disabled={loading}>
          {loading ? 'Accesso in corso...' : 'Accedi'}
        </button>
      </form>

      {error && <p className="panel-error">{error}</p>}
    </div>
  )
}
