<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { ChevronDown, CornerDownLeft, X } from 'lucide-vue-next'
import type { Destination } from '../api'
import { resolveCity, searchCities } from '../citySearch'

const props = defineProps<{
  modelValue: string
  cities: Destination[]
  disabled?: boolean
}>()
const emit = defineEmits<{ 'update:modelValue': [string] }>()

const input = ref<HTMLInputElement>()
const list = ref<HTMLElement>()
const open = ref(false)
const above = ref(false)
const listHeight = ref(252)
const query = ref(props.modelValue)
const highlighted = ref('')
let original = ''

function openMenu() {
  if (props.disabled || open.value) return
  original = props.modelValue
  highlighted.value = ''
  open.value = true
}

// 输入法还在选词时，v-model 不会把拼音写进表单。
const draft = computed({
  get: () => query.value,
  set(value: string) {
    openMenu()
    query.value = value
    highlighted.value = ''
    if (list.value) list.value.scrollTop = 0
    emit('update:modelValue', resolveCity(value))
  },
})

const destination = computed(() => resolveCity(query.value))
const options = computed(() => {
  const matches = searchCities(query.value, props.cities).slice(0, 16)
  const name = destination.value
  if (name && !matches.some(city => city.name === name)) {
    return [{ name, province: '', custom: true }, ...matches]
  }
  return matches
})
const active = computed(() =>
  options.value.findIndex(city => city.name === (highlighted.value || destination.value))
)

watch(() => props.modelValue, value => {
  if (!open.value) query.value = value
})

watch(() => props.disabled, value => {
  if (value) open.value = false
})

watch(open, (visible, _, onCleanup) => {
  if (!visible) return

  const viewport = window.visualViewport

  function placeMenu() {
    const rect = input.value?.getBoundingClientRect()
    if (!rect) return

    const top = rect.top - (viewport?.offsetTop ?? 0)
    const bottom = (viewport?.height ?? window.innerHeight) - top - rect.height
    above.value = bottom < 330 && top > bottom
    listHeight.value = Math.max(84, Math.min(252, (above.value ? top : bottom) - 84))
  }

  placeMenu()
  viewport?.addEventListener('resize', placeMenu)
  onCleanup(() => viewport?.removeEventListener('resize', placeMenu))
})

function finish(name = destination.value) {
  if (!open.value) return
  open.value = false
  query.value = name
  if (name !== props.modelValue) emit('update:modelValue', name)
}

function onKeydown(event: KeyboardEvent) {
  if (event.isComposing || event.keyCode === 229) return

  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    openMenu()
    const count = options.value.length
    if (!count) return

    const step = event.key === 'ArrowDown' ? 1 : -1
    const from = active.value < 0 && step < 0 ? 0 : active.value
    const index = (from + step + count) % count
    highlighted.value = options.value[index].name
    nextTick(() => list.value?.children[index]?.scrollIntoView({ block: 'nearest' }))
  } else if (open.value && event.key === 'Enter') {
    event.preventDefault()
    finish(options.value[active.value]?.name)
  } else if (open.value && event.key === 'Escape') {
    event.preventDefault()
    finish(original)
  }
}

function toggle() {
  if (!open.value) {
    input.value?.focus()
    openMenu()
  } else if (query.value) {
    draft.value = ''
    input.value?.focus()
  } else {
    finish()
  }
}
</script>

<template>
  <div class="city-picker">
    <input
      id="trip-city" ref="input" v-model="draft"
      type="text" maxlength="60" placeholder="输入国内城市"
      aria-required="true" :disabled="disabled" autocomplete="off" spellcheck="false"
      role="combobox" aria-autocomplete="list" :aria-expanded="open"
      :aria-controls="open ? 'city-picker-list' : undefined"
      :aria-activedescendant="open && active >= 0 ? 'city-option-' + active : undefined"
      @focus="openMenu" @click="openMenu" @blur="finish()" @keydown="onKeydown"
    />
    <button type="button" :disabled="disabled" tabindex="-1" class="picker-toggle"
      :aria-label="open ? (query ? '清空目的地' : '收起城市列表') : '展开城市列表'"
      @mousedown.prevent @click="toggle">
      <X v-if="open && query" :size="16" />
      <ChevronDown v-else :size="16" :class="{ up: open }" />
    </button>
    <Transition name="fade">
      <div v-if="open" class="city-menu" :class="{ above }" @mousedown.prevent>
        <p>全国城市可直接输入，支持拼音和首字母搜索</p>
        <ul id="city-picker-list" ref="list" role="listbox" aria-label="目的地城市"
          :style="{ maxHeight: listHeight + 'px' }">
          <li v-for="(city, index) in options" :id="'city-option-' + index" :key="city.name"
            role="option" :aria-selected="index === active" @click="finish(city.name)">
            <span>{{ city.name }}</span>
            <small v-if="'custom' in city">直接使用 <CornerDownLeft :size="13" /></small>
            <small v-else>{{ city.province || '推荐城市' }}</small>
          </li>
        </ul>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.city-picker { position: relative; display: flex; align-items: center; height: 32px; min-width: 0; }
input {
  flex: 1; width: 0; height: 100%; padding: 0; border: 0; outline: none; background: transparent;
  color: var(--ink); font-size: var(--field-size, 17px); font-weight: 600; text-overflow: ellipsis;
}
input::placeholder { color: var(--ink-3); font-weight: 500; }
input:focus-visible { box-shadow: 0 1px var(--accent); border-radius: 0; }
.picker-toggle { display: grid; place-items: center; width: 28px; height: 32px; color: var(--ink-3); }
.picker-toggle:hover { color: var(--accent); }
.up { transform: rotate(180deg); }
.city-menu {
  position: absolute; z-index: 30; top: calc(100% + 14px); left: -12px;
  width: min(max(100%, 340px), 100vw - 46px);
  padding: 6px; border: 1px solid var(--line); border-radius: 14px;
  background: var(--surface); box-shadow: 0 14px 42px rgba(16, 52, 48, .15);
  color: var(--ink); font-size: 14px; font-weight: 500; text-align: left;
}
.city-menu.above { top: auto; bottom: calc(100% + 14px); }
.city-menu.fade-leave-active { pointer-events: none; }
.city-menu p { margin: 0 10px; padding: 8px 0 10px; font-size: 12px; color: var(--ink-3); border-bottom: 1px solid var(--line); }
ul { margin-top: 4px; overflow-y: auto; overscroll-behavior: contain; scrollbar-width: thin; }
li {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  min-height: 42px; padding: 7px 10px; border-radius: 8px; cursor: pointer; overflow-wrap: anywhere;
}
li:hover { background: var(--accent-wash); }
li[aria-selected="true"] { background: var(--accent-wash); color: var(--accent); font-weight: 650; }
small { display: flex; flex: none; align-items: center; gap: 4px; color: var(--ink-3); font-size: 12px; }
li[aria-selected="true"] small { color: inherit; }
</style>
