export interface Destination {
  name: string
  summary: string
  tags: string[]
}

export interface Attraction {
  id: string
  name: string
  description: string
  area: string
  address?: string | null
  tags: string[]
  indoor?: boolean
  source: 'catalog' | 'amap'
  sourceUrl?: string | null
  mapUrl: string
  longitude?: number | null
  latitude?: number | null
}

export interface ForecastDay {
  date: string
  dayCondition: string
  nightCondition: string
  high: number | null
  low: number | null
}

export interface DestinationContext {
  destination: string
  attractions: Attraction[]
  weather: {
    status: 'available' | 'partial' | 'unavailable' | 'out_of_range'
    source?: 'amap' | null
    reportTime?: string | null
    message?: string | null
    days: ForecastDay[]
  }
  mapUrl: string
}

export interface Requirements {
  destination: string
  days: number
  travelers: number
  budget: number
  startDate?: string
  preferences: string[]
}

export type Category = 'attraction' | 'food' | 'hotel' | 'transport' | 'free'

export interface Activity {
  time: string
  title: string
  category: Category
  description: string
  location: string
  durationMinutes: number
  cost: number
  sourceIds: string[]
  placeId?: string | null
  indoor?: boolean
}

export interface Day {
  day: number
  title: string
  area: string
  date?: string | null
  subtotal: number
  items: Activity[]
}

export interface Source {
  id: string
  title: string
  url?: string
  updatedAt?: string
}

export interface Plan {
  destination: string
  title: string
  summary: string
  totalCost: number
  currency: string
  days: Day[]
  sources: Source[]
  warnings: string[]
  changes: string[]
}

export interface Snapshot {
  tripId: string
  version: number
  saved: boolean
  requirements: Requirements
  plan: Plan
}

export interface SavedTrip {
  tripId: string
  version: number
  destination: string
  days: number
  updatedAt: string
  totalCost: number
}

export interface Version {
  version: number
  saved: boolean
  title: string
}

export interface JobRef {
  tripId: string
  jobId: string
}

export interface Job {
  status: 'queued' | 'running' | 'succeeded' | 'failed'
  stage: string
  message?: string
  tripId: string
  version?: number
}

async function request<T>(url: string, body?: object, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    const options = body === undefined
      ? { signal }
      : {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
          signal,
        }
    response = await fetch(`/api${url}`, options)
  } catch (error) {
    if (signal?.aborted) throw error
    throw new Error('暂时无法连接规划服务，请稍后重试。')
  }

  if (!response.ok) {
    const problem = await response.json().catch(() => null) as {
      message?: string
      detail?: string
    } | null
    const detail = problem?.message || problem?.detail
    if (typeof detail === 'string' && detail.trim()) throw new Error(detail)
    if (response.status >= 500) throw new Error('规划服务暂时不可用，请稍后重试。')
    if (response.status === 404) throw new Error('未找到这份行程或任务。')
    throw new Error('请求未完成，请检查填写内容后重试。')
  }
  return response.json() as Promise<T>
}

function specificVersion(version?: number) {
  return version === undefined ? '' : `?version=${version}`
}

function tripPath(tripId: string) {
  return `/plans/${encodeURIComponent(tripId)}`
}

export const api = {
  destinations: () => request<{ destinations: Destination[] }>('/destinations'),
  destinationContext: (destination: string, days: number, startDate?: string, signal?: AbortSignal) => {
    const params = new URLSearchParams({ days: String(days) })
    if (startDate) params.set('startDate', startDate)
    const path = `/destinations/${encodeURIComponent(destination)}/context?${params}`
    return request<DestinationContext>(path, undefined, signal)
  },

  create: (requirements: Requirements) => request<JobRef>('/plans', requirements),
  job: (jobId: string) => request<Job>(`/jobs/${encodeURIComponent(jobId)}`),
  revise: (tripId: string, baseVersion: number, message: string) =>
    request<JobRef>(`${tripPath(tripId)}/revisions`, { message, baseVersion }),

  trip: (tripId: string, version?: number) => request<Snapshot>(tripPath(tripId) + specificVersion(version)),
  versions: (tripId: string) => request<{ versions: Version[] }>(`${tripPath(tripId)}/versions`),
  save: (tripId: string, version: number) => request<Snapshot>(`${tripPath(tripId)}/save`, { version }),
  saved: () => request<{ plans: SavedTrip[] }>('/plans'),
  export: (tripId: string, version: number) => `/api${tripPath(tripId)}/export${specificVersion(version)}`,
}
