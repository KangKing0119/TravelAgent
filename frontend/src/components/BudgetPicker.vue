<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ChevronDown } from 'lucide-vue-next'
import { money } from '../format'

const props = defineProps<{
  modelValue: number
  days: number
  travelers: number
  disabled: boolean
}>()
const emit = defineEmits<{ 'update:modelValue': [number] }>()

const root = ref<HTMLElement>()
const trigger = ref<HTMLButtonElement>()
const open = ref(false)
const average = computed(() => money(props.modelValue / props.days / props.travelers))

function update(event: Event) {
  const input = event.target as HTMLInputElement
  if (!input.value) return

  const value = Math.max(0, Math.min(1_000_000, Math.round(input.valueAsNumber)))
  if (value !== input.valueAsNumber) input.value = String(value)
  emit('update:modelValue', value)
}

function close() {
  open.value = false
  trigger.value?.focus({ preventScroll: true })
}

watch(() => props.disabled, () => open.value = false)

watch(open, (visible, _, onCleanup) => {
  if (!visible) return

  const panel = root.value?.querySelector('.budget-pop')
  panel?.querySelector('input')?.select()
  panel?.scrollIntoView({ block: 'nearest' })

  function dismiss(event: Event) {
    if (!root.value?.contains(event.target as Node)) open.value = false
  }

  document.addEventListener('pointerdown', dismiss)
  document.addEventListener('focusin', dismiss)
  onCleanup(() => {
    document.removeEventListener('pointerdown', dismiss)
    document.removeEventListener('focusin', dismiss)
  })
}, { flush: 'post' })
</script>

<template>
  <div ref="root" class="budget-input" @keydown.esc="open && close()">
    <button id="trip-budget" type="button" class="trigger" ref="trigger" :disabled="disabled" :aria-expanded="open"
      aria-haspopup="dialog" @click="open = !open">
      {{ money(modelValue) }} <ChevronDown :size="15" />
    </button>
    <div v-if="open" role="dialog" aria-label="调整总预算" class="budget-pop">
      <div class="total">
        <label for="amount">总预算（元）</label>
        <input
          id="amount" type="number" inputmode="numeric" min="0" max="1000000"
          :value="modelValue"
          @input="update"
          @blur="($event.target as HTMLInputElement).value = String(modelValue)"
          @keydown.enter.prevent="close"
        />
      </div>
      <input type="range" aria-label="快速调整预算" step="100" min="0" max="30000"
        :value="Math.min(modelValue, 30000)" @input="update" />
      <div class="presets">
        <button v-for="n in [1500, 3000, 6000, 10000]" :key="n" type="button"
          :aria-pressed="modelValue === n" @click="emit('update:modelValue', n)">
          {{ money(n) }}
        </button>
      </div>
      <p>包含餐饮、住宿、门票和当地交通，不含往返目的地的交通费。</p>
      <div class="per-day">
        <span>每人每天约 {{ average }}</span>
        <button class="btn btn-solid" type="button" @click="close">完成</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.budget-input { position: relative; }
.trigger, .total, .presets, .per-day { display: flex; align-items: center; justify-content: space-between; }
.trigger { width: 100%; height: 32px; font: 600 var(--field-size)/1 Arial, sans-serif; }
.trigger svg { color: var(--ink-3); transition: transform .18s; }
.trigger[aria-expanded=true] svg { transform: rotate(180deg); color: var(--accent); }
.budget-pop {
  position: absolute; top: calc(100% + 14px); right: -12px; z-index: 10; padding: 18px; scroll-margin: 12px;
  width: min(318px, 100vw - 28px); background: white; border: 1px solid var(--line); border-radius: 15px;
  box-shadow: 0 12px 38px #14322d24; font-size: 13px;
}
.total input { border: 1px solid var(--line); padding: 6px 9px; width: 48%; border-radius: 8px; font-size: 16px; }
input[type=range] { width: 100%; margin: 18px 0 12px; cursor: pointer; accent-color: var(--accent); }
.presets button { padding: 5px 7px; border-radius: 6px; font-size: 12px; background: var(--paper); }
.presets button:hover, .presets [aria-pressed=true] { background: var(--accent-wash); color: var(--accent); }
p { margin-block: 14px; line-height: 1.7; color: var(--ink-3); font-size: 12px; }
.per-day { border-top: 1px solid var(--line); padding-top: 14px; }
.per-day button { min-height: 34px; }
@media (max-width: 620px) {
  .budget-input { padding-left: calc(var(--spacing) - 2px); }
}
</style>
