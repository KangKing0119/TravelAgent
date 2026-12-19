<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import {
  ArrowUp, ArrowUpRight, Cloud, CloudRain, CloudSun, Landmark, MapPinned, RefreshCw, Snowflake, Sun, Thermometer,
} from 'lucide-vue-next'
import { api, type DestinationContext, type ForecastDay, type Plan } from '../api'
import { longDate, normalizeCityQuery, safeSourceUrl, shortDate } from '../format'

const props = withDefaults(defineProps<{
  destination: string
  startDate?: string | null
  days?: number
  plan?: Plan | null
  activeDay?: number
}>(), { startDate: null, days: 3, plan: null, activeDay: undefined })

const tabs = [
  { id: 'attractions', label: '景点', icon: Landmark },
  { id: 'weather', label: '天气', icon: CloudSun },
  { id: 'map', label: '地图', icon: MapPinned },
] as const

const uid = useId()
const selected = ref<typeof tabs[number]['id']>('attractions')
const focusedStop = ref<number>()
const stopList = ref<HTMLElement>()

const context = ref<DestinationContext>()
const loading = ref(false)
const failure = ref('')
const retry = ref(0)

const city = computed(() => normalizeCityQuery(props.destination))
const dayCount = computed(() => {
  const value = props.days ?? 3
  return Number.isInteger(value) && value >= 1 && value <= 14 ? value : 3
})
const attractions = computed(() => context.value?.attractions ?? [])
const cityMap = computed(() => safeSourceUrl(context.value?.mapUrl) ?? searchUrl('旅游景点'))
const weather = computed(() => context.value?.weather)

const dayMap = computed(() =>
  selected.value === 'map' && !!props.plan && normalizeCityQuery(props.plan.destination) === city.value
)
const planDay = computed(() => props.plan?.days.find(day => day.day === (props.activeDay ?? 1)))
const stops = computed(() => {
  if (!dayMap.value) {
    return attractions.value.map(place => ({
      name: place.name,
      note: [place.address || place.area, place.indoor && '室内'].filter(Boolean).join(' · '),
      place,
    }))
  }

  // 缺少景点资料时，仍可用行程中的名称搜索。
  return (planDay.value?.items ?? [])
    .filter(item => item.category === 'attraction')
    .map(item => {
      const place = attractions.value.find(entry => entry.id === item.placeId || entry.name === item.title)
      return {
        name: item.title,
        note: [item.time, place?.address || item.location].filter(Boolean).join(' · '),
        place,
      }
    })
})

const markers = computed(() => {
  if (selected.value !== 'map') return []

  const points = stops.value.flatMap(({ place }, index) => {
    const { longitude: lon, latitude: lat } = place ?? {}
    if (typeof lon !== 'number' || typeof lat !== 'number' || Math.abs(lon) > 180 || Math.abs(lat) > 90) {
      return []
    }
    return [{ index, lon, lat }]
  })
  if (points.length < 2) return []

  // 用中心纬度估算东西向距离。画布宽高比为 2:1，纵向跨度要乘 2。
  const lon = points.map(point => point.lon)
  const lat = points.map(point => point.lat)
  const centerX = (Math.min(...lon) + Math.max(...lon)) / 2
  const centerY = (Math.min(...lat) + Math.max(...lat)) / 2
  const correction = Math.cos(centerY * Math.PI / 180)
  const span = Math.max((Math.max(...lon) - centerX) * correction, (Math.max(...lat) - centerY) * 2)
  if (!span) return []

  const dots = points.map(point => ({
    index: point.index,
    x: 100 + (point.lon - centerX) * correction * 78 / span,
    y: 50 - (point.lat - centerY) * 78 / span,
  }))

  // 编号重叠时只移动编号，引线仍指向景点坐标。
  type Point = { x: number; y: number }
  const distance = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y)
  const occupied: Point[] = [...dots]
  const slots = Array.from({ length: 32 }, (_, i) => ({
    x: 14 + i % 8 * 24,
    y: 14 + Math.floor(i / 8) * 24,
  }))

  return dots.map(dot => {
    let label: Point = dot
    if (dots.some(other => other !== dot && distance(dot, other) < 23)) {
      label = slots
        .filter(slot => occupied.every(p => distance(p, slot) >= 23))
        .sort((a, b) => distance(a, dot) - distance(b, dot))[0] ?? dot
      occupied.push(label)
    }
    return { ...dot, label, shifted: label !== dot }
  })
})

function locateStop(index: number) {
  focusedStop.value = index
  const list = stopList.value
  const row = list?.children[index] as HTMLElement | undefined
  if (!list || !row) return
  list.scrollTop = row.offsetTop - (list.clientHeight - row.offsetHeight) / 2
}

function stepTab(index: number) {
  selected.value = tabs[(index + tabs.length) % tabs.length].id
  document.getElementById(`${uid}-${selected.value}`)?.focus()
}

watch([city, () => props.startDate, dayCount, retry], ([name, , days], _, onCleanup) => {
  context.value = undefined
  failure.value = ''
  loading.value = Boolean(name)
  if (!name) return

  const controller = new AbortController()
  const timer = window.setTimeout(async () => {
    try {
      const result = await api.destinationContext(name, days, props.startDate || undefined, controller.signal)
      if (!controller.signal.aborted) context.value = result
    } catch (error) {
      if (!controller.signal.aborted) {
        failure.value = error instanceof Error ? error.message : '暂时无法加载城市资料，请稍后重试。'
      }
    } finally {
      if (!controller.signal.aborted) loading.value = false
    }
  }, 160)

  onCleanup(() => {
    window.clearTimeout(timer)
    controller.abort()
  })
}, { immediate: true })

watch(city, () => {
  selected.value = 'attractions'
})

watch([selected, planDay, city], () => {
  focusedStop.value = undefined
  if (stopList.value) stopList.value.scrollTop = 0
})

function searchUrl(keyword: string) {
  const query = new URLSearchParams({ keyword, city: city.value, view: 'map', src: 'TravelAgent' })
  return `https://uri.amap.com/search?${query}`
}

function weatherIcon(condition: string) {
  if (!condition) return Thermometer
  if (/雪|冰/.test(condition)) return Snowflake
  if (/雨/.test(condition)) return CloudRain
  if (/阴|雾|霾|沙/.test(condition)) return Cloud
  return condition === '晴' ? Sun : CloudSun
}

function conditionText(day: ForecastDay) {
  if (day.dayCondition === day.nightCondition) return day.dayCondition || '暂无描述'
  return [
    day.dayCondition && `白天 ${day.dayCondition}`,
    day.nightCondition && `夜间 ${day.nightCondition}`,
  ].filter(Boolean).join(' · ')
}
</script>

<template>
  <div class="brief">
    <div class="brief-head">
      <h3>{{ context?.destination || city || '目的地' }}</h3>
      <a v-if="city" class="text-link" :href="cityMap" target="_blank" rel="noopener noreferrer">
        高德地图 <ArrowUpRight :size="14" aria-hidden="true" />
      </a>
    </div>

    <div class="brief-tabs" role="tablist" aria-label="目的地信息">
      <button
        v-for="(tab, index) in tabs" :id="`${uid}-${tab.id}`" :key="tab.id"
        class="brief-tab" type="button" role="tab"
        :aria-selected="selected === tab.id" :aria-controls="`${uid}-panel`"
        :tabindex="selected === tab.id ? 0 : -1"
        @click="selected = tab.id"
        @keydown.left.prevent="stepTab(index - 1)"
        @keydown.right.prevent="stepTab(index + 1)"
      >
        <component :is="tab.icon" :size="15" aria-hidden="true" />{{ tab.label }}
      </button>
    </div>

    <div :id="`${uid}-panel`" role="tabpanel" :aria-labelledby="`${uid}-${selected}`" tabindex="0"
      class="brief-body" :class="{ 'with-chart': markers.length }">
      <p v-if="!city" class="brief-empty">请输入目的地城市。</p>
      <div v-else-if="loading && !dayMap" class="brief-empty" role="status">
        <span>正在查询{{ city }}的景点和天气…</span>
        <span class="skeleton"></span><span class="skeleton"></span>
      </div>

      <template v-else-if="selected === 'weather' && !failure">
        <template v-if="weather?.days.length">
          <p v-if="!startDate" class="caption">尚未选择出发日期，以下为近期预报。</p>
          <div v-for="day in weather.days" :key="day.date" class="forecast-row">
            <component :is="weatherIcon(day.dayCondition || day.nightCondition)" class="forecast-icon" :size="19" aria-hidden="true" />
            <div>
              <time :datetime="day.date">{{ longDate(day.date) }}</time>
              <small>{{ conditionText(day) }}</small>
            </div>
            <b v-if="day.low != null || day.high != null">
              <span v-if="day.high != null">昼 {{ day.high }}°</span>
              <span v-if="day.low != null">夜 {{ day.low }}°</span>
            </b>
          </div>
          <p v-if="weather.message" class="caption">{{ weather.message }}</p>
          <p v-if="weather.source || weather.reportTime" class="caption">
            {{ weather.source === 'amap' ? '高德天气' : '' }}
            <span v-if="weather.reportTime">{{ weather.reportTime.replace('T', ' ').slice(0, 16) }} 发布</span>
          </p>
        </template>
        <p v-else-if="weather?.status === 'out_of_range'" class="brief-empty">
          出行日期超出预报范围，仅可查看从今天起 4 天内的预报。
        </p>
        <div v-else class="brief-empty">
          <span>{{ weather?.message || '暂未获取天气预报。' }}</span>
          <button class="text-link" type="button" @click="retry++"><RefreshCw :size="13" />重试</button>
        </div>
      </template>

      <p v-else-if="dayMap && !stops.length" class="brief-empty">
        第 {{ activeDay ?? 1 }} 天没有安排景点。
      </p>
      <div v-else-if="!stops.length" class="brief-empty">
        <span>{{ failure || '暂未找到景点，可在高德地图继续搜索。' }}</span>
        <button class="text-link" type="button" @click="retry++"><RefreshCw :size="13" />重试</button>
      </div>

      <template v-else>
        <p v-if="selected === 'map'" class="caption">
          <template v-if="dayMap && planDay">第 {{ planDay.day }} 天{{ planDay.date ? ` · ${shortDate(planDay.date)}` : '' }}　</template>
          <template v-if="markers.length">
            景点相对方位<template v-if="markers.length < stops.length">（{{ markers.length }}/{{ stops.length }}）</template> · 非导航路线
          </template>
          <template v-else-if="loading">正在查询地点位置…</template>
          <template v-else>点击地点在高德地图查看</template>
          <button v-if="failure" class="text-link" type="button" @click="retry++">重试</button>
        </p>
        <div v-if="markers.length" class="chart" role="group" aria-label="已获取坐标的景点方位，选择编号定位到列表">
          <span class="north"><ArrowUp :size="12" />北</span>
          <div class="plot">
            <svg viewBox="0 0 200 100" class="leaders" aria-hidden="true">
              <template v-for="marker in markers" :key="marker.index">
                <g v-if="marker.shifted">
                  <line :x1="marker.x" :y1="marker.y" :x2="marker.label.x" :y2="marker.label.y" />
                  <circle :cx="marker.x" :cy="marker.y" r="1.4" />
                </g>
              </template>
            </svg>
            <button
              v-for="marker in markers" :key="marker.index" type="button" class="pin"
              :style="{ left: `${marker.label.x / 2}%`, top: `${marker.label.y}%` }"
              :aria-pressed="focusedStop === marker.index"
              :aria-label="`定位到${stops[marker.index].name}`"
              :title="stops[marker.index].name"
              @focus="locateStop(marker.index)"
              @mouseenter="locateStop(marker.index)"
              @click="locateStop(marker.index)"
            >
              {{ marker.index + 1 }}
            </button>
          </div>
        </div>
        <ul ref="stopList" class="brief-list">
          <li v-for="(stop, index) in stops" :key="`${stop.name}-${index}`" class="brief-item"
            :class="{ active: markers.length && focusedStop === index }" @mouseenter="focusedStop = index">
            <strong>
              <span v-if="selected === 'map'" class="num">{{ index + 1 }}</span>
              {{ stop.name }}
            </strong>
            <small v-if="stop.note">{{ stop.note }}</small>
            <a :href="safeSourceUrl(stop.place?.mapUrl) ?? searchUrl(stop.name)" target="_blank"
              rel="noopener noreferrer" :aria-label="`在高德地图查看${stop.name}`" @focus="focusedStop = index">
              <ArrowUpRight :size="16" aria-hidden="true" />
            </a>
          </li>
        </ul>
      </template>
    </div>
  </div>
</template>

<style scoped>
.brief { overflow-wrap: anywhere; }
.text-link { width: fit-content; white-space: nowrap; }
.brief-tab { display: inline-flex; align-items: center; justify-content: center; gap: 5px; flex: 1; padding-inline: 0; }
.brief-empty .skeleton { width: 76%; height: 11px; margin-top: 5px; }
.brief-empty .skeleton:last-child { width: 52%; }
.caption { font-size: 12px; color: var(--ink-3); margin: 5px 0; }
.caption .text-link, .caption span { margin-left: 6px; }
.forecast-row b { display: grid; font-size: 12px; text-align: right; }
.forecast-row small { display: block; }
.brief-item { position: relative; padding-inline: 5px; }
.brief-item a::before { content: ''; position: absolute; inset: 0; }
.brief-item:is(:hover, :focus-within, .active) :is(strong, a), .num { color: var(--accent); }
.num { display: inline-block; min-width: 16px; }
.with-chart { display: flex; flex-direction: column; max-height: max(270px, min(360px, 54dvh)); }
.with-chart .brief-list { position: relative; overflow: auto; }
.chart {
  flex-shrink: 0;
  position: relative;
  border-radius: 10px;
  background-color: var(--accent-wash);
  background-image: linear-gradient(#087c7010 1px, transparent 1px), linear-gradient(90deg, #087c7010 1px, transparent 1px);
  background-size: 20px 20px;
  background-position: center;
}
.north {
  position: absolute;
  top: 8px;
  right: 6px;
  display: grid;
  justify-items: center;
  color: var(--pine);
  font-size: 10px;
}
.plot { position: relative; width: min(100%, 300px); margin-inline: auto; aspect-ratio: 2; }
.leaders { position: absolute; inset: 0; width: 100%; fill: var(--accent); stroke: var(--accent); stroke-width: .7; }
.pin {
  position: absolute;
  translate: -50% -50%;
  width: 23px;
  height: 23px;
  border-radius: 50%;
  background: var(--surface);
  border: 1px solid var(--accent);
  color: var(--accent);
  font-size: 12px;
  font-weight: 700;
  box-shadow: 0 2px 5px #012d2817;
  transition: transform .18s var(--ease), box-shadow .18s var(--ease);
}
.pin[aria-pressed='true'] {
  z-index: 1;
  background: var(--accent);
  color: white;
  transform: scale(1.13);
  box-shadow: 0 0 0 4px #087c7022;
}
</style>
