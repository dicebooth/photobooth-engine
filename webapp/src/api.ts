import { signOut } from 'firebase/auth'
import { getFirebaseAuth } from './services/firebase'

export type Phase = 'idle' | 'waiting_shot' | 'approval' | 'copies' | 'processing'

export interface EventItem {
  id: string
  name: string
  slug: string
  city?: string | null
  start_time?: string | null
  end_time?: string | null
  privacy_consent_enabled?: boolean
  created_at?: string
}

export interface EngineState {
  version: number
  phase: Phase
  status: string
  preview: { id: number; kind: 'shot' | 'framed' | null; available: boolean }
  copies: { min: number; max: number; warn: number }
  hardware: { camera: boolean | null; printer: boolean | null; camera_connection?: string }
  event: EventItem | null
  event_name: string
  user_email: string | null
}

export interface GalleryPhoto {
  name: string
  /** changes with the file: used to bust the browser cache */
  version: number
}

export class UnauthorizedError extends Error {}

export function withToken(path: string, token: string): string {
  const sep = path.includes('?') ? '&' : '?'
  return `${path}${sep}token=${encodeURIComponent(token)}`
}

async function getFreshToken(forceRefresh = false): Promise<string> {
  const user = getFirebaseAuth()?.currentUser
  if (!user) throw new UnauthorizedError()
  return user.getIdToken(forceRefresh)
}

async function request<T>(path: string, init?: RequestInit, retried = false): Promise<T> {
  const token = await getFreshToken(retried)
  const res = await fetch(path, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
      ...init?.headers,
    },
  })
  if (res.status === 401) {
    if (!retried && getFirebaseAuth()?.currentUser) {
      return request<T>(path, init, true)
    }
    throw new UnauthorizedError()
  }
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body.error ?? `HTTP ${res.status}`)
  return body as T
}

export async function logout(): Promise<void> {
  const auth = getFirebaseAuth()
  try {
    if (auth?.currentUser) {
      await request('/api/logout', { method: 'POST', body: '{}' })
    }
  } catch {
    // proceed with local Firebase signOut even if the engine is unreachable
  }
  if (auth) await signOut(auth)
}

export const api = {
  state: () => request<EngineState>('/api/state'),
  userEvents: () => request<{ events: EventItem[] }>('/api/user-events').then((r) => r.events ?? []),
  selectEvent: (event: EventItem) =>
    request<{ ok: boolean; event: EventItem }>('/api/event', {
      method: 'POST',
      body: JSON.stringify(event),
    }),
  gallery: () => request<{ photos: GalleryPhoto[] }>('/api/gallery'),
  /** prints are made in pairs: `pending` photos are waiting for the next one */
  reprint: (name: string, copies: number) =>
    request<{ ok: boolean; pending: number }>('/api/reprint', {
      method: 'POST',
      body: JSON.stringify({ name, copies }),
    }),
  approve: (accepted: boolean) =>
    request('/api/approval', { method: 'POST', body: JSON.stringify({ accepted }) }),
  copies: (copies: number) =>
    request('/api/copies', { method: 'POST', body: JSON.stringify({ copies }) }),
  /** undo the photo approval: back from the copies selection to the framed preview */
  back: () => request('/api/back', { method: 'POST', body: '{}' }),
  previewUrl: (token: string, id: number) => withToken(`/api/preview?id=${id}`, token),
  galleryUrl: (token: string, photo: GalleryPhoto, thumb: boolean) =>
    withToken(`/api/gallery/${encodeURIComponent(photo.name)}?v=${photo.version}${thumb ? '&thumb=1' : ''}`, token),
  eventsUrl: (token: string) => withToken('/api/events', token),
}
