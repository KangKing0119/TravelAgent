<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { covers } from '../scenery'

const props = defineProps<{ scene: number }>()

const playing = ref(false)
const failed = ref(false)
const label = computed(() => covers[props.scene]?.sound ?? '风景')
const hint = computed(() => failed.value
  ? '声音暂不可用，点击重试'
  : (playing.value ? '关闭' : '播放') + label.value + '环境音'
)

let audio: AudioContext | undefined
let tracks: GainNode[] = []
let birds: number | undefined
let shutdown: number | undefined

function createTracks(ctx: AudioContext) {
  const buffer = ctx.createBuffer(2, ctx.sampleRate * 8, ctx.sampleRate)
  for (let channel = 0; channel < 2; channel++) {
    const samples = buffer.getChannelData(channel)
    for (let i = 0; i < samples.length; i++) {
      samples[i] = Math.random() * 2 - 1
    }
  }

  const noise = ctx.createBufferSource()
  noise.buffer = buffer
  noise.loop = true
  noise.start()

  function layer(hz: number, q: number, speed: number, depth: number, volume: number) {
    const filter = ctx.createBiquadFilter()
    filter.type = 'bandpass'
    filter.frequency.value = hz
    filter.Q.value = q

    const swell = ctx.createGain()
    swell.gain.value = volume
    const wave = ctx.createOscillator()
    wave.frequency.value = speed
    const amount = ctx.createGain()
    amount.gain.value = depth * volume
    wave.connect(amount).connect(swell.gain)
    wave.start()

    const output = ctx.createGain()
    output.gain.value = 0
    noise.connect(filter).connect(swell).connect(output).connect(ctx.destination)
    return output
  }

  // 音轨顺序与 covers 对应。
  tracks = [
    layer(485, 0.8, 0.1, 0.37, 0.14),    // 草原
    layer(1240, 0.65, 0.24, 0.87, 0.13), // 湖畔
    layer(215, 2, 0.07, 0.64, 0.36),     // 沙丘
  ]
}

function chirp() {
  if (!audio || !playing.value || props.scene !== 0 || document.hidden) return

  const ctx = audio
  const pitch = 2100 + Math.random() * 750
  for (const offset of [0, 0.21, 0.36]) {
    const t = ctx.currentTime + offset
    const bird = ctx.createOscillator()
    const envelope = ctx.createGain()
    bird.frequency.setValueAtTime(pitch * (offset ? 1.1 : 0.8), t)
    bird.frequency.exponentialRampToValueAtTime(pitch * 1.28, t + 0.045)
    bird.frequency.exponentialRampToValueAtTime(pitch * 0.92, t + 0.13)
    envelope.gain.setValueAtTime(0, t)
    envelope.gain.linearRampToValueAtTime(0.009, t + 0.03)
    envelope.gain.exponentialRampToValueAtTime(0.00001, t + 0.14)
    bird.connect(envelope).connect(tracks[0])
    bird.start(t)
    bird.stop(t + 0.15)
  }
  birds = window.setTimeout(chirp, 5500 + Math.random() * 7500)
}

function mix() {
  window.clearTimeout(birds)
  if (!audio) return

  const time = audio.currentTime
  tracks.forEach((track, index) => {
    track.gain.setTargetAtTime(
      playing.value && index === props.scene ? 1 : 0,
      time,
      playing.value ? 0.35 : 0.035,
    )
  })
  if (playing.value && props.scene === 0) birds = window.setTimeout(chirp, 1400)
}

function dispose() {
  window.clearTimeout(birds)
  window.clearTimeout(shutdown)
  playing.value = false
  audio?.close().catch(() => {})
  audio = undefined
  tracks = []
}

async function toggle() {
  if (playing.value) {
    playing.value = false
    mix()
    shutdown = window.setTimeout(dispose, 220)
    return
  }

  window.clearTimeout(shutdown)
  failed.value = false
  playing.value = true
  try {
    if (!audio) {
      audio = new AudioContext()
      createTracks(audio)
    }
    await audio.resume()
    mix()
  } catch {
    failed.value = true
    dispose()
  }
}

function onVisibility() {
  if (!playing.value || !audio) return
  if (document.hidden) audio.suspend().catch(dispose)
  else audio.resume().then(mix).catch(dispose)
}

watch(() => props.scene, mix)
onMounted(() => document.addEventListener('visibilitychange', onVisibility))
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', onVisibility)
  dispose()
})
</script>

<template>
  <button type="button" class="soundscape" :aria-pressed="playing" :aria-label="hint" :title="hint" @click="toggle">
    <span class="wave" aria-hidden="true">
      <i v-for="(height, index) in [6, 13, 19, 10, 15, 7]" :key="index"
        :style="{ height: height + 'px', animationDelay: index * -0.23 + 's' }"></i>
    </span>
    <span class="sound-label">{{ playing ? label : '听风景' }}</span>
  </button>
</template>

<style scoped>
.soundscape {
  display: inline-flex; align-items: center; gap: 9px; min-height: 36px;
  border: 0; background: transparent; color: white; font-size: 13px; white-space: nowrap;
}
.wave { display: inline-flex; align-items: center; gap: 2px; }
.wave i { width: 1.5px; border-radius: 2px; background: currentColor; }
@media (prefers-reduced-motion: no-preference) {
  [aria-pressed="true"] .wave i { animation: pulse .85s ease-in-out infinite alternate; }
  @keyframes pulse { from { transform: scaleY(.38); } to { transform: scaleY(1.25); } }
}
@media (max-width: 700px) { .sound-label { display: none; } }
</style>
