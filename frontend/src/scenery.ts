export const covers = [
  { city: '新源县', location: '新疆 · 那拉提草原', image: '/images/nalati.webp', focus: '69%', sound: '山野' },
  { city: '杭州', location: '浙江 · 西湖', image: '/images/west-lake.webp', focus: '80%', sound: '湖畔' },
  { city: '敦煌', location: '甘肃 · 鸣沙山', image: '/images/dunhuang.webp', focus: '70%', sound: '沙海' },
]

export const postcards = [
  { city: '大理', detail: '苍山洱海 · 白族古城', image: '/images/dali.webp', focus: '50%', code: 'DALI' },
  { ...covers[2], detail: '鸣沙山 · 丝路遗迹', code: 'DUNHUANG' },
  { ...covers[1], detail: '湖畔漫步 · 龙井茶山', code: 'HANGZHOU' },
  { city: '重庆', detail: '山城巷道 · 两江夜景', image: '/images/chongqing.webp', focus: '50%', code: 'CHONGQING' },
]
