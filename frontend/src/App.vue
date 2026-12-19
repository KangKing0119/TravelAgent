<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { ArrowRight, Bookmark, X } from 'lucide-vue-next'
import {
  api, type Destination, type Job, type JobRef, type Requirements,
  type SavedTrip, type Snapshot, type Version,
} from './api'
import LandscapeHero from './components/LandscapeHero.vue'
import Soundscape from './components/Soundscape.vue'
import Inspiration from './components/Inspiration.vue'
import CityBrief from './components/CityBrief.vue'
import HistoryDrawer from './components/HistoryDrawer.vue'
import ItineraryView from './components/ItineraryView.vue'
import TripComposer from './components/TripComposer.vue'
import { normalizeCityQuery } from './format'

const TASK_KEY = 'wayfind.job.v2'
const TRIP_KEY = 'wayfind.trip.v2'

const FALLBACK: Destination[] = [
  { name: '杭州', summary: '西湖边散步，茶山里歇脚，在江南慢下来。', tags: ['山水自然', '人文历史', '美食'] },
  { name: '成都', summary: '从茶馆到街巷，走进巴蜀的日常。', tags: ['美食', '人文历史', '亲子'] },
  { name: '厦门', summary: '海岸、岛屿和骑楼，把时间留给海风。', tags: ['山水自然', '摄影', '美食'] },
]

const STAGE_LABELS: Record<string, string> = {
  queued: '正在等待规划服务',
  requirements: '正在整理旅行条件',
  retrieval: '正在查找目的地攻略',
  selection: '正在筛选适合你的地点',
  dining: '正在搭配餐饮与住宿',
  scheduling: '正在安排每日行程',
  validation: '正在核对时间和费用',
  complete: '正在准备行程预览',
}

const scene = ref(0)
const preview = ref<HTMLDialogElement>()
const previewCity = ref('')

const destinations = ref<Destination[]>(FALLBACK)
const requirements = ref<Requirements>({
  destination: '',
  days: 3,
  travelers: 2,
  budget: 3000,
  preferences: ['自然风光', '美食体验'],
})

const snapshot = ref<Snapshot>()
const versions = ref<Version[]>([])
const latestVersion = ref(0)
const view = ref<'home' | 'plan'>('home')
const navTarget = ref('home')
const isPlanView = computed(() => view.value === 'plan' && Boolean(snapshot.value))

const busy = ref<'create' | 'revise'>()
const stage = ref('正在提交规划')
const error = ref('')
const info = ref('')
const saving = ref(false)

const historyOpen = ref(false)
const historyLoading = ref(false)
const historyError = ref('')
const history = ref<SavedTrip[]>([])

function readLocal<T>(key: string): T | undefined {
  try {
    const value = localStorage.getItem(key)
    return value ? JSON.parse(value) as T : undefined
  } catch {
    return undefined
  }
}

function writeLocal(key: string, value?: object) {
  try {
    if (value) {
      localStorage.setItem(key, JSON.stringify(value))
    } else {
      localStorage.removeItem(key)
    }
  } catch {
    // 无法写入本地记录时，当前页面仍可继续规划。
  }
}

function describe(cause: unknown) {
  return cause instanceof Error ? cause.message : '操作未完成，请稍后重试。'
}

function scrollTo(id: string) {
  nextTick(() => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
}

function goHome(anchor?: string) {
  if (busy.value) return
  view.value = 'home'
  navTarget.value = anchor || 'home'
  error.value = ''
  info.value = ''
  if (anchor) {
    scrollTo(anchor)
  } else {
    nextTick(() => window.scrollTo({ top: 0, behavior: 'smooth' }))
  }
}

function openPlan() {
  if (!snapshot.value || busy.value) return
  view.value = 'plan'
  nextTick(() => window.scrollTo({ top: 0, behavior: 'smooth' }))
}

function showPreview(name: string) {
  previewCity.value = normalizeCityQuery(name)
  preview.value?.showModal()
}

function updateForm(value: Requirements) {
  requirements.value = value
  error.value = ''
}

function chooseCity(name: string) {
  preview.value?.close()
  navTarget.value = 'home'
  requirements.value = { ...requirements.value, destination: name }
  error.value = ''
  nextTick(() => {
    const composer = document.getElementById('composer')
    if (!composer) return
    composer.scrollIntoView({ block: 'center', behavior: 'smooth' })
    composer.focus({ preventScroll: true })
  })
}

function selectSnapshot(value: Snapshot, keepForm = false) {
  // 切回旧版时仍要记住最新版本号，换行程才重置。
  const sameTrip = snapshot.value?.tripId === value.tripId
  if (!sameTrip) versions.value = []
  latestVersion.value = Math.max(value.version, sameTrip ? latestVersion.value : 0)
  snapshot.value = value
  if (!keepForm) {
    requirements.value = {
      ...value.requirements,
      preferences: [...(value.requirements.preferences ?? [])],
    }
  }

  view.value = 'plan'
  nextTick(() => window.scrollTo({ top: 0 }))
  writeLocal(TRIP_KEY, { tripId: value.tripId, version: value.version })
  refreshVersions(value.tripId)
}

async function refreshVersions(tripId: string) {
  try {
    const { versions: list } = await api.versions(tripId)
    if (snapshot.value?.tripId !== tripId) return
    versions.value = list.slice().sort((first, next) => next.version - first.version)
    latestVersion.value = Math.max(latestVersion.value, versions.value[0]?.version || 0)
  } catch {
    // 版本列表加载失败，照常显示当前行程。
  }
}

function applyStage(job: Job) {
  stage.value = job.message || STAGE_LABELS[job.stage] || '正在为你规划行程'
  return job.status === 'failed' || job.status === 'succeeded'
}

function streamJob(jobId: string): Promise<Job | undefined> {
  if (typeof EventSource !== 'function') return Promise.resolve(undefined)
  return new Promise(resolve => {
    const events = new EventSource(`/api/jobs/${encodeURIComponent(jobId)}/events`)
    let timer: ReturnType<typeof setTimeout>

    function finish(job?: Job) {
      clearTimeout(timer)
      events.close()
      resolve(job)
    }

    function renew() {
      clearTimeout(timer)
      timer = setTimeout(finish, 18_000)
    }

    renew()
    events.onerror = () => finish()
    events.onmessage = event => {
      try {
        const job = JSON.parse(event.data) as Job
        if (applyStage(job)) finish(job)
        else renew()
      } catch {
        finish()
      }
    }
  })
}

async function pollJob(jobId: string) {
  for (let attempt = 0; attempt < 240; attempt++) {
    const job = await api.job(jobId)
    if (applyStage(job)) return job
    await new Promise(resolve => setTimeout(resolve, 850))
  }
  throw new Error('规划仍在运行。刷新页面可以继续查看进度。')
}

async function waitForJob(task: JobRef) {
  writeLocal(TASK_KEY, task)
  // SSE 断开或长时间没收到进度时，轮询同一个任务，避免重复提交。
  const job = await streamJob(task.jobId) || await pollJob(task.jobId)
  if (job.status === 'failed') {
    writeLocal(TASK_KEY)
    throw new Error(job.message || '未能完成规划，请调整条件后重试。')
  }
  const value = await api.trip(task.tripId, job.version)
  writeLocal(TASK_KEY)
  return value
}

async function submitPlan() {
  if (busy.value) return
  error.value = ''
  info.value = ''
  busy.value = 'create'
  stage.value = '正在提交规划'
  try {
    const destination = normalizeCityQuery(requirements.value.destination)
    const task = await api.create({ ...requirements.value, destination })
    selectSnapshot(await waitForJob(task))
  } catch (cause) {
    error.value = describe(cause)
  } finally {
    busy.value = undefined
  }
}

async function revise(message: string) {
  const current = snapshot.value
  if (!current || busy.value) return
  error.value = ''
  info.value = ''
  busy.value = 'revise'
  stage.value = '正在提交修改'
  try {
    const task = await api.revise(current.tripId, current.version, message)
    selectSnapshot(await waitForJob(task))
    info.value = `已更新至第 ${snapshot.value?.version} 版`
  } catch (cause) {
    error.value = describe(cause)
  } finally {
    busy.value = undefined
  }
}

async function saveCurrent() {
  const current = snapshot.value
  if (!current || saving.value || busy.value) return
  saving.value = true
  error.value = ''
  info.value = ''
  try {
    const saved = await api.save(current.tripId, current.version)
    if (snapshot.value?.tripId === current.tripId && snapshot.value.version === current.version) {
      snapshot.value = saved
      refreshVersions(saved.tripId)
      info.value = '行程已保存到「我的行程」。'
    }
  } catch (cause) {
    error.value = describe(cause)
  } finally {
    saving.value = false
  }
}

async function showHistory() {
  historyOpen.value = true
  historyLoading.value = true
  historyError.value = ''
  try {
    history.value = (await api.saved()).plans
  } catch (cause) {
    historyError.value = describe(cause)
  } finally {
    historyLoading.value = false
  }
}

async function openSaved(entry: SavedTrip) {
  if (busy.value || historyLoading.value) return
  historyError.value = ''
  historyLoading.value = true
  try {
    const recent = await api.trip(entry.tripId)
    const selected = recent.version === entry.version
      ? recent
      : await api.trip(entry.tripId, entry.version)
    error.value = ''
    info.value = ''
    selectSnapshot(selected)
    latestVersion.value = Math.max(latestVersion.value, recent.version)
    historyOpen.value = false
    nextTick(() => window.scrollTo({ top: 0, behavior: 'smooth' }))
  } catch (cause) {
    historyError.value = describe(cause)
  } finally {
    historyLoading.value = false
  }
}

async function openVersion(version: number) {
  const tripId = snapshot.value?.tripId
  if (!tripId || busy.value) return
  error.value = ''
  info.value = ''
  try {
    selectSnapshot(await api.trip(tripId, version), true)
  } catch (cause) {
    error.value = describe(cause)
  }
}

onMounted(async () => {
  const initialForm = requirements.value

  // 等请求返回时，用户可能已经开始填写另一份行程。
  function stillRestoring() {
    return !busy.value && !snapshot.value && !historyOpen.value && initialForm === requirements.value
  }

  api.destinations().then(({ destinations: list }) => {
    if (list.length) destinations.value = list
  }).catch(() => {
    // 保留本地推荐城市。
  })

  // 优先打开分享链接，其次恢复未完成的任务，最后才读上次浏览的行程。
  const params = new URLSearchParams(window.location.search)
  const linkedTrip = params.get('trip')
  if (linkedTrip) {
    try {
      const version = Number(params.get('version'))
      const recent = await api.trip(linkedTrip)
      const selected = Number.isInteger(version) && version > 0 && version !== recent.version
        ? await api.trip(linkedTrip, version)
        : recent
      if (!stillRestoring()) return
      selectSnapshot(selected)
      latestVersion.value = Math.max(latestVersion.value, recent.version)
      return
    } catch {
      // 链接失效，继续尝试本地记录。
    }
  }

  if (!stillRestoring()) return
  const task = readLocal<JobRef>(TASK_KEY)
  if (task) {
    busy.value = 'create'
    try {
      selectSnapshot(await waitForJob(task))
    } catch (cause) {
      error.value = describe(cause)
    } finally {
      busy.value = undefined
    }
    return
  }

  const activeTrip = readLocal<{ tripId: string; version: number }>(TRIP_KEY)
  if (!activeTrip) return
  try {
    const recent = await api.trip(activeTrip.tripId)
    const selected = recent.version === activeTrip.version
      ? recent
      : await api.trip(activeTrip.tripId, activeTrip.version)
    if (!stillRestoring()) return
    selectSnapshot(selected)
    latestVersion.value = recent.version
  } catch {
    // 行程已失效时留在首页。
  }
})
</script>

<template>
  <header class="masthead" :class="{ overlay: !isPlanView }">
    <div class="wrap masthead-inner">
      <button class="brand" type="button" aria-label="远行首页" :disabled="!!busy" @click="goHome()">
        <svg viewBox="0 0 52 44" aria-hidden="true">
          <circle cx="36" cy="9" r="6" fill="#ffb044" />
          <path fill="currentColor" d="M0 34 19 6a2.5 2.5 0 0 1 4 0l8 12-5 5-5-8L9 34zm16 0L31 17a2 2 0 0 1 3 0l17 17H40L32 24l-9 10zm-6 6 24-12-9 13z" />
        </svg>
        <strong>远行</strong><span>WAYFIND</span>
      </button>
      <nav class="masthead-nav" aria-label="主导航">
        <button
          type="button"
          :aria-current="!isPlanView && navTarget !== 'cities' ? 'page' : undefined"
          :disabled="!!busy"
          @click="goHome()"
        >行程规划</button>
        <button
          type="button"
          :aria-current="!isPlanView && navTarget === 'cities' ? 'location' : undefined"
          :disabled="!!busy"
          @click="goHome('cities')"
        >目的地灵感</button>
      </nav>
      <div class="masthead-actions">
        <button
          v-if="snapshot && !isPlanView"
          type="button"
          class="resume"
          :disabled="!!busy"
          @click="openPlan"
        >当前行程</button>
        <Soundscape v-if="!isPlanView" :scene="scene" />
        <button class="history-trigger" type="button" :disabled="!!busy" @click="showHistory"><Bookmark :size="16" />我的行程</button>
      </div>
    </div>
  </header>

  <main v-if="isPlanView && snapshot" class="wrap">
    <ItineraryView
      :snapshot="snapshot"
      :latest-version="latestVersion"
      :versions="versions"
      :stage="stage"
      :busy="busy === 'revise'"
      :saving="saving"
      :error="error"
      :info="info"
      @home="goHome('composer')"
      @revise="revise"
      @save="saveCurrent"
      @version="openVersion"
    />
  </main>

  <main v-else class="home">
    <LandscapeHero v-model="scene" :disabled="!!busy" @pick="chooseCity" />
    <TripComposer
      :model-value="requirements"
      :cities="destinations"
      :busy="busy === 'create'"
      tabindex="-1"
      :stage="stage"
      :error="error"
      @update:model-value="updateForm"
      @submit="submitPlan"
      @preview="showPreview"
    />
    <Inspiration :cities="destinations" :disabled="!!busy" @pick="chooseCity" @preview="showPreview" />
    <dialog
      ref="preview"
      class="preview-dialog"
      aria-label="目的地速览"
      @click.self="preview?.close()"
      @close="previewCity = ''"
    >
      <section v-if="previewCity">
        <header class="panel-header">
          <h2>目的地速览</h2>
          <button type="button" aria-label="关闭速览" @click="preview?.close()"><X :size="19" /></button>
        </header>
        <CityBrief :destination="previewCity" :start-date="requirements.startDate" :days="requirements.days" />
        <button class="btn btn-solid btn-block" type="button" @click="chooseCity(previewCity)">
          设为目的地 <ArrowRight :size="17" />
        </button>
      </section>
    </dialog>
  </main>

  <footer class="wrap foot">
    <span>远行　WAYFIND</span>
    <span>行程费用为估算，出发前请核对开放时间和票价</span>
  </footer>

  <HistoryDrawer
    :open="historyOpen"
    :loading="historyLoading"
    :error="historyError"
    :entries="history"
    @close="historyOpen = false"
    @retry="showHistory"
    @pick="openSaved"
  />
</template>
