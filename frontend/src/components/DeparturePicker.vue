<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { ChevronDown, ChevronLeft, ChevronRight } from 'lucide-vue-next'
import { dayAfter, longDate } from '../format'

const props = defineProps<{
  modelValue?: string
  days: number
  disabled: boolean
}>()
const emit = defineEmits<{ 'update:modelValue': [string | undefined] }>()

const weekdays = ['一', '二', '三', '四', '五', '六', '日']
const chinaDate = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' })
const today = ref(chinaDate.format(new Date()))

const open = ref(false)
const cursor = ref(today.value)
const hovered = ref('')

const root = ref<HTMLElement>()
const trigger = ref<HTMLButtonElement>()
const panel = ref<HTMLElement>()
const left = ref(0)
const above = ref(false)

const month = computed(() => cursor.value.slice(0, 7))
const first = computed(() => month.value + '-01')
const cells = computed(() => {
  const monday = dayAfter(first.value, -column(first.value))
  return Array.from({ length: 42 }, (_, index) => dayAfter(monday, index))
})

const start = computed(() => hovered.value || cursor.value)
const end = computed(() => dayAfter(start.value, props.days - 1))
const dateLabel = computed(() => {
  if (!props.modelValue) return '选择日期'
  if (props.modelValue.slice(0, 4) !== today.value.slice(0, 4)) {
    return props.modelValue.replaceAll('-', '/')
  }
  return longDate(props.modelValue)
})

function column(iso: string) {
  return (new Date(iso).getUTCDay() + 6) % 7
}

function rangeLabel(iso: string) {
  const [year, month, day] = iso.split('-')
  const prefix = start.value.slice(0, 4) === end.value.slice(0, 4) ? '' : year + '年'
  return `${prefix}${Number(month)}月${Number(day)}日`
}

function placePanel() {
  if (!root.value || !panel.value) return
  const rect = root.value.getBoundingClientRect()
  const { offsetWidth: width, offsetHeight: height } = panel.value
  const x = Math.max(10, Math.min(rect.left - 16, document.documentElement.clientWidth - width - 10))
  left.value = x - rect.left
  above.value = window.innerHeight - rect.bottom < height + 24 && rect.top >= height + 24
}

function focusDay() {
  nextTick(() =>
    panel.value?.querySelector<HTMLButtonElement>('[tabindex="0"]')?.focus({ preventScroll: true })
  )
}

function show() {
  if (props.disabled || open.value) return
  today.value = chinaDate.format(new Date())
  cursor.value = props.modelValue && props.modelValue >= today.value ? props.modelValue : today.value
  hovered.value = ''
  open.value = true
  focusDay()
}

function close() {
  open.value = false
  trigger.value?.focus({ preventScroll: true })
}

function choose(value?: string) {
  if (props.disabled) return
  today.value = chinaDate.format(new Date())
  if (value && value < today.value) return move(today.value)
  emit('update:modelValue', value)
  close()
}

function move(iso: string) {
  hovered.value = ''
  cursor.value = iso < today.value ? today.value : iso
  focusDay()
}

function changeMonth(delta: number) {
  const [year, month, day] = cursor.value.split('-').map(Number)
  // 最多取目标月的最后一天，避免从 1 月 31 日直接跳到 3 月。
  const last = new Date(Date.UTC(year, month + delta, 0)).getUTCDate()
  move(new Date(Date.UTC(year, month - 1 + delta, Math.min(day, last))).toISOString().slice(0, 10))
}

function navigate(event: KeyboardEvent) {
  const offsets: Record<string, number> = {
    ArrowLeft: -1,
    ArrowRight: 1,
    ArrowUp: -7,
    ArrowDown: 7,
    Home: -column(cursor.value),
    End: 6 - column(cursor.value),
  }

  if (event.key === 'PageUp' || event.key === 'PageDown') {
    changeMonth(event.key === 'PageUp' ? -1 : 1)
  } else if (event.key in offsets) {
    move(dayAfter(cursor.value, offsets[event.key]))
  } else {
    return
  }
  event.preventDefault()
}

watch(() => props.disabled, disabled => {
  if (disabled) open.value = false
})

watch(open, (visible, _, onCleanup) => {
  if (!visible) return

  function dismiss(event: Event) {
    if (!root.value?.contains(event.target as Node)) open.value = false
  }

  placePanel()
  nextTick(() => panel.value?.scrollIntoView({ block: 'nearest', inline: 'nearest' }))
  document.addEventListener('pointerdown', dismiss)
  document.addEventListener('focusin', dismiss)
  window.addEventListener('resize', placePanel)
  onCleanup(() => {
    document.removeEventListener('pointerdown', dismiss)
    document.removeEventListener('focusin', dismiss)
    window.removeEventListener('resize', placePanel)
  })
}, { flush: 'post' })
</script>

<template>
  <div ref="root" class="departure" @keydown.esc="open && close()">
    <button id="trip-start" ref="trigger" class="date-trigger" type="button"
      aria-haspopup="dialog" :aria-expanded="open" :aria-controls="open ? 'departure-calendar' : undefined"
      :disabled="disabled" @click="open ? close() : show()" @keydown.down.prevent="show">
      <span>{{ dateLabel }}</span>
      <ChevronDown :size="15" aria-hidden="true" />
    </button>
    <div v-if="open" id="departure-calendar" ref="panel" class="calendar" role="dialog"
      aria-label="选择出发日期" :class="{ above }" :style="{ left: left + 'px' }">
      <div class="month-nav">
        <button type="button" aria-label="上个月" :disabled="first <= today" @click="changeMonth(-1)">
          <ChevronLeft :size="17" />
        </button>
        <strong aria-live="polite">{{ month.slice(0, 4) }} 年 {{ Number(month.slice(5)) }} 月</strong>
        <button type="button" aria-label="下个月" @click="changeMonth(1)">
          <ChevronRight :size="17" />
        </button>
      </div>
      <div class="week" aria-hidden="true">
        <span v-for="day in weekdays" :key="day">{{ day }}</span>
      </div>
      <div class="dates" @keydown="navigate" @pointerleave="hovered = ''">
        <button
          v-for="iso in cells" :key="iso" type="button"
          :disabled="iso < today" :tabindex="iso === cursor ? 0 : -1"
          :aria-label="iso.slice(0, 4) + '年' + longDate(iso)"
          :aria-current="iso === today ? 'date' : undefined"
          :aria-pressed="iso === modelValue"
          :class="{ outside: !iso.startsWith(month), range: iso >= start && iso <= end, start: iso === start, end: iso === end }"
          @pointerenter="hovered = iso >= today ? iso : ''"
          @click="choose(iso)"
        >
          <span>{{ Number(iso.slice(-2)) }}</span>
        </button>
      </div>
      <div class="preview" aria-live="polite">
        {{ rangeLabel(start) }}<template v-if="end !== start"> – {{ rangeLabel(end) }}</template> · {{ days }} 天
      </div>
      <div class="actions">
        <button type="button" @click="choose()">清空日期</button>
        <button type="button" @click="move(today)">回到今天</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.departure { position: relative; min-width: 0; }
.date-trigger {
  display: flex; align-items: center; justify-content: space-between; gap: 3px;
  width: 100%; height: 32px; padding: 0; border: 0; background: transparent;
  color: var(--ink); font-size: var(--field-size); font-weight: 600; white-space: nowrap;
}
.date-trigger svg { color: var(--ink-3); transition: transform .18s ease; }
.date-trigger[aria-expanded="true"] svg { color: var(--accent); transform: rotate(180deg); }
.calendar {
  position: absolute; top: calc(100% + 14px); z-index: 35;
  width: min(314px, 100vw - 20px); max-height: calc(100dvh - 24px); overflow-y: auto;
  padding: 12px 15px 8px; border: 1px solid var(--line); border-radius: 15px;
  background: var(--surface); box-shadow: 0 12px 38px rgb(20 50 45 / 14%);
  color: var(--ink); font-size: 13px; font-weight: 500; font-variant-numeric: tabular-nums;
  scroll-margin-block: 10px;
}
.calendar.above { top: auto; bottom: calc(100% + 14px); }
.month-nav, .actions { display: flex; align-items: center; justify-content: space-between; }
.month-nav strong { font-size: 15px; }
.month-nav button, .actions button { display: grid; place-items: center; min-width: 34px; min-height: 34px; border-radius: 8px; }
.month-nav button:hover:not(:disabled), .actions button:hover { background: var(--accent-wash); color: var(--accent); }
.week, .dates { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); text-align: center; }
.week { margin: 8px 0 5px; color: var(--ink-3); font-size: 12px; }
.dates { row-gap: 2px; }
.dates button { position: relative; display: grid; place-items: center; height: 34px; }
.dates .outside { color: var(--ink-3); }
.dates button:disabled { opacity: .32; }
.dates button:focus-visible { z-index: 1; outline-offset: -1px; }
.dates .range { background: var(--accent-wash); color: var(--pine); }
.dates .start { border-radius: 18px 0 0 18px; }
.dates .end { border-top-right-radius: 18px; border-bottom-right-radius: 18px; }
.dates span { display: grid; place-items: center; width: 32px; height: 32px; border-radius: 50%; }
.dates [aria-current="date"] span::after {
  position: absolute; bottom: 3px; content: ''; width: 3px; height: 3px; border-radius: 50%; background: currentColor;
}
.dates .start span { background: var(--accent); color: #fff; font-weight: 700; }
.preview { margin: 10px 0 4px; padding: 7px 0; border-block: 1px solid var(--line); text-align: center; color: var(--accent); font-size: 12px; }
.actions button { padding: 0 6px; color: var(--ink-2); }
.actions button:last-child { color: var(--accent); font-weight: 600; }
</style>
