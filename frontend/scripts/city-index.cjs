// 更新城市索引前，在单独的目录安装 china-division@2.7.0 和 pinyin-pro@3.26.0。
// node scripts/city-index.cjs <依赖目录>
const { readFileSync, writeFileSync } = require('node:fs')
const { join, resolve } = require('node:path')

const packages = resolve(process.argv[2] || '.', 'node_modules')
const division = join(packages, 'china-division')
const phonetics = join(packages, 'pinyin-pro')
const { pinyin } = require(phonetics)
const data = file => require(join(division, 'dist', file + '.json'))

// 这些地名用拼音库的默认读音会搜不到。
const readings = {
  昌都: 'chang du',
  喀什地区: 'ka shi di qu',
  喀什: 'ka shi',
  阿图什: 'a tu shi',
  什邡: 'shi fang',
  调兵山: 'diao bing shan',
  乐清: 'yue qing',
  都匀: 'du yun',
  宜都: 'yi du',
  珲春: 'hun chun',
}

function entry(name) {
  const short = name.length > 2 ? name.replace(/市$/, '') : name
  return short + ' ' + (readings[short] || pinyin(short, { toneType: 'none' }))
}

const prefectures = data('cities').filter(c => /市$|州$|盟$|地区$/.test(c.name))
const countyCities = data('areas').filter(c => c.name.endsWith('市'))
const index = {}

for (const { code, name } of data('provinces')) {
  const cities = name.endsWith('市')
    ? [name]
    : [...prefectures, ...countyCities]
        .filter(city => city.provinceCode === code)
        .map(city => city.name)
  index[name] = [...new Set(cities)].map(entry)
}

for (const [name, children] of Object.entries(data('HK-MO-TW'))) {
  index[name] = name.endsWith('特别行政区')
    ? [entry(name.replace('特别行政区', ''))]
    : Object.keys(children).filter(city => city.endsWith('市')).map(entry)
}

writeFileSync(join(__dirname, '../src/cities.json'), JSON.stringify(index, null, 2) + '\n')

const notices = [division, phonetics].map(path => {
  const { name, version, repository } = require(join(path, 'package.json'))
  return name + '@' + version + '\n' + repository.url + '\n\n' + readFileSync(join(path, 'LICENSE'), 'utf8')
})
writeFileSync(join(__dirname, '../public/city-data-licenses.txt'), notices.join('\n\n'))
