<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { ArrowRight, ArrowUpRight, MapPin, Search, X } from 'lucide-vue-next'
import type { Destination } from '../api'
import { resolveCity, searchCities } from '../citySearch'
import { postcards } from '../scenery'

const props = defineProps<{ cities: Destination[]; disabled: boolean }>()
const emit = defineEmits<{ pick: [string]; preview: [string] }>()

const directory = ref<HTMLDialogElement>()
const list = ref<HTMLElement>()
const query = ref('')

const results = computed(() => {
  const matches = searchCities(query.value, props.cities)
  const keyword = query.value.trim()
  if (!keyword) return matches

  const more = props.cities.filter(city =>
    (city.summary.includes(keyword) || city.tags.some(tag => tag.includes(keyword)))
    && !matches.some(item => item.name === city.name)
  )
  return matches.concat(more.map(city => ({ name: city.name, province: '' })))
})
const custom = computed(() => resolveCity(query.value))
const summaries = computed(() => new Map(props.cities.map(city => [city.name, city.summary])))
const limit = ref(40)

function showDirectory() {
  query.value = ''
  limit.value = 40
  directory.value?.showModal()
  nextTick(() => directory.value?.querySelector('input')?.focus())
}

watch(query, () => {
  limit.value = 40
  if (list.value) list.value.scrollTop = 0
})

function choose(name: string) {
  if (!name || props.disabled) return
  directory.value?.close()
  emit('pick', name)
}

function tilt(event: PointerEvent) {
  if (event.pointerType !== 'mouse' || matchMedia('(prefers-reduced-motion: reduce)').matches) return

  const card = event.currentTarget as HTMLElement
  const bounds = card.getBoundingClientRect()
  const x = (event.clientX - bounds.left) / bounds.width - 0.5
  const y = (event.clientY - bounds.top) / bounds.height - 0.5
  card.style.setProperty('--tilt', 'perspective(780px) rotateX(' + (-y * 9) + 'deg) rotateY(' + (x * 10) + 'deg)')
}
</script>

<template>
  <section id="cities" class="wrap inspiration" aria-labelledby="inspiration-title">
    <div class="section-head">
      <h2 id="inspiration-title">目的地灵感</h2>
      <svg class="flight" viewBox="0 0 104 36" aria-hidden="true">
        <path d="M2 24C22 35 54 0 41 5C27 11 48 39 77 14" fill="none" stroke="currentColor"
          stroke-width="1.6" stroke-linecap="round" stroke-dasharray="3 4" />
        <path d="m76 9 24-7-9 23-5-10 9-9-12 8z" fill="currentColor" />
      </svg>
      <button type="button" class="explore" :disabled="disabled" @click="showDirectory">
        更多城市 <ArrowRight :size="17" />
      </button>
    </div>
    <div class="cards">
      <button v-for="card in postcards" :key="card.city" type="button" class="postcard" :disabled="disabled"
        :aria-label="'查看' + card.city + '速览'" @pointermove="tilt"
        @pointerleave="($event.currentTarget as HTMLElement).style.removeProperty('--tilt')"
        @click="emit('preview', card.city)">
        <img :src="card.image" draggable="false" alt="" :style="{ objectPosition: card.focus }" />
        <span class="stamp" aria-hidden="true">
          <span>WAYFIND</span>
          <b>{{ card.city }}</b>
          <span>{{ card.code }}</span>
        </span>
        <span class="postcard-copy">
          <strong>{{ card.city }}</strong>
          <small>{{ card.detail }}</small>
        </span>
        <span class="view"><ArrowUpRight :size="18" /></span>
      </button>
    </div>

    <dialog ref="directory" class="directory" aria-labelledby="directory-title" @click.self="directory?.close()">
      <section>
        <header class="panel-header">
          <h2 id="directory-title">选择目的地</h2>
          <button type="button" aria-label="关闭城市选择" @click="directory?.close()"><X :size="19" /></button>
        </header>
        <label class="search">
          <Search :size="18" />
          <input v-model="query" type="search" maxlength="60" autofocus autocomplete="off"
            placeholder="城市、省份、拼音或攻略关键词" aria-label="搜索全国城市"
            @keydown.enter="!$event.isComposing && choose(custom)" />
        </label>
        <p>可以直接输入城市名。暂未收录的城市，规划时会尝试从高德地图查询景点。</p>
        <div ref="list" class="city-list">
          <button v-if="custom && !results.some(city => city.name === custom)" class="direct"
            type="button" @click="choose(custom)">
            <MapPin :size="16" />使用「{{ custom }}」<ArrowRight :size="16" />
          </button>
          <button v-for="city in results.slice(0, limit)" :key="city.name" type="button" class="city-option"
            @click="choose(city.name)">
            <strong>{{ city.name }}</strong>
            <small>{{ city.province }}</small>
            <span v-if="summaries.has(city.name)">{{ summaries.get(city.name) }}</span>
          </button>
          <button v-if="results.length > limit" class="more text-link" type="button" @click="limit += 80">加载更多城市</button>
        </div>
      </section>
    </dialog>
  </section>
</template>

<style scoped>
.inspiration { margin-top: clamp(38px, 3.2vw, 56px); margin-bottom: 56px; }
.section-head, .explore, .search, .direct, .city-option { display: flex; align-items: center; }
.section-head { gap: 15px; margin-bottom: 22px; }
h2 { font-size: clamp(24px, 2vw, 30px); line-height: 1.4; letter-spacing: .02em; }
.flight { height: 32px; color: #ed7534; }
.explore { margin-left: auto; gap: 7px; font-size: 14px; font-weight: 500; padding-block: 6px; color: var(--ink-2); }
.explore svg { transition: transform .2s; }
.explore:hover { color: var(--accent); }
.explore:hover svg { transform: translateX(4px); }
.cards { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: clamp(14px,1.5vw,24px); }
.postcard {
  position: relative; display: flex; align-items: flex-end; justify-content: space-between; isolation: isolate;
  aspect-ratio: 1.28; padding: clamp(16px,1.55vw,24px); color: white; background: var(--pine);
  border-radius: 15px; overflow: hidden; text-align: left; transition: transform .28s var(--ease), box-shadow .28s;
  transform: var(--tilt, none);
}
.postcard img, .postcard::after { position: absolute; z-index: -1; inset: 0; width: 100%; height: 100%; }
.postcard img { object-fit: cover; transition: transform .85s var(--ease); }
.postcard::after { content: ''; background: linear-gradient(180deg, #10232402 24%, #08171712 40%, #061614bc); }
.postcard-copy { display: grid; gap: 3px; }
.postcard-copy strong { font-size: clamp(22px, 2vw, 30px); letter-spacing: .08em; line-height: 1.4; }
.postcard-copy small { font-size: 13px; letter-spacing: .04em; text-shadow: 0 1px 3px #001c2988; }
.view {
  width: 33px; height: 33px; display: grid; place-items: center; border-radius: 50%;
  border: 1px solid #ffffff88; backdrop-filter: blur(6px); background: #ffffff14;
}
.stamp {
  position: absolute; right: 15px; top: 13px; width: 74px; height: 74px; display: grid; place-content: center;
  text-align: center; border: 3px double; border-radius: 50%; line-height: 1.5;
  background: #123b3533; font: 700 9px/1.45 Arial,sans-serif; letter-spacing: .1em;
  transform: rotate(15deg) scale(1.55); opacity: 0; transition: transform .2s, opacity .2s;
}
.stamp b { font: 700 17px/1.3 var(--serif); margin-block: 2px; letter-spacing: .12em; border-block: 1px solid; }
@media (hover: hover) {
  .postcard:hover { box-shadow: 0 15px 20px -10px #0b3a3544; }
  .postcard:hover img { transform: scale(1.075); }
  .postcard:hover .stamp { transform: rotate(12deg) scale(1); opacity: .95; transition-delay: .16s; }
  .postcard:hover .view { background: white; color: var(--pine); }
}
.directory { width: min(680px, 100% - 24px); }
.directory section { display: flex; flex-direction: column; height: min(648px, 90dvh); }
.search { flex: none; height: 46px; color: var(--ink-3); padding: 0 14px; gap: 10px; border-radius: 10px; background: var(--paper); }
.search input { width: 100%; min-width: 0; border: none; background: transparent; color: var(--ink); outline: none; }
.search:focus-within { outline: 1px solid var(--accent); }
.directory p { color: var(--ink-3); font-size: 12px; padding-block: 12px; }
.city-list { display: grid; grid-template-columns: 1fr 1fr; align-content: start; overflow-y: auto; gap: 6px; }
.city-option { flex-wrap: wrap; gap: 3px 8px; text-align: left; border-radius: 8px; padding: 10px; font-size: 14px; }
.city-option:hover, .direct:hover { background: var(--accent-wash); }
.city-option small, .city-option span { font-size: 12px; color: var(--ink-3); }
.city-option span { width: 100%; }
.more, .direct { grid-column: 1/-1; justify-content: center; padding: 12px 6px; gap: 6px; color: var(--accent); overflow-wrap: anywhere; }
@media (max-width: 950px) {
  .cards { grid-template-columns: repeat(2, minmax(0,1fr)); }
  .postcard { aspect-ratio: 1.65; }
}
@media (max-width: 700px) {
  .inspiration { margin-block: 30px 32px; }
  .section-head { gap: 8px; margin-bottom: 15px; }
  .section-head h2 { font-size: 21px; }
  .flight { height: 19px; }
  .explore { font-size: 12px; }
  .cards { gap: 12px; }
  .postcard { aspect-ratio: 1; padding: 14px; border-radius: 12px; }
  .postcard-copy small { font-size: 11px; }
  .view { display: none; }
  .city-list { grid-template-columns: 1fr; }
}
</style>
