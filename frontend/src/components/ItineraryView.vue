<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  AlertTriangle, ArrowLeft, ArrowUpRight, BedDouble, Bookmark, CalendarDays, Check, ChevronDown,
  Clock3, Coins, Download, ExternalLink, Footprints, Landmark, MapPin, Route, Send, PencilLine,
  UsersRound, Utensils,
} from 'lucide-vue-next'
import { api, type Category, type Snapshot, type Version } from '../api'
import { longDate, money, normalizeCityQuery, safeSourceUrl } from '../format'
import { covers, postcards } from '../scenery'
import CityBrief from './CityBrief.vue'

const props = defineProps<{
  snapshot: Snapshot
  latestVersion: number
  versions: Version[]
  stage: string
  busy: boolean
  saving: boolean
  error: string
  info: string
}>()
const emit = defineEmits<{
  home: []
  revise: [string]
  save: []
  version: [number]
}>()

const LABELS: Record<Category, string> = {
  attraction: '景点',
  food: '餐饮',
  hotel: '住宿',
  transport: '交通',
  free: '自由',
}
const ICONS = {
  attraction: Landmark,
  food: Utensils,
  hotel: BedDouble,
  transport: Route,
  free: Footprints,
}

const activeDay = ref(1)
const revision = ref('')
const exporting = ref(false)
const exportError = ref('')

const plan = computed(() => props.snapshot.plan)
const cover = computed(() =>
  [...postcards, ...covers].find(card => card.city === normalizeCityQuery(plan.value.destination))
)
const currentDay = computed(() =>
  plan.value.days.find(day => day.day === activeDay.value) ?? plan.value.days[0]
)

const isLatest = computed(() => props.snapshot.version >= props.latestVersion)
const versionOptions = computed(() => props.versions.length
  ? props.versions
  : Array.from({ length: props.latestVersion }, (_, index) => ({
      version: props.latestVersion - index,
      saved: false,
    }))
)

const sources = computed(() => new Map((plan.value.sources ?? []).map(source => [source.id, source])))
const budget = computed(() => props.snapshot.requirements.budget)
const estimate = computed(() => plan.value.totalCost)
const budgetUse = computed(() => {
  if (budget.value > 0) return Math.min(100, Math.max(0, estimate.value / budget.value * 100))
  return estimate.value > 0 ? 100 : 0
})
const costGroups = computed(() => {
  const totals = new Map<Category, number>()
  for (const day of plan.value.days) {
    for (const item of day.items) {
      totals.set(item.category, (totals.get(item.category) ?? 0) + item.cost)
    }
  }

  return (Object.keys(LABELS) as Category[])
    .filter(category => (totals.get(category) ?? 0) > 0)
    .map(category => ({ category, amount: totals.get(category) ?? 0 }))
})

const quickRevisions = computed(() => currentDay.value ? [
  `第 ${currentDay.value.day} 天少走路，保留原来的酒店`,
  `第 ${currentDay.value.day} 天下午换成室内活动`,
] : [])

watch(() => props.snapshot.tripId, () => {
  activeDay.value = 1
  revision.value = ''
  exportError.value = ''
})

watch(() => props.info, message => {
  if (message.startsWith('已更新')) revision.value = ''
})

watch(() => plan.value.days, days => {
  if (!days.some(day => day.day === activeDay.value)) {
    activeDay.value = days[0]?.day ?? 1
  }
})

function submitRevision() {
  const text = revision.value.trim()
  if (props.busy || !isLatest.value || !text) return
  emit('revise', text)
}

function changeVersion(event: Event) {
  const select = event.target as HTMLSelectElement
  const version = Number(select.value)
  // 加载失败时，下拉框仍应显示原版本。
  select.value = String(props.snapshot.version)
  emit('version', version)
}

async function download() {
  const { tripId, version } = props.snapshot
  exporting.value = true
  exportError.value = ''
  try {
    const response = await fetch(api.export(tripId, version))
    if (!response.ok || !response.headers.get('content-type')?.includes('application/pdf')) {
      throw new Error('无法导出当前版本，请稍后重试。')
    }

    const url = URL.createObjectURL(await response.blob())
    const link = document.createElement('a')
    link.href = url
    link.download = `${plan.value.destination}行程-第${version}版.pdf`
    document.body.append(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  } catch (cause) {
    exportError.value = cause instanceof Error ? cause.message : '无法导出当前版本。'
  } finally {
    exporting.value = false
  }
}
</script>

<template>
  <div class="workspace">
    <div class="ws-bar">
      <button class="btn btn-quiet" type="button" :disabled="busy" @click="emit('home')">
        <ArrowLeft :size="16" /> 重新规划
      </button>
      <div class="ws-bar-actions">
        <label v-if="versionOptions.length > 1" class="version-pick">
          <span class="sr-only">选择行程版本</span>
          <select :value="snapshot.version" :disabled="busy" @change="changeVersion">
            <option v-for="item in versionOptions" :key="item.version" :value="item.version">
              第 {{ item.version }} 版{{ item.saved ? ' · 已保存' : '' }}
            </option>
          </select>
          <ChevronDown :size="14" aria-hidden="true" />
        </label>
        <button class="btn btn-line" type="button" :disabled="exporting" @click="download">
          <Download :size="16" />{{ exporting ? '导出中' : '导出 PDF' }}
        </button>
        <button class="btn btn-ink" type="button" :disabled="snapshot.saved || saving || busy" @click="emit('save')">
          <component :is="snapshot.saved ? Check : Bookmark" :size="16" />
          {{ snapshot.saved ? '已保存' : saving ? '保存中' : '保存行程' }}
        </button>
      </div>
    </div>

    <p v-if="exportError" class="notice notice-error" role="alert">{{ exportError }}</p>

    <section class="ws-hero" aria-labelledby="trip-title">
      <img v-if="cover" class="trip-cover" :src="cover.image" alt="" :style="{ objectPosition: cover.focus }" />
      <svg v-else class="contours" aria-hidden="true" viewBox="0 0 700 360" preserveAspectRatio="xMaxYMid slice">
        <path v-for="n in 36" :key="n" :transform="'translate(' + (n * 8) + ' ' + (n * 6) + ')'"
          d="M20 325C14 238 193 331 192 176S400 88 401 -68S707 16 707 -259" />
      </svg>
      <div class="ws-hero-inner">
        <div class="ws-hero-top">
          <div>
            <span class="ws-city"><MapPin :size="14" aria-hidden="true" />{{ plan.destination }} · 第 {{ snapshot.version }} 版</span>
            <h1 id="trip-title" class="ws-title">{{ plan.title }}</h1>
            <p class="ws-summary">{{ plan.summary }}</p>
          </div>
          <div class="ws-meter">
            <div class="ws-meter-label">
              <span>预计 <strong>{{ money(estimate, plan.currency) }}</strong></span>
              <span>预算 {{ money(budget, plan.currency) }}</span>
            </div>
            <div class="ws-meter-track" role="meter" aria-label="预算使用比例" aria-valuemin="0" aria-valuemax="100"
              :aria-valuenow="Math.round(budgetUse)">
              <i :class="{ over: estimate > budget }" :style="{ width: `${budgetUse}%` }"></i>
            </div>
          </div>
        </div>
        <div class="ws-facts">
          <span class="ws-fact"><CalendarDays :size="14" />{{ plan.days.length }} 天</span>
          <span class="ws-fact"><UsersRound :size="14" />{{ snapshot.requirements.travelers }} 人</span>
          <span v-if="snapshot.requirements.startDate" class="ws-fact">
            {{ snapshot.requirements.startDate.slice(0, 4) }} 年 {{ longDate(snapshot.requirements.startDate) }} 出发
          </span>
          <span v-if="snapshot.requirements.preferences.length" class="ws-fact">
            {{ snapshot.requirements.preferences.join(' · ') }}
          </span>
        </div>
      </div>
    </section>

    <p v-if="info" class="notice notice-ok" role="status"><Check :size="16" />{{ info }}</p>
    <p v-if="error" class="notice notice-error" role="alert">{{ error }}</p>

    <div class="ws-body">
      <nav class="dayrail" aria-label="选择行程日期">
        <button v-for="day in plan.days" :key="day.day" class="dayrail-item" type="button"
          :aria-current="currentDay?.day === day.day" @click="activeDay = day.day">
          <strong>第 {{ day.day }} 天</strong>
          <time v-if="day.date" :datetime="day.date">{{ longDate(day.date) }}</time>
          <small>{{ day.title }}</small>
          <b>{{ money(day.subtotal, plan.currency) }}</b>
        </button>
      </nav>

      <section v-if="currentDay" class="day-panel" :aria-label="`第 ${currentDay.day} 天安排`">
        <header class="day-head">
          <div>
            <h2>{{ currentDay.title }}</h2>
            <p>
              <MapPin :size="13" aria-hidden="true" />{{ currentDay.area }}
              <template v-if="currentDay.date"> · {{ longDate(currentDay.date) }}</template>
            </p>
          </div>
          <div class="amount">
            <span>当日估算</span>
            <strong>{{ money(currentDay.subtotal, plan.currency) }}</strong>
          </div>
        </header>

        <ol class="timeline">
          <li v-for="(item, index) in currentDay.items" :key="`${item.time}-${index}`" class="slot">
            <span class="slot-time num">{{ item.time }}</span>
            <span class="slot-dot" :data-kind="item.category" aria-hidden="true">
              <component :is="ICONS[item.category] || MapPin" :size="15" :stroke-width="1.8" />
            </span>
            <div class="slot-body">
              <div class="slot-head">
                <h3>{{ item.title }}</h3>
                <span class="tag">{{ LABELS[item.category] || item.category }}</span>
                <span v-if="item.indoor" class="tag tag-indoor">室内</span>
              </div>
              <p v-if="item.description" class="slot-desc">{{ item.description }}</p>
              <div class="slot-meta">
                <span v-if="item.location"><MapPin :size="12" />{{ item.location }}</span>
                <span v-if="item.durationMinutes > 0"><Clock3 :size="12" />{{ item.durationMinutes }} 分钟</span>
                <span v-if="item.cost > 0"><Coins :size="12" />约 {{ money(item.cost, plan.currency) }}</span>
              </div>
              <details v-if="item.sourceIds?.some(id => sources.has(id))" class="slot-src">
                <summary>攻略来源</summary>
                <template v-for="sourceId in item.sourceIds" :key="sourceId">
                  <a v-if="safeSourceUrl(sources.get(sourceId)?.url)" :href="safeSourceUrl(sources.get(sourceId)?.url)"
                    target="_blank" rel="noopener noreferrer">
                    {{ sources.get(sourceId)?.title }} <ExternalLink :size="11" />
                  </a>
                  <span v-else-if="sources.has(sourceId)">{{ sources.get(sourceId)?.title }}</span>
                </template>
              </details>
            </div>
          </li>
        </ol>
      </section>

      <aside class="aside" aria-label="调整与费用">
        <section class="card">
          <div class="card-head">
            <PencilLine :size="17" />
            <h2>调整行程</h2>
          </div>
          <template v-if="isLatest">
            <p class="card-copy">告诉我想改哪一天、哪一段，或哪些安排要保留。</p>
            <div class="chips" style="margin-top: 10px">
              <button v-for="suggestion in quickRevisions" :key="suggestion" class="chip" type="button"
                :disabled="busy" @click="revision = suggestion">
                {{ suggestion }} <ArrowUpRight :size="12" />
              </button>
            </div>
            <form class="revision-form" @submit.prevent="submitRevision">
              <label class="sr-only" for="revision-text">描述想要的修改</label>
              <textarea id="revision-text" v-model="revision" rows="3" maxlength="1000" :disabled="busy"
                placeholder="第二天节奏松一点，保留原来的酒店"
                @keydown.ctrl.enter.prevent="submitRevision"></textarea>
              <button class="btn btn-solid btn-block" type="submit" :disabled="busy || !revision.trim()">
                <Send :size="15" />发送修改
              </button>
            </form>
            <p v-if="busy" class="notice notice-busy" role="status"><span class="spinner"></span>{{ stage }}</p>
          </template>
          <template v-else>
            <p class="card-copy">正在查看历史版本，打开最新行程后才能继续修改。</p>
            <button class="btn btn-ink btn-block" type="button" style="margin-top: 12px"
              @click="emit('version', latestVersion)">打开最新版本</button>
          </template>
          <ul v-if="plan.changes?.length" class="notes" style="margin-top: 12px">
            <li v-for="change in plan.changes" :key="change"><Check :size="13" style="color: var(--ok)" />{{ change }}</li>
          </ul>
        </section>

        <section class="card">
          <div class="card-head">
            <Coins :size="17" />
            <h2>费用估算</h2>
          </div>
          <div class="budget-total">
            <strong>{{ money(estimate, plan.currency) }}</strong>
            <span>预算 {{ money(budget, plan.currency) }}</span>
          </div>
          <div class="budget-track" role="meter" aria-label="预算使用比例" aria-valuemin="0" aria-valuemax="100"
            :aria-valuenow="Math.round(budgetUse)">
            <i :class="{ over: estimate > budget }" :style="{ width: `${budgetUse}%` }"></i>
          </div>
          <dl v-if="costGroups.length" class="budget-rows">
            <div v-for="group in costGroups" :key="group.category">
              <dt>{{ LABELS[group.category] }}</dt>
              <dd><b>{{ money(group.amount, plan.currency) }}</b></dd>
            </div>
          </dl>
        </section>

        <section class="card">
          <div class="card-head">
            <MapPin :size="17" />
            <h2>目的地速览</h2>
          </div>
          <CityBrief :destination="plan.destination" :start-date="snapshot.requirements.startDate"
            :days="plan.days.length" :plan="plan" :active-day="currentDay?.day" />
        </section>

        <section v-if="plan.warnings?.length" class="card">
          <div class="card-head">
            <AlertTriangle :size="17" />
            <h2>出发前确认</h2>
          </div>
          <ul class="notes">
            <li v-for="warning in plan.warnings" :key="warning"><AlertTriangle :size="12" />{{ warning }}</li>
          </ul>
        </section>

        <details v-if="plan.sources?.length" class="card">
          <summary class="card-head" style="cursor: pointer; margin-bottom: 0">
            <ExternalLink :size="16" />
            <h2>行程参考资料</h2>
            <ChevronDown :size="15" style="margin-left: auto; color: var(--ink-3)" />
          </summary>
          <ul class="source-list">
            <li v-for="source in plan.sources" :key="source.id">
              <a v-if="safeSourceUrl(source.url)" :href="safeSourceUrl(source.url)" target="_blank" rel="noopener noreferrer">
                {{ source.title }} <ExternalLink :size="11" />
              </a>
              <span v-else>{{ source.title }}</span>
              <small v-if="source.updatedAt"> · {{ source.updatedAt }}</small>
            </li>
          </ul>
        </details>
      </aside>
    </div>
  </div>
</template>
