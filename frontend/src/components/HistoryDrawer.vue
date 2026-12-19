<script setup lang="ts">
import { ref, watch } from 'vue'
import { ArrowRight, Bookmark, Plane, X } from 'lucide-vue-next'
import type { SavedTrip } from '../api'
import { longDate, money } from '../format'

const props = defineProps<{
  open: boolean
  loading: boolean
  error: string
  entries: SavedTrip[]
}>()
const emit = defineEmits<{ close: []; retry: []; pick: [SavedTrip] }>()

const drawer = ref<HTMLDialogElement>()

watch(() => props.open, open => {
  if (open) drawer.value?.showModal()
  else drawer.value?.close()
}, { flush: 'post' })
</script>

<template>
  <Teleport to="body">
    <dialog ref="drawer" class="drawer" aria-labelledby="drawer-title"
      @click.self="emit('close')" @cancel.prevent="emit('close')">
      <header class="drawer-head">
        <h2 id="drawer-title">我的行程</h2>
        <button class="btn btn-quiet" type="button" aria-label="关闭" @click="emit('close')">
          <X :size="18" />
        </button>
      </header>
      <div class="drawer-body">
        <p v-if="loading" class="blank"><span class="spinner"></span>正在读取行程…</p>
        <div v-else-if="error" class="blank">
          <p role="alert">{{ error }}</p>
          <button class="btn btn-line" type="button" @click="emit('retry')">重试</button>
        </div>
        <div v-else-if="!entries.length" class="blank">
          <Plane :size="30" />
          <p>还没有保存的行程</p>
          <small>生成方案后点击「保存行程」，就能在这里重新打开。</small>
        </div>
        <template v-else>
          <button v-for="entry in entries" :key="`${entry.tripId}-${entry.version}`"
            class="saved-item" type="button" @click="emit('pick', entry)">
            <strong>{{ entry.destination }} · {{ entry.days }} 天</strong>
            <small>第 {{ entry.version }} 版 · {{ money(entry.totalCost) }}{{
              entry.updatedAt ? ` · ${longDate(entry.updatedAt.slice(0, 10))}` : ''
            }}</small>
            <ArrowRight :size="16" />
          </button>
        </template>
      </div>
      <footer style="padding: 0 24px 20px; color: var(--ink-3); font-size: 11.5px; display: flex; align-items: center; gap: 6px">
        <Bookmark :size="13" />已保存的版本可随时查看，最新版本可继续调整。
      </footer>
    </dialog>
  </Teleport>
</template>
