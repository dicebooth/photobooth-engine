import { initializeApp } from 'firebase/app'
import { Auth, connectAuthEmulator, getAuth } from 'firebase/auth'

interface RuntimeFirebaseConfig {
  apiKey?: string
  authDomain?: string
  projectId?: string
  storageBucket?: string
  messagingSenderId?: string
  appId?: string
  emulatorHost?: string
}

let authInstance: Auth | null = null
let initPromise: Promise<Auth> | null = null

function buildEmulatorUrl(emulatorHost: string): string {
  const clean = emulatorHost.trim().replace(/^https?:\/\//, '').replace(/\/$/, '')
  if (!clean) return ''
  // If the portal is opened from another device on the LAN, point localhost emulator to the portal host
  const host =
    clean.startsWith('localhost:') && window.location.hostname && window.location.hostname !== 'localhost'
      ? `${window.location.hostname}:${clean.slice('localhost:'.length)}`
      : clean
  return `http://${host}`
}

export function getFirebaseAuth(): Auth | null {
  return authInstance
}

export function initFirebase(): Promise<Auth> {
  if (authInstance) return Promise.resolve(authInstance)
  if (initPromise) return initPromise

  initPromise = (async () => {
    let runtime: RuntimeFirebaseConfig = {}
    try {
      const res = await fetch('/api/config', { cache: 'no-store' })
      if (res.ok) {
        runtime = (await res.json()) as RuntimeFirebaseConfig
      }
    } catch {
      // fall back to build-time Vite env vars
    }

    const apiKey = (import.meta.env.VITE_FIREBASE_API_KEY || runtime.apiKey || '').trim()
    const emulatorHost = (
      import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_URL ||
      runtime.emulatorHost ||
      (import.meta.env.DEV ? 'localhost:9099' : '')
    ).trim()

    if (!apiKey && !emulatorHost) {
      throw new Error('Configurazione Firebase mancante: imposta firebase_api_key in settings.yaml o webapp/.env')
    }

    const firebaseConfig = {
      apiKey: apiKey || 'demo-api-key',
      authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN || runtime.authDomain || 'localhost',
      projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID || runtime.projectId || 'demo-dicebooth',
      storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET || runtime.storageBucket,
      messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID || runtime.messagingSenderId,
      appId: import.meta.env.VITE_FIREBASE_APP_ID || runtime.appId,
    }

    const app = initializeApp(firebaseConfig)
    const auth = getAuth(app)

    if (emulatorHost) {
      connectAuthEmulator(auth, buildEmulatorUrl(emulatorHost), { disableWarnings: true })
    }

    authInstance = auth
    return auth
  })().catch((err) => {
    initPromise = null
    throw err
  })

  return initPromise
}
