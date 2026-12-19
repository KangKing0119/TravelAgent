import type { Destination } from './api'
import provinces from './cities.json'
import { normalizeCityQuery } from './format'

export interface CityOption {
  name: string
  province: string
}

// cities.json 只用于输入联想，目录外的地名也可以提交。
const index = new Map(Object.entries(provinces).flatMap(([province, entries]) =>
  entries.map(row => {
    const [name, ...syllables] = row.split(' ')
    return [name, {
      name,
      province,
      region: province.replace(/省$|市$|(?:维吾尔|壮族|回族)?自治区$|特别行政区$/, ''),
      spelling: syllables.join('').replaceAll('ü', 'v'),
      initials: syllables.map(s => s[0]).join(''),
    }] as const
  }),
))

function searchKey(query: string) {
  return normalizeCityQuery(query).toLowerCase().replace(/[\s'’-]/g, '').replaceAll('ü', 'v')
}

function score({ name, province }: CityOption, key: string) {
  if (name === key) return 0
  if (name.startsWith(key)) return 1
  if (name.includes(key)) return 2
  const item = index.get(name)
  if (item?.spelling === key) return 0
  if (item?.initials === key) return 1
  if (item?.spelling.startsWith(key)) return 2
  if (item?.initials.startsWith(key)) return 3
  if (item && (item.region + name === key || province + name === key)) return 0
  if (province.startsWith(key)) return 4
  return -1
}

export function searchCities(query: string, cities: Destination[] = []): CityOption[] {
  const key = searchKey(query)
  const names = new Set(cities.map(city => normalizeCityQuery(city.name)).filter(Boolean))
  const preferred = Array.from(names, name => index.get(name) ?? { name, province: '' })
  const all = preferred.concat(Array.from(index.values()).filter(city => !names.has(city.name)))
  if (!key) return all

  return all
    .map(city => ({ city, rank: score(city, key) }))
    .filter(match => match.rank >= 0)
    .sort((a, b) => a.rank - b.rank)
    .map(match => match.city)
}

// 拼音有歧义时保留原输入，例如 suzhou 既能匹配苏州，也能匹配宿州。
export function resolveCity(query: string) {
  const key = searchKey(query)
  const raw = normalizeCityQuery(query)
  if (index.has(raw) || !key) return raw
  const exact = Array.from(index.values()).filter(city =>
    city.spelling === key
    || city.region + city.name === key
    || city.province + city.name === key,
  )
  return exact.length === 1 ? exact[0].name : raw
}
