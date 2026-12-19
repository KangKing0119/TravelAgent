<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowUpRight, ChevronLeft, ChevronRight, MapPin } from 'lucide-vue-next'
import { covers } from '../scenery'

defineProps<{ disabled: boolean }>()
const scene = defineModel<number>({ required: true })
const emit = defineEmits<{ pick: [string] }>()

const active = computed(() => covers[scene.value])
const direction = ref(1)
const drag = ref(0)
let pointer: { x: number; y: number; id: number } | undefined

function turn(step: number) {
  direction.value = step
  scene.value = (scene.value + step + covers.length) % covers.length
}

function start(event: PointerEvent) {
  if (!event.isPrimary || event.button !== 0 || (event.target as HTMLElement).closest('button')) return

  pointer = { x: event.clientX, y: event.clientY, id: event.pointerId }
  ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
}

function move(event: PointerEvent) {
  if (pointer?.id !== event.pointerId) return

  const distance = event.clientX - pointer.x
  if (Math.abs(event.clientY - pointer.y) > Math.abs(distance)) return
  drag.value = Math.max(-60, Math.min(60, distance * 0.35))
}

function end(event: PointerEvent) {
  if (pointer?.id !== event.pointerId) return

  if (event.type === 'pointerup' && Math.abs(drag.value) > 16) {
    turn(drag.value < 0 ? 1 : -1)
  }
  drag.value = 0
  pointer = undefined
}
</script>

<template>
  <section class="landscape" aria-label="旅行风景" aria-roledescription="轮播图"
    @pointerdown="start" @pointermove="move" @pointerup="end" @pointercancel="end">
    <div class="panorama" :class="{ dragging: drag }" :style="{ transform: 'translateX(' + drag + 'px)' }">
      <Transition :name="direction > 0 ? 'east' : 'west'">
        <img :key="active.image" :src="active.image" :style="{ objectPosition: active.focus }" alt=""
          draggable="false" fetchpriority="high" />
      </Transition>
      <svg v-if="scene !== 2" class="flock" viewBox="0 0 150 54" aria-hidden="true">
        <g v-for="(bird, i) in [[5,28,.68],[32,19,.95],[70,8,.8],[57,27,.54],[97,24,.67],[123,34,.48]]"
          :key="i" :transform="'translate(' + bird[0] + ' ' + bird[1] + ') scale(' + bird[2] + ')'">
          <path d="M0 0 Q6 -1 10 3 Q15 -2 22 -2 Q14 1 10 6 Q7 2 0 0" :style="{ animationDelay: -.31 * i + 's' }" />
        </g>
      </svg>
    </div>
    <div class="wrap cover-content">
      <div class="headline">
        <h1>下一站，<span>去哪里<svg viewBox="0 0 240 20" preserveAspectRatio="none" aria-hidden="true">
          <path d="M3 16 Q99 -4 231 4 L239 7 Q116 4 18 19 L26 16 Z M68 15 Q160 5 221 9 Q138 8 68 15" />
        </svg></span>？</h1>
        <p>从全国各地挑一座城，按你的预算和喜好安排行程。</p>
      </div>
      <div class="cover-controls">
        <div class="pager">
          <button type="button" aria-label="上一张风景" @click="turn(-1)">
            <ChevronLeft :size="19" />
          </button>
          <button type="button" aria-label="下一张风景" @click="turn(1)">
            <ChevronRight :size="19" />
          </button>
          <span>{{ String(scene + 1).padStart(2, '0') }}</span>
          <i>
            <b :style="{ width: 100 / covers.length + '%', transform: 'translateX(' + scene * 100 + '%)' }"></b>
          </i>
          <span>{{ String(covers.length).padStart(2, '0') }}</span>
        </div>
        <button class="cover-location" type="button" :disabled="disabled" aria-live="polite"
          :title="'将目的地设为' + active.city" @click="emit('pick', active.city)">
          <MapPin :size="16" />{{ active.location }}<ArrowUpRight :size="15" />
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.landscape {
  position: relative; isolation: isolate; overflow: hidden; user-select: none; touch-action: pan-y pinch-zoom;
  background: #15352f; color: white; cursor: grab;
}
.landscape:active { cursor: grabbing; }
.panorama, .panorama img, .landscape::after { position: absolute; inset: 0; }
.panorama { inset-inline: -62px; z-index: -2; transition: transform .65s var(--ease); }
.panorama.dragging { transition: none; }
.panorama img { width: 100%; height: 100%; object-fit: cover; }
.landscape::after {
  content: ""; z-index: -1;
  background: linear-gradient(180deg, #00162966, transparent 28%, transparent 54%, #091f2066 84%, #0c282862),
    linear-gradient(90deg, #051b255c 4%, #001f3063 24%, #001c3010 56%, transparent 75%);
}
.east-enter-active, .west-enter-active { z-index: 1; transition: clip-path .8s cubic-bezier(.58,.04,.16,1), transform 1.2s var(--ease); }
.east-enter-from { clip-path: inset(0 0 0 100%); transform: scale(1.07) translateX(30px); }
.west-enter-from { clip-path: inset(0 100% 0 0); transform: scale(1.07) translateX(-30px); }
.east-enter-to, .west-enter-to { clip-path: inset(0); }
.east-leave-active, .west-leave-active { transition: transform .88s var(--ease); }
.east-leave-to { transform: translateX(-50px); }
.west-leave-to { transform: translateX(50px); }
.flock {
  position: absolute; z-index: 2; width: clamp(76px, 8vw, 146px); left: 48%; top: 23%;
  fill: #102029; opacity: .78; animation: drift 38s ease-in-out infinite;
}
.flock path { transform-origin: 10px 4px; animation: beat 2.8s ease-in-out infinite; }
@keyframes beat {
  0%, 36%, 75%, 100% { transform: scaleY(.8); }
  18%, 56% { transform: scaleY(-.7); }
}
@keyframes drift {
  0% { transform: translate(0,0); }
  55% { transform: translate(34vw,-8vh); opacity: .7; }
  68% { transform: translate(43vw,-9vh); opacity: 0; }
  68.1% { transform: translate(-9vw,3vh); opacity: 0; }
  100% { transform: translate(0,0); opacity: .78; }
}
.cover-content {
  display: flex; flex-direction: column; justify-content: center;
  min-height: clamp(454px, 36vw, 640px); padding-block: 82px calc(var(--overlap) + 27px);
}
.headline { margin-block: auto; padding-block: 28px 36px; }
h1 {
  margin-left: -.04em; font: 400 clamp(66px, 6.4vw, 112px)/1.18 'Wayfind Brush', 'STXingkai', 'KaiTi', serif;
  text-shadow: 0 3px 22px #07232d35; white-space: nowrap;
}
h1 span { position: relative; display: inline-block; margin-left: -.32em; }
h1 svg { position: absolute; width: 104%; height: .22em; left: 0; bottom: -.065em; fill: #ffb442; }
.headline p { margin-top: 21px; letter-spacing: .055em; font-size: clamp(15px, 1.2vw, 18px); text-shadow: 0 1px 8px #081f26b5; }
.cover-controls, .pager, .pager button, .cover-location { display: flex; align-items: center; }
.cover-controls { justify-content: space-between; }
.pager { gap: 10px; font: 500 13px/1 Arial, sans-serif; letter-spacing: .08em; }
.pager button {
  justify-content: center; border: 1px solid #ffffff94; width: 36px; height: 36px; border-radius: 50%;
  backdrop-filter: blur(8px); background: #ffffff0a; transition: background .25s, color .25s;
}
.pager button:hover { background: #fff; color: var(--pine); }
.pager span:first-of-type { margin-left: 10px; }
.pager span:last-of-type { opacity: .72; }
.pager i { width: 74px; height: 2px; background: #ffffff54; }
.pager b { display: block; height: 100%; background: #fff; transition: transform .68s var(--ease); }
.cover-location {
  gap: 7px; color: white; letter-spacing: .06em; font-size: 14px; text-shadow: 0 1px 6px #06141a; padding-block: 6px;
}
.cover-location svg:last-child { transition: transform .2s; }
.cover-location:hover svg:last-child { transform: translate(2px,-2px); }
@media (max-width: 960px) {
  .cover-content { min-height: 418px; }
  .landscape::after { background: linear-gradient(180deg,#09232e73,transparent 50%,#0e242a80),linear-gradient(90deg,#02182488,transparent); }
  h1 { font-size: min(8vw, 72px); }
}
@media (max-width: 700px) {
  .cover-content { min-height: 338px; padding-block: 62px calc(var(--overlap) + 18px); }
  .headline { padding: 34px 0 40px; }
  h1 { font-size: clamp(32px, 11.65vw, 66px); }
  .headline p { margin-top: 14px; font-size: clamp(11px, 3.15vw, 14px); letter-spacing: .015em; }
  .pager { gap: 7px; font-size: 11px; }
  .pager button { width: 32px; height: 32px; }
  .pager span:first-of-type { margin-left: 3px; }
  .pager i { width: 36px; }
  .cover-location { font-size: 12px; gap: 4px; }
  .flock { top: 21%; left: 36%; }
}
@media (max-width: 380px) {
  .pager i, .pager span { display: none; }
}
</style>
