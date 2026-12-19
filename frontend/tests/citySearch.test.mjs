import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createServer } from 'vite'

// 只用 Vite 加载 TypeScript 和城市索引，无需监听端口。
const server = await createServer({
  configFile: false,
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false, watch: null },
})
const { resolveCity, searchCities } = await server.ssrLoadModule('/src/citySearch.ts')
await server.close()

test('推荐目录不会限制其他城市，也不会覆盖手动输入的地名', () => {
  const featured = [{ name: '杭州', summary: '西湖', tags: [] }]
  assert.equal(searchCities('', featured)[0].name, '杭州')
  assert.equal(searchCities('克拉玛依市', featured)[0].name, '克拉玛依')
  assert.equal(resolveCity('  新源县  '), '新源县')
  assert.equal(resolveCity('   '), '')
})

test('支持省份、拼音和首字母，同音地名需自行选择', () => {
  assert.equal(resolveCity('新疆克拉玛依市'), '克拉玛依')
  assert.equal(resolveCity('浙江省杭州市'), '杭州')
  assert.equal(resolveCity('KeLaMaYi'), '克拉玛依')
  assert.equal(searchCities('klmy')[0].name, '克拉玛依')
  const names = searchCities('suzhou').map(city => city.name)
  assert.ok(names.includes('苏州') && names.includes('宿州'))
  assert.equal(resolveCity('suzhou'), 'suzhou')
})

test('重复规范化保留地名中的市字，索引内地名均可独立检索', () => {
  assert.equal(resolveCity('津市市'), '津市')
  assert.equal(resolveCity('芒市'), '芒市')
  for (const { name } of searchCities('')) {
    assert.equal(resolveCity(name), name)
    assert.equal(searchCities(name)[0].name, name)
  }
})
