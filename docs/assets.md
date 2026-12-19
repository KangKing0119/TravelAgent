# 首页素材与城市索引

## 首页与城市检索

内置的 49 城攻略覆盖 4 座一线、15 座新一线和 30 座二线城市，选取范围沿用 [2025 年城市分级名单](https://www.yicai.com/news/102638963.html)。部分城市只有 4 个代表性景点，适合 1–2 天的短途路线。可排景点不足时，行程会保留自主活动时段。

首页的城市联想使用 `frontend/src/cities.json`，可按中文名、拼音、首字母和省份查找。该文件是根据 2023 年区划数据生成的离线索引，只用于联想。候选项以外的城市名也可以直接提交。后端返回的 `/api/destinations` 用于优先展示已有攻略的目的地。内置攻略与向量库均未命中时，是否能规划取决于高德 MCP 是否可用，以及返回的景点是否足够。

- 更新联想数据时，在临时目录安装 `china-division@2.7.0` 和 `pinyin-pro@3.26.0`，在 `frontend` 目录执行 `node scripts/city-index.cjs <临时目录>`。来源和许可见 [city-data-licenses.txt](../frontend/public/city-data-licenses.txt)。
- 点击封面左下角的切换按钮或横向拖动可更换场景。只有点击地名才会把封面地点填入表单。「听风景」由浏览器 Web Audio 合成，初始静音。
- 标题使用本地 [Ma Shan Zheng 字形子集](../frontend/public/fonts/ma-shan-zheng-title.ttf)，许可见 [OFL.txt](../frontend/public/fonts/OFL.txt)。

## 封面素材

这里的风景图是内置 ImageGen 生成的目的地意象图。WebP 文件都在 [frontend/public/images](../frontend/public/images/) 下。以下是每张图的生成提示词。

### nalati.webp

> Create one extra wide 3:1 panoramic travel photograph, 2400 x 800px, full bleed, no text whatsoever. A breathtaking cinematic editorial photograph of the vast rolling lush emerald and yellow-green grasslands of Nalati, Ili, Xinjiang, China, in early summer. Layers of sweeping velvety green hills, scattered real Tianshan spruces, dramatic snowy rugged Tian Shan mountains stretching across the distance just below a luminous atmospheric deep blue sky with a few streaks of gold-lit cumulus. A narrow winding paved country road sweeps in an elegant S from the lower right up through the sunlit meadow on the right, with a single tiny distant ivory white camper van driving away on the curve (at x 68%, y 61%), a sense of scale and wanderlust. A cluster of beautiful very dark conifers and a natural shadowed hillside framing the left third to be quiet and dark behind white type we add later. Place the main brilliant, sun-kissed snow summits slightly RIGHT of center at x 65%, y 33%. Low raking late-afternoon sunlight from off frame right draws long shadows, subtle atmospheric mist between slopes, high contrast with rich cool deep pine-green shadows, shafts of warm golden light, alpine freedom, shot on high-end medium format camera with fine grain like a National Geographic photo essay. Realistic scale, exceptionally crisp texture yet naturally imperfect, sophisticated, immersive, quiet, plausible. No fonts, no text, no graphics, no logo, no borders, no urban elements, no labels, no watermarks, no lens flare, no overcooked HDR, no illustration or fake CG.

### dunhuang.webp

> Make a full bleed extra wide panoramic travel photograph 3:1 format. Capture the timeless beauty of Dunhuang's Mingsha Shan sand desert in Gansu, China. A tiny, sharply defined caravan of six Bactrian camels and riders, one red-clad guide leading them, single file in silhouette along the sinuous crest of an ochre dune just RIGHT of center (middle at x 65%, y 54% of frame) small in a vast dreamlike land of dunes with layered receding ridges stretching to the horizon, dark shaded ridge at left framed by distant hazy purple mountains, soft peach colored sky. Warm fading golden sunlight comes from upper right grazing the sand, delicate wind-rippled texture, great sculptural shadows, saturated apricot and burnt sienna against chocolate shadows. Sophisticated analog color, editorial telephoto travel photo by a master, evocative but authentic. Crisp, natural, detailed. No sun disc, no vegetation, no writing, no text, no graphic, no logos, no border, no watermarks, no HDR, no visible city or buildings.

### dali.webp

> One exquisite travel editorial photograph for a destination postcard, landscape 4:3 ratio, full bleed. A sunlit little white Chinese Bai minority lakeside village on Erhai Lake in Dali, Yunnan seen from a hillside looking down over the village. Lower left foreground is a beautiful sprig of bright pink bougainvillea against sun-drenched limewashed walls of Bai architecture. The middleground of the frame shows a cluster of sloping intricately tiled dark grey rooftops, white walls, one green tree, by a deep luminous turquoise blue lake and a small sailboat on the lake, blue mountains in distance with a few cumulus clouds over them and an airy blue sky. Strong sunlight, fresh summer morning, bright, cinematic yet natural film colors, real photography, visual depth. No people. No signage, no text, no logos, no designs, no border, no watermark.

### chongqing.webp

> One exquisite on-location travel editorial photograph, landscape 4:3 format, full bleed. The sparkling Hongyadong stilted traditional buildings in Chongqing China at blue hour, as seen in a zoomed-in shot from across the river with saffron warm illumination, many layers of wooden tiled upturned eaves and balconies, the modern tall towers of the skyline glimmering in the background above the warmly lit traditional architecture, which is at the CENTER of the photo. Deep indigo dusk sky at the top. A hint of river reflections at bottom. Beautiful urban contrast and sense of place, shot by a master photographer. Sophisticated rich film colors, cinematic, bright luminous lights, detailed, crisp and sharp. No text overlays, no type, no graphic design or border, no watermark.

### west-lake.webp

> Generate a single wide landscape hero photograph for a premium Chinese travel planning web app, aspect ratio as wide as possible, photographed on location editorial travel photography look. Hangzhou West Lake at first light in late spring, mist-softened layered dark jade hills and pale warm cream sky, subtle golden light crossing still sage green lake, beautifully structured foreground with wispy branches subtly framing the right edge, a small distant traditional Chinese pavilion tucked near the right-side shoreline and a tiny covered wooden boat in the right midground. The left 50 percent is open, low-contrast lake and haze for overlaying dark green Chinese headlines; visual interest clustered in the right half, broad uncluttered horizontal composition. Soft natural photographic color grading, richly textured, elegant and calm, real location-inspired composition, high-end magazine, fine atmospheric depth, no people in close-up, no typography, no borders, no logo, no watermark. Do not add oversized mountains, saturated colors, or artificial graphics.
