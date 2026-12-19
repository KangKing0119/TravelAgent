
<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ArrowRight, ArrowUpRight, Baby, CalendarDays, Clock3, Coffee, Footprints, Landmark,
  MapPin, Minus, Mountain, Plus, SlidersHorizontal, UsersRound, Utensils, Wallet,
} from 'lucide-vue-next'
import type { Destination, Requirements } from '../api'
import { normalizeCityQuery } from '../format'
import CityPicker from './CityPicker.vue'
import DeparturePicker from './DeparturePicker.vue'
import BudgetPicker from './BudgetPicker.vue'

const props = defineProps<{
  modelValue: Requirements
  cities: Destination[]
  busy: boolean
  stage: string
  error: string
}>()
const emit = defineEmits<{
  'update:modelValue': [Requirements]
  submit: []
  preview: [string]
}>()

const defaults = [
  { name: '自然风光', icon: Mountain },
  { name: '文化历史', icon: Landmark },
  { name: '美食体验', icon: Utensils },
  { name: '亲子友好', icon: Baby },
  { name: '休闲慢游', icon: Coffee },
  { name: '少走路', icon: Footprints },
]

// 重新打开行程时，保留预设列表里没有的偏好。
const preferences = computed(() => [
  ...defaults,
  ...props.modelValue.preferences
    .filter(name => !defaults.some(p => p.name === name))
    .map(name => ({ name, icon: SlidersHorizontal })),
])

const counters = [
  { key: 'days', label: '旅行天数', icon: Clock3, unit: '天', id: 'trip-days', max: 14 },
  { key: 'travelers', label: '出行人数', icon: UsersRound, unit: '人', id: 'trip-people', max: 16 },
] as const

const city = computed(() => normalizeCityQuery(props.modelValue.destination))
const validation = ref('')

function patch(partial: Partial<Requirements>) {
  validation.value = ''
  emit('update:modelValue', { ...props.modelValue, ...partial })
}

function updateCounter(event: Event, counter: typeof counters[number]) {
  const input = event.target as HTMLInputElement
  const value = input.value
    ? Math.min(counter.max, Math.max(1, Math.round(Number(input.value))))
    : props.modelValue[counter.key]
  input.value = String(value)
  patch({ [counter.key]: value })
}

function togglePreference(name: string) {
  const chosen = props.modelValue.preferences
  patch({
    preferences: chosen.includes(name) ? chosen.filter(item => item !== name) : [...chosen, name],
  })
}

watch(city, () => {
  validation.value = ''
})

function submit() {
  if (props.busy) return

  if (!city.value) {
    validation.value = '请输入目的地城市，例如「大同」或「克拉玛依」。'
    document.getElementById('trip-city')?.focus()
  } else if (
    props.modelValue.startDate &&
    props.modelValue.startDate < new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date())
  ) {
    validation.value = '出发日期已过，请重新选择或清空日期。'
    document.getElementById('trip-start')?.focus()
  } else {
    emit('submit')
  }
}
</script>

<template>
  <form id="composer" class="wrap composer" aria-label="行程规划" novalidate @submit.prevent="submit">
    <div class="fields">
      <div class="field city">
        <div class="field-caption">
          <label for="trip-city"><MapPin />目的地</label>
          <button
            v-if="city" type="button" :disabled="busy" class="preview-link"
            :aria-label="city + '目的地速览'" @click="emit('preview', city)"
          >速览<ArrowUpRight :size="13" /></button>
        </div>
        <CityPicker :model-value="modelValue.destination" :cities="cities" :disabled="busy"
          @update:model-value="value => patch({ destination: value })" />
      </div>
      <div class="field date">
        <label for="trip-start"><CalendarDays />出发日期<small>可选</small></label>
        <DeparturePicker :model-value="modelValue.startDate" :days="modelValue.days" :disabled="busy"
          @update:model-value="startDate => patch({ startDate })" />
      </div>
      <div v-for="c in counters" :key="c.key" class="field" :class="c.key">
        <label :for="c.id"><component :is="c.icon" />{{ c.label }}</label>
        <div class="counter">
          <button type="button" :aria-label="'减少一' + c.unit" :disabled="busy || modelValue[c.key] <= 1"
            @click="patch({ [c.key]: modelValue[c.key] - 1 })">
            <Minus :size="15" />
          </button>
          <span>
            <input
              :id="c.id" type="number" inputmode="numeric"
              min="1" :max="c.max" :value="modelValue[c.key]" :disabled="busy"
              @focus="($event.target as HTMLInputElement).select()"
              @change="updateCounter($event, c)"
              @keydown.enter.prevent="($event.target as HTMLInputElement).blur()"
            />{{ c.unit }}
          </span>
          <button type="button" :aria-label="'增加一' + c.unit" :disabled="busy || modelValue[c.key] >= c.max"
            @click="patch({ [c.key]: modelValue[c.key] + 1 })">
            <Plus :size="15" />
          </button>
        </div>
      </div>
      <div class="field budget">
        <label for="trip-budget"><Wallet />总预算<small>元</small></label>
        <BudgetPicker :model-value="modelValue.budget" :travelers="modelValue.travelers" :days="modelValue.days"
          :disabled="busy" @update:model-value="budget => patch({ budget })" />
      </div>
    </div>
    <div class="composer-bottom">
      <div class="choices" role="group" aria-label="旅行偏好，可多选">
        <span class="pref-label"><SlidersHorizontal />旅行偏好</span>
        <button v-for="option in preferences" :key="option.name" class="pref" type="button"
          :aria-pressed="modelValue.preferences.includes(option.name)" :disabled="busy" @click="togglePreference(option.name)">
          <component :is="option.icon" :size="15" />{{ option.name }}
        </button>
      </div>
      <button class="plan-button" type="submit" :disabled="busy">
        <template v-if="busy"><span class="spinner"></span>正在规划</template>
        <template v-else>开始规划 <ArrowRight :size="21" /></template>
      </button>
    </div>
    <div v-if="busy" role="status" class="progress"><span></span>{{ stage }}</div>
    <p v-else-if="validation || error" class="notice notice-error" role="alert">{{ validation || error }}</p>
  </form>
</template>

<style scoped>
.composer {
  --field-size: 19px;
  --spacing: clamp(22px, 2.5vw, 38px);
  position: relative; z-index: 12; margin-top: calc(0px - var(--overlap)); scroll-margin-top: 110px;
  padding: 29px var(--spacing) 24px; border-radius: 20px; background: var(--surface);
  box-shadow: 0 14px 46px -14px #162e3624, 0 2px 8px #162e3608;
}
.fields { display: grid; grid-template-columns: 1.2fr 1.17fr 1fr 1fr .92fr; }
.field { min-width: 0; display: grid; gap: 9px; grid-template-columns: minmax(0, 1fr); }
.field:not(:first-child) { padding-left: var(--spacing); border-left: 1px solid var(--line); }
.field:not(:last-child) { padding-right: var(--spacing); }
.field-caption, .preview-link, label, .pref-label, .counter, .counter span, .composer-bottom, .choices, .pref {
  display: flex; align-items: center;
}
.field-caption, .counter, .composer-bottom { justify-content: space-between; }
.preview-link { color: var(--accent); font-size: 12px; }
.preview-link:hover { text-decoration: underline; }
label, .pref-label { color: var(--ink-2); gap: 8px; line-height: 20px; font-size: 14px; font-weight: 500; }
label svg, .pref-label svg { width: 18px; height: 18px; color: var(--accent); stroke-width: 1.9; }
label small { font-size: 12px; color: var(--ink-3); }
.counter { height: 32px; }
.counter span { gap: 4px; font-weight: 600; font-size: 16px; }
.counter button {
  display: grid; place-items: center; color: var(--ink); border: 1px solid #d4dbd9; width: 27px; height: 27px;
  border-radius: 50%; transition: background .18s, border-color .18s;
}
.counter button:not(:disabled):hover { border-color: var(--accent); background: var(--accent-wash); color: var(--accent); }
.counter input {
  appearance: textfield; width: 2.2ch; padding: 0; margin-left: -.45ch; background: none; border: none;
  font: 600 var(--field-size)/1.6 Arial, sans-serif; text-align: center;
}
input::-webkit-inner-spin-button, input::-webkit-outer-spin-button { appearance: none; margin: 0; }
.composer-bottom { border-top: 1px solid var(--line); margin-top: 24px; padding-top: 22px; gap: 20px; }
.choices { gap: clamp(6px, .7vw, 12px); flex-wrap: wrap; }
.pref-label { margin-right: 8px; }
.pref {
  border: 1px solid var(--line); border-radius: 40px; gap: 6px; padding: 0 clamp(11px, 1vw, 17px); min-height: 36px;
  font-size: 13px; font-weight: 500; color: var(--ink-2); transition: .2s var(--ease);
}
.pref:hover { border-color: var(--accent); color: var(--accent); }
.pref[aria-pressed="true"] { color: #056f64; background: var(--accent-wash); border-color: #98d4c7; }
.pref:active { transform: scale(.94); }
.plan-button {
  display: flex; justify-content: center; align-items: center; gap: 18px; padding-inline: 22px; min-height: 52px;
  flex: none; min-width: clamp(166px, 14vw, 206px); border-radius: 12px; color: #fff; background: #ec6229;
  font-size: 17px; font-weight: 600; letter-spacing: .05em; box-shadow: 0 5px 14px -5px #db5a2144;
  transition: background .25s, box-shadow .25s, transform .2s;
}
.plan-button svg { transition: transform .25s; }
.plan-button:not(:disabled):hover { background: #d95117; box-shadow: 0 6px 20px -6px #db5a2180; transform: translateY(-1px); }
.plan-button:hover svg { transform: translateX(5px); }
.plan-button:disabled { opacity: 1; background: var(--pine); }
.progress { margin-top: 14px; font-size: 13px; color: var(--accent); text-align: center; }
.progress span { display: block; height: 3px; overflow: hidden; background: var(--accent-wash); border-radius: 4px; margin-bottom: 8px; }
.progress span::after { content: ''; display: block; background: var(--accent); width: 32%; height: 100%; animation: travel 2s ease-in-out infinite alternate; }
@keyframes travel { to { transform: translateX(216%); } }
@media (max-width: 1150px) {
  .composer { --spacing: 21px; --field-size: 17px; }
  .pref { padding-inline: 9px; }
  .choices { gap: 6px; }
  .pref-label { margin-right: 2px; }
}
@media (max-width: 990px) {
  .composer { --spacing: 16px; --field-size: 16px; padding: 24px 20px 20px; }
  .pref-label { display: none; }
  .pref { font-size: 12px; padding-inline: 9px; gap: 4px; }
  .counter button { width: 25px; height: 25px; }
  .plan-button { min-width: 144px; min-height: 46px; gap: 12px; }
  .fields { grid-template-columns: 1.1fr 1.25fr 1fr 1fr .92fr; }
}
@media (max-width: 820px) {
  .composer { --spacing: 20px; }
  .fields { grid-template-columns: repeat(6, minmax(0,1fr)); row-gap: 22px; }
  .field { grid-column: span 2; }
  .city, .date { grid-column: span 3; }
  .field.days { padding-left: 0; border-left: none; }
  .field.date { padding-right: 0; }
  .composer-bottom { flex-direction: column; align-items: stretch; margin-top: 18px; padding-top: 18px; }
  .choices { justify-content: space-between; }
}
@media (max-width: 620px) {
  .composer { --spacing: 15px; border-radius: 16px; padding: 21px 19px 18px; }
  .fields { grid-template-columns: repeat(2, minmax(0, 1fr)); row-gap: 18px; }
  .field { grid-column: auto; gap: 5px; }
  .field.travelers { padding-right: 0; }
  .field.budget { grid-column: 1/-1; padding: 0; border-left: 0; grid-template-columns: 1fr 1fr; align-items: center; }
  label { font-size: 12px; gap: 6px; }
  label svg { width: 16px; height: 16px; }
  label small { font-size: 10px; }
  .counter button { width: 29px; height: 29px; }
  .composer-bottom { gap: 16px; margin-top: 12px; padding-top: 16px; }
  .choices { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .pref { padding: 0; justify-content: center; min-height: 34px; }
}
@media (max-width: 380px) {
  .composer { padding-inline: 12px; --spacing: 10px; --field-size: 14px; }
  .pref svg { display: none; }
  .field.date small { display: none; }
}
</style>
