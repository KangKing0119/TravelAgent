import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Source:
    id: str
    title: str
    url: str
    updatedAt: str = "2026-12-04"


@dataclass(frozen=True, slots=True)
class Place:
    id: str
    name: str
    area: str
    description: str
    tags: tuple[str, ...]
    minutes: int
    ticket: int  # 成人单价（元），有淡旺季之分时按旺季日间票估算
    sources: tuple[str, ...]
    closed_days: tuple[int, ...] = ()  # 与 date.weekday() 一致，周一为 0
    hours: tuple[int, int] = (9 * 60, 17 * 60)  # 排期时段，从零点起算的分钟数

    @property
    def keywords(self) -> str:
        return " ".join((self.name, self.area, *self.tags, self.description))


@dataclass(frozen=True, slots=True)
class City:
    name: str
    summary: str
    tags: tuple[str, ...]
    hotel_area: str
    lunch: str
    dinner: str
    places: tuple[Place, ...]
    # 内置攻略的来源已登记在 SOURCES，地图查到的来源随城市一起缓存。
    sources: tuple[Source, ...] = ()


SOURCES = {source.id: source for source in (
    Source("hz-routes", "杭州市文广旅游局 · 文化旅游精品线路",
           "https://wgly.hangzhou.gov.cn/module/download/downfile.jsp?classid=0&filename=c3ccb4250d3143a09047ee20fbe1170c.pdf"),
    Source("hz-lingyin", "杭州市信用办 · 灵隐飞来峰预约信息",
           "https://credit.hangzhou.gov.cn/col/col1229634862/art/2026/art_06ae9a789be74a728c4d3ab85495d57d.html"),
    Source("hz-tea", "中国茶叶博物馆 · 参观指南",
           "https://www.teamuseum.cn/mobile/basicIntroduction.htm"),
    Source("hz-silk", "新加坡中国文化中心旅游办事处 · 中国丝绸博物馆",
           "https://www.cnto.com.sg/%E5%8D%9A%E7%89%A9%E9%A6%86%E8%AF%B4%EF%BD%9C%E4%B8%AD%E5%9B%BD%E4%B8%9D%E7%BB%B8%E5%8D%9A%E7%89%A9%E9%A6%86%EF%BC%9A%E4%B8%80%E7%BC%95%E4%B8%9D%E9%9F%B5%E8%B6%8A%E5%8D%83%E5%B9%B4%EF%BC%8C%E5%9C%A8/"),
    Source("hz-museum", "杭州市科协 · 杭州博物馆",
           "https://www.hkx.org.cn/index/kpdj/8801.html"),
    Source("hz-flower", "杭州市政府 · 西湖步行线路",
           "https://eng.hangzhou.gov.cn/col/col811217/art/2026/art_e86f8bb827b648bd96fac92017a1366f.html", "2026-03-18"),
    Source("hz-liangzhu", "良渚博物院 · 参观须知",
           "https://www.lzmuseum.cn/jgwmg/detail.aspx?artid=4396", "2024-04-02"),

    Source("cd-panda", "成都大熊猫繁育研究基地 · 游客服务",
           "https://www.panda.org.cn/cn/service/"),
    Source("cd-wuhou", "成都武侯祠博物馆",
           "https://www.wuhouci.net.cn/"),
    Source("cd-dfct", "成都杜甫草堂博物馆",
           "https://www.cddfct.cn/"),
    Source("cd-qingyang", "成都市青羊区 · 景区名录",
           "https://cdsqyq.sczwfw.gov.cn/module/download/downfile.jsp?classid=0&filename=3d1c73d293724f5baeaec4e7f8d19c28.pdf"),
    Source("cd-museum", "成都博物馆 · 开放时间公告",
           "https://www.cdmuseum.com/xinwen/202503/3945.html"),
    Source("cd-scmuseum", "四川博物院 · 参观与预约",
           "https://www.scmuseum.cn/"),
    Source("cd-jinli", "成都武侯祠博物馆 · 锦里民俗",
           "https://www.wuhouci.net.cn/jlms"),
    Source("cd-nature", "成都自然博物馆 · 参观与票务",
           "https://www.cdmnh.com/?id=aboutus&name=page"),
    Source("cd-east", "国家数据局 · 东郊记忆工业遗址",
           "https://www.nda.gov.cn/sjj/swdt/mtsy/0728/20260728223014306347421_pc.html", "2026-07-28"),

    Source("xm-island", "厦门高崎机场 · 鼓浪屿景点指南",
           "https://www.xiamenairport.com.cn/lkzn/xmlyzn-jdtj.aspx"),
    Source("xm-garden", "i厦门 · 园林植物园预约",
           "https://ixm.xm.gov.cn/yyzx/202411/t20241106_97544.htm?type=web"),
    Source("xm-museum", "福建省人民政府 · 厦门市博物馆",
           "https://www.fujian.gov.cn/english/cultureandtravel/attractions/202503/t20250311_6777625.htm"),
    Source("xm-zhongshan", "福建省住建厅 · 中山路历史文化街区",
           "https://zjt.fujian.gov.cn/hygl/lsfm/202602/t20260213_7098921.htm"),
    Source("xm-shapowei", "中国旅游研究院 · 厦门沙坡尾",
           "https://www.cta.org.cn/a/cont-19125.html"),
    Source("xm-city", "厦门市人社局 · 厦门市情",
           "https://app.hrss.xm.gov.cn/ggfwwt-auth/zdcypt/intoxmsq?state=goFive"),
    Source("xm-overseas", "福建省人民政府 · 华侨博物院",
           "https://www.fujian.gov.cn/english/cultureandtravel/attractions/202503/t20250311_6777612.htm", "2025-03-11"),
    Source("xm-jimei", "福建省人民政府 · 集美学村历史文化街区保护规划",
           "https://zfgb.fujian.gov.cn/9455"),
    Source("xm-hulishan", "福建省人民政府 · 厦门文旅活动与胡里山炮台",
           "https://www.fujian.gov.cn/xwdt/mszx/202512/t20251227_7061474.htm", "2025-12-27"),

    Source("nj-museum", "南京博物院 · 开放与预约",
           "https://www.njmuseum.com/zh"),
    Source("nj-zhongshan", "南京市中山陵园管理局 · 钟山风景区游览指南",
           "https://zschina.nanjing.gov.cn/lyzx/202506/t20250623_5591074.html", "2025-06-23"),
    Source("nj-zhongshan-tickets", "南京市中山陵园管理局 · 门票及中山陵预约",
           "https://zschina.nanjing.gov.cn/fjms/fwzn/mpxx/", "2025-09-30"),
    Source("nj-attractions", "南京市文化和旅游局 · 南京景区名录",
           "https://wlj.nanjing.gov.cn/zwfw/bszlxz/202601/t20260121_5773976.html"),
    Source("nj-presidential", "南京总统府景区 · 参观服务",
           "https://www.njztf.cn/opening_hours.html"),
    Source("nj-chaotian", "南京市博物总馆 · 朝天宫开放与票价",
           "https://njmuseumadmin.com/Stadium/index"),
    Source("nj-meiyuan", "南京市文化和旅游局 · 梅园新村纪念馆",
           "https://wlj.nanjing.gov.cn/whcg/bwg/zgdbtmyxcjng/"),
    Source("nj-wall-museum", "南京市文化和旅游局 · 南京城墙博物馆开放信息",
           "https://wlj.nanjing.gov.cn/ztzl/mcq/gzqk/202112/t20211231_3250002.html", "2021-12-30"),
    Source("nj-wall-guide", "南京市纪委监委 · 南京城墙博物馆预约信息",
           "https://jw.nanjing.gov.cn/jzlj/zdxl/202611/t20261106_6034078.html", "2026-11-06"),

    Source("sz-museum", "苏州市人民政府 · 苏州博物馆开放与预约",
           "https://www.suzhou.gov.cn/szsrmzf/mszx/202609/2d1a50ec4496485d9f5c332de585dfdc.shtml"),
    Source("sz-museum-west", "苏州市水务局 · 苏州博物馆西馆",
           "https://water.suzhou.gov.cn/slj/szgxq/202512/5f4cfe62283f4b71a0db3b4a75a68631.shtml"),
    Source("sz-silk", "苏州丝绸博物馆 · 开放时间",
           "https://www.szsilkmuseum.com/"),
    Source("sz-garden-heritage", "苏州市文化广电和旅游局 · 古典园林与运河遗产",
           "https://wglj.suzhou.gov.cn/szwhgdhlyj/whyz/list_tt.shtml"),
    Source("sz-garden-hours", "苏州市园林和绿化管理局 · 园林开放时间",
           "https://ylj.suzhou.gov.cn/szsylj/kfsj/wztt.shtml", "2025-01-09"),
    Source("sz-garden-prices", "苏州市园林和绿化管理局 · 园林门票价格",
           "https://ylj.suzhou.gov.cn/szsylj/mpjg/wztt.shtml", "2024-07-11"),
    Source("sz-old-town", "苏州市人民政府 · 古城街区步行线路",
           "https://www.suzhou.gov.cn/szsrmzf/szyw/202502/6167c7dfc89e48469dab064d08bd3c12.shtml"),

    Source("cq-museum", "重庆中国三峡博物馆 · 免费开放须知",
           "https://www.3gmuseum.cn/web/article/1430008801670434816/web/content_1430008801670434816.html"),
    Source("cq-museum-guide", "重庆市人民政府 · 重庆中国三峡博物馆",
           "https://www.cq.gov.cn/zjcq/bywh/whss/bwg/202606/t20260604_15728868.html", "2026-06-04"),
    Source("cq-hongya", "重庆市文化和旅游发展委员会 · 洪崖洞民俗风貌区",
           "https://whlyw.cq.gov.cn/zjwl/yzq/jqjd_1/202203/t20220304_10463056.html"),
    Source("cq-central", "重庆市人民政府 · 渝中出行指南",
           "https://cq.gov.cn/ywdt/bmts/202606/t20260617_15761490.html", "2026-06-17"),
    Source("cq-eling", "重庆市民政局 · 鹅岭历史地名与公园",
           "https://mzj.cq.gov.cn/sy_218/bmdt/mzyw/202411/t20241101_13760704.html", "2024-11-01"),
    Source("cq-liziba", "重庆市人民政府 · 嘉滨路李子坝公园",
           "https://www.cq.gov.cn/zjcq/lszq/ljsaggkj/202606/t20260604_15728350.html", "2026-06-04"),
    Source("cq-ciqikou", "重庆市人民政府 · 磁器口古镇",
           "https://www.cq.gov.cn/zjcq/cycq/jplyxl/dsy/dsjp/202608/t20260826_15982326.html", "2026-08-26"),
    Source("cq-science", "重庆科技馆 · 参观公告",
           "https://www.cqkjg.cn/web/article/1435492770967257088/web/content_1435492770967257088.html", "2025-09-30"),
    Source("cq-museum-list", "重庆市文化和旅游发展委员会 · 博物馆名录",
           "https://whlyw.cq.gov.cn/hdjl_221/xzzq/202601/t20260115_15320860.html", "2026-01-15"),
    Source("cq-industry", "重庆市大渡口区人民政府 · 重庆工业博物馆开放信息",
           "https://www.ddk.gov.cn/jz/jgmjd/zwgk_57139/zjjczwgk/zjggwhfwly/zjggfw/zjggwljgml/202210/t20221013_11184910.html"),
)}

CITIES = {city.name: city for city in (
    City("杭州", "西湖边散步，茶山里歇脚，在江南慢下来。",
         ("山水自然", "人文历史", "美食"), "湖滨或凤起路地铁沿线", "杭帮家常菜 / 片儿川", "杭帮小馆 / 葱包桧",
         (
             Place("hz-lake", "西湖白堤与断桥", "西湖湖滨", "沿白堤看湖面和远山，按体力从断桥走至孤山一带。",
                   ("自然", "户外", "摄影", "经典"), 110, 0, ("hz-routes",)),
             Place("hz-yue", "岳王庙", "西湖湖滨", "在西湖北岸安排一段历史参观，可与白堤安排在同一天。",
                   ("历史", "文化", "户外", "经典"), 70, 25, ("hz-routes",)),
             Place("hz-lingyin", "灵隐飞来峰", "灵隐茶山", "在山林、石刻和寺院周边游览，出发前核对景区预约与票务口径。",
                   ("文化", "自然", "户外", "经典"), 135, 75, ("hz-lingyin",)),
             Place("hz-tea", "中国茶叶博物馆（双峰馆区）", "灵隐茶山", "参观茶文化展陈，馆区周边适合短距离休息和散步。",
                   ("文化", "茶", "室内", "亲子"), 85, 0, ("hz-tea",), (1,), (540, 990)),
             Place("hz-silk", "中国丝绸博物馆", "南山与老城", "从丝纺工艺和服饰展品认识传统纺织，可作为室内备选。",
                   ("历史", "文化", "室内", "亲子"), 80, 0, ("hz-silk",), (0,)),
             Place("hz-museum", "杭州博物馆", "南山与老城", "通过馆藏了解杭州城市历史，将参观与老城用餐安排在一起。",
                   ("历史", "文化", "室内", "亲子"), 80, 0, ("hz-museum",), (0,), (9 * 60, 16 * 60 + 30)),
             Place("hz-wetland", "西溪国家湿地公园", "西溪湿地", "在水网和湿地步道之间留出宽松时间，可根据体力选短线。",
                   ("自然", "户外", "摄影", "亲子"), 145, 80, ("hz-routes",)),
             Place("hz-pottery", "南宋官窑博物馆", "南山与老城", "以陶瓷与窑址展陈为主，与南山片区其他文化行程顺路组合。",
                   ("历史", "文化", "室内"), 75, 0, ("hz-routes",), (0,), (540, 990)),
             Place("hz-flower", "花港观鱼公园", "南山与老城", "沿湖岸和园路游览，在花港一带选一段短线，留出停留拍照的时间。",
                   ("自然", "户外", "摄影", "休闲"), 75, 0, ("hz-flower",)),
             Place("hz-canal", "拱宸桥与桥西直街", "运河拱宸桥", "沿运河岸看拱宸桥和桥西街巷，安排公共步行段，附近展馆可另查开放公告。",
                   ("历史", "文化", "户外", "摄影"), 85, 0, ("hz-routes",)),
             Place("hz-liangzhu", "良渚博物院", "余杭良渚", "从玉器和考古陈列了解良渚文化，基本陈列免费，周末及节假日先核对预约指南。",
                   ("历史", "文化", "室内", "亲子"), 110, 0, ("hz-liangzhu",), (0,)),
         )),

    City("成都", "从茶馆到街巷，走进巴蜀的日常。",
         ("美食", "人文历史", "亲子"), "天府广场或骡马市地铁沿线", "川味小吃 / 钟水饺", "川菜小馆 / 鸳鸯锅",
         (
             Place("cd-park", "人民公园", "少城与天府广场", "在市中心公园走一小圈，保留喝茶和休息的时间。",
                   ("自然", "户外", "休闲", "经典"), 90, 0, ("cd-qingyang",)),
             Place("cd-lanes", "宽窄巷子", "少城与天府广场", "沿宽巷、窄巷看历史街巷和院落布局，分开安排街区游览与正餐。",
                   ("文化", "户外", "摄影", "美食", "经典"), 75, 0, ("cd-qingyang",)),
             Place("cd-panda", "成都大熊猫繁育研究基地", "熊猫基地片区", "为园区内移动留出时间，出发前通过官方渠道确认门票和入园时段。",
                   ("亲子", "自然", "户外", "经典"), 140, 55, ("cd-panda",)),
             Place("cd-wuhou", "成都武侯祠博物馆", "武侯祠片区", "从祠庙和展陈了解三国文化，临时活动期间核对开放公告。",
                   ("历史", "文化", "户外", "经典"), 95, 50, ("cd-wuhou",)),
             Place("cd-dfct", "成都杜甫草堂博物馆", "浣花溪片区", "参观以杜甫在成都生活为主题的纪念园林和相关展陈。",
                   ("历史", "文化", "户外", "自然"), 110, 50, ("cd-dfct",)),
             Place("cd-museum", "成都博物馆", "少城与天府广场", "通过历史展和城市场景认识成都日常，适合作为室内参观。",
                   ("历史", "文化", "室内", "亲子"), 85, 0, ("cd-museum",), (0,)),
             Place("cd-scmuseum", "四川博物院", "浣花溪片区", "在室内展厅了解巴蜀历史和传统美术，出发前核对预约渠道。",
                   ("历史", "文化", "室内", "亲子"), 90, 0, ("cd-scmuseum",), (0,)),
             Place("cd-jinli", "锦里文化旅游街区", "武侯祠片区", "逛武侯祠旁的川西风格街巷和民俗商铺，可与武侯祠顺路安排。",
                   ("文化", "户外", "美食", "摄影"), 75, 0, ("cd-jinli",)),
             Place("cd-nature", "成都自然博物馆", "成华理工片区", "选择恐龙和地质展厅参观，成人票按20元估算，出发前核对馆方票务。",
                   ("自然", "室内", "亲子"), 105, 20, ("cd-nature",), (0,)),
             Place("cd-east", "东郊记忆", "成华东郊片区", "沿旧红光电子管厂的公共园区看厂房与工业遗存，展览和演出费用单独核对。",
                   ("文化", "户外", "摄影", "休闲"), 95, 0, ("cd-east",)),
         )),

    City("厦门", "海岸、岛屿和骑楼，把时间留给海风。",
         ("山水自然", "摄影", "美食"), "中山路或镇海路地铁沿线", "沙茶面 / 海蛎煎", "闽南小馆 / 海鲜粥",
         (
             Place("xm-rock", "日光岩", "鼓浪屿", "从山岩一带看岛屿风貌，雨天或少步行的行程可选择岛内展馆。",
                   ("自然", "户外", "摄影", "经典"), 80, 50, ("xm-island",)),
             Place("xm-garden-island", "菽庄花园与钢琴博物馆", "鼓浪屿", "把海边园林与馆内的钢琴展示合在一段游览。",
                   ("自然", "户外", "文化", "经典"), 110, 35, ("xm-island",)),
             Place("xm-piano", "鼓浪屿钢琴博物馆", "鼓浪屿", "优先预留室内钢琴展陈时间，馆区在菽庄花园内。",
                   ("历史", "文化", "室内", "亲子"), 65, 35, ("xm-island",)),
             Place("xm-plant", "厦门园林植物园", "万石山", "挑选少量园区步道，出发前核对票务与园区交通。",
                   ("自然", "户外", "摄影", "亲子", "经典"), 140, 30, ("xm-garden",)),
             Place("xm-ferry", "鼓浪屿街巷", "鼓浪屿", "选一条岛上街巷慢走，往返渡轮时段需单独核对。",
                   ("历史", "文化", "户外", "摄影"), 75, 0, ("xm-city", "xm-island")),
             Place("xm-zhongshan", "中山路骑楼街区", "厦门老城", "沿步行街看骑楼，选择沿街小吃和休息点。",
                   ("历史", "文化", "户外", "美食", "经典"), 85, 0, ("xm-zhongshan",)),
             Place("xm-shapowei", "沙坡尾避风坞", "厦门老城", "在避风坞附近看老渔港风貌，按体力选择栈道短线。",
                   ("自然", "文化", "户外", "摄影"), 80, 0, ("xm-shapowei",)),
             Place("xm-museum", "厦门市博物馆", "文化艺术中心", "到室内展厅看厦门历史与闽台民俗，可列入雨天行程。",
                   ("历史", "文化", "室内", "亲子"), 85, 0, ("xm-museum",), (0,)),
             Place("xm-overseas", "华侨博物院", "厦门老城", "通过华侨迁徙、侨乡生活和陈嘉庚相关馆藏了解海内外交往，以基本陈列为主。",
                   ("历史", "文化", "室内", "亲子"), 90, 0, ("xm-overseas",), (0,), (540, 1080)),
             Place("xm-jimei", "集美学村历史文化街区", "集美学村", "沿龙舟池附近的公共街道看侨乡建筑风貌，展馆和校区有各自的开放规定。",
                   ("历史", "文化", "户外", "摄影"), 85, 0, ("xm-jimei",)),
             Place("xm-hulishan", "胡里山炮台", "环岛南路", "在炮台遗址看近代海防设施和岸线，成人票按25元估算，以景区当日票务为准。",
                   ("历史", "文化", "户外", "摄影"), 85, 25, ("xm-hulishan",)),
         )),

    City("南京", "沿秦淮河看街巷，在钟山与博物馆里读金陵。",
         ("人文历史", "山水自然", "美食"), "新街口或大行宫地铁沿线", "鸭血粉丝汤 / 小笼包", "金陵家常菜 / 盐水鸭",
         (
             Place("nj-museum", "南京博物院", "中山东路", "从历史馆等常设展厅选择一条参观线，按馆方规定提前实名预约。",
                   ("历史", "文化", "室内", "亲子", "经典"), 130, 0, ("nj-museum",), (0,)),
             Place("nj-ming-tomb", "明孝陵景区", "钟山风景区", "沿石象路神道看石刻与林地，成人票按单景区票估算，联票与园内接驳另核。",
                   ("历史", "文化", "自然", "户外", "摄影", "经典"), 130, 70,
                   ("nj-zhongshan", "nj-zhongshan-tickets"), (), (420, 1050)),
             Place("nj-sun-mausoleum", "中山陵", "钟山风景区", "陵寝上行段台阶较多，请按体力安排。陵寝区域按景区提示免费实名预约。",
                   ("历史", "文化", "户外", "经典"), 105, 0,
                   ("nj-zhongshan", "nj-zhongshan-tickets"), (0,), (510, 1020)),
             Place("nj-qinhuai", "夫子庙与秦淮河街区", "秦淮老城", "沿秦淮河的公共街巷散步，文庙展区和游船需单独查询票务。",
                   ("历史", "文化", "户外", "美食", "摄影", "经典"), 85, 0, ("nj-attractions",)),
             Place("nj-xuanwu", "玄武湖景区", "玄武门与玄武湖", "从玄武门一带挑选湖岸短线，按体力决定是否走到湖中洲岛。",
                   ("自然", "户外", "摄影", "休闲", "亲子"), 90, 0, ("nj-attractions",)),
             Place("nj-presidential", "南京总统府", "大行宫片区", "在近代史遗址的展陈与院落之间参观，成人票按35元估算，先看馆方票务和入场时段。",
                   ("历史", "文化", "户外", "经典"), 115, 35, ("nj-presidential",), (0,), (510, 1020)),
             Place("nj-chaotian", "南京市博物馆（朝天宫）", "秦淮老城", "以展示南京城市历史的展厅为主，也可看朝天宫古建，成人票按25元估算。",
                   ("历史", "文化", "室内"), 90, 25, ("nj-chaotian",), (0,), (540, 1080)),
             Place("nj-meiyuan", "梅园新村纪念馆", "大行宫片区", "通过史料展陈与办事处旧址了解近代南京的历史，按馆方公告核对参观办法。",
                   ("历史", "文化", "室内"), 70, 0, ("nj-meiyuan",), (0,), (540, 1050)),
             Place("nj-wall-museum", "南京城墙博物馆", "秦淮老城", "在中华门附近看城墙营建与城砖展陈，出发前核对博物馆的预约方式。",
                   ("历史", "文化", "室内", "亲子"), 85, 0, ("nj-wall-museum", "nj-wall-guide"), (0,)),
         )),

    City("苏州", "白墙水巷连接园林和展馆，适合在古城慢走。",
         ("人文历史", "园林", "美食"), "临顿路或乐桥地铁沿线", "苏式汤面 / 奥灶面", "苏帮菜 / 松鼠桂鱼",
         (
             Place("sz-museum", "苏州博物馆本馆", "古城东北街", "看馆藏与庭院建筑，参观地点为东北街本馆，按馆方渠道办理分时实名预约。",
                   ("历史", "文化", "室内", "亲子", "经典"), 105, 0, ("sz-museum",), (0,)),
             Place("sz-humble", "拙政园", "古城东北街", "沿园路看水院、廊桥与亭榭，按旺季日间成人票估算，购票前核对预约和开放时段。",
                   ("历史", "文化", "自然", "户外", "摄影", "经典"), 115, 80,
                   ("sz-garden-heritage", "sz-garden-hours", "sz-garden-prices"), (), (450, 1020)),
             Place("sz-lion", "狮子林", "古城东北街", "看假山与园林庭院，湿滑时优先走平坦园路，按旺季日间成人票估算。",
                   ("历史", "文化", "户外", "摄影"), 85, 40,
                   ("sz-garden-heritage", "sz-garden-hours", "sz-garden-prices"), (), (450, 1020)),
             Place("sz-pingjiang", "平江路历史文化街区", "古城东北街", "沿平江河公共步行段看小桥与巷弄，茶馆、演出或船票另计。",
                   ("文化", "户外", "美食", "摄影", "经典"), 85, 0, ("sz-old-town", "sz-garden-heritage")),
             Place("sz-lingering", "留园", "留园与山塘", "看建筑、庭院与叠石的空间布局，成人票按旺季日间票估算。",
                   ("历史", "文化", "户外", "摄影", "经典"), 95, 55,
                   ("sz-garden-heritage", "sz-garden-hours", "sz-garden-prices"), (), (450, 1020)),
             Place("sz-shantang", "山塘历史文化街区", "留园与山塘", "选取沿河公共街巷慢走，街区内展馆和画舫各自核对票务。",
                   ("历史", "文化", "户外", "美食", "摄影"), 85, 0, ("sz-old-town", "sz-garden-heritage")),
             Place("sz-tiger", "虎丘山景区", "虎丘片区", "从坡道园路看云岩寺塔及周边景观，按体力选择线路，按旺季日间成人票估算。",
                   ("历史", "文化", "自然", "户外", "摄影", "经典"), 125, 70,
                   ("sz-garden-heritage", "sz-garden-hours", "sz-garden-prices"), (), (450, 1050)),
             Place("sz-silk", "苏州丝绸博物馆", "古城北寺塔", "以丝绸历史与工艺主题的基本展陈为主，特殊展览和活动按馆方公告。",
                   ("历史", "文化", "室内", "亲子"), 85, 0, ("sz-silk",), (0,)),
             Place("sz-museum-west", "苏州博物馆西馆", "高新区狮山", "到狮山文化广场旁的西馆参观，馆区与古城本馆相隔较远，出发前核对入馆公告。",
                   ("历史", "文化", "室内", "亲子"), 110, 0, ("sz-museum-west", "sz-museum"), (0,)),
             Place("sz-nets", "网师园", "古城十全街", "在紧凑的古典宅园看水院和建筑，按旺季日间成人票估算，夜游票务另计。",
                   ("历史", "文化", "户外", "摄影"), 75, 40,
                   ("sz-garden-heritage", "sz-garden-hours", "sz-garden-prices"), (), (450, 1020)),
         )),

    City("重庆", "从两江岸线走到坡地街巷，逛展之余尝一碗小面。",
         ("山水自然", "人文历史", "美食"), "解放碑或两路口轨道站周边", "重庆小面 / 酸辣粉", "重庆火锅 / 江湖菜",
         (
             Place("cq-jiefangbei", "解放碑步行街", "解放碑与洪崖洞", "在渝中商圈步行看解放碑与周边街区，可在附近安排用餐。",
                   ("历史", "文化", "户外", "美食", "经典"), 75, 0, ("cq-central",)),
             Place("cq-hongya", "洪崖洞滨江步行段", "解放碑与洪崖洞", "从嘉陵江一侧公共步行段观察吊脚楼风貌，园内项目与临时限流以景区公告为准。",
                   ("文化", "户外", "摄影", "经典"), 85, 0, ("cq-hongya",)),
             Place("cq-museum", "重庆中国三峡博物馆", "人民广场", "选看三峡与巴渝历史的常设陈列，按馆方当期规则确认预约和入馆方式。",
                   ("历史", "文化", "室内", "亲子", "经典"), 115, 0, ("cq-museum", "cq-museum-guide"), (0,)),
             Place("cq-eling", "鹅岭公园", "鹅岭与李子坝", "在山脊公园看渝中与两江方向的景致，按体力避开较陡的阶梯。",
                   ("自然", "户外", "摄影", "休闲"), 80, 0, ("cq-eling",)),
             Place("cq-liziba", "嘉滨路李子坝公园", "鹅岭与李子坝", "沿嘉陵江岸走一段李子坝抗战遗址公园，按体力选择坡阶和往返路线。",
                   ("历史", "自然", "户外", "摄影"), 80, 0, ("cq-liziba",)),
             Place("cq-ciqikou", "磁器口古镇公共街巷", "沙坪坝磁器口", "走访临江古镇的公共街巷与码头一带，演出和单独收费点位另查。",
                   ("历史", "文化", "户外", "美食", "摄影", "经典"), 100, 0, ("cq-ciqikou",)),
             Place("cq-science", "重庆科技馆", "江北嘴", "从科普展区中选看科技与生活主题，按馆方公告携带有效证件办理入馆。",
                   ("室内", "亲子", "文化"), 105, 0, ("cq-science", "cq-museum-list"), (0,), (570, 1020)),
             Place("cq-art", "重庆美术馆", "解放碑与洪崖洞", "在临江路馆址看正在展出的美术作品，提前查看当期展览与开放公告。",
                   ("文化", "室内"), 80, 0, ("cq-museum-list",), (0,), (600, 1080)),
             Place("cq-industry", "重庆工业博物馆", "大渡口工业遗址片区", "在原重钢厂区走访工业史展厅与设备遗存，按馆方公告核对入馆方式。",
                   ("历史", "文化", "室内", "亲子"), 105, 0, ("cq-industry", "cq-museum-list"), (0,)),
         )),
)}

ALIASES = {
    "hangzhou": "杭州",
    "chengdu": "成都",
    "xiamen": "厦门", "amoy": "厦门",
    "nanjing": "南京", "nanking": "南京", "金陵": "南京",
    "suzhou": "苏州", "蘇州": "苏州", "姑苏": "苏州", "姑蘇": "苏州",
    "chongqing": "重庆", "chungking": "重庆", "重慶": "重庆", "山城": "重庆",
}


def _load_city_guides() -> None:
    directory = Path(__file__).with_name("guide_data")
    for path in sorted(directory.glob("*.json")):
        for entry in json.loads(path.read_text(encoding="utf-8-sig")):
            details = entry.copy()
            aliases = details.pop("aliases", [])
            sources = details.pop("sources")

            places = []
            for record in details.pop("places"):
                fields = record.copy()
                for name in ("tags", "sources", "closed_days", "hours"):
                    if name in fields:
                        fields[name] = tuple(fields[name])
                places.append(Place(**fields))

            details["tags"] = tuple(details["tags"])
            city = City(**details, places=tuple(places))
            if city.name in CITIES:
                raise ValueError(f"Duplicate city guide in {path.name}: {city.name}")
            CITIES[city.name] = city
            ALIASES.update((alias.lower(), city.name) for alias in aliases)

            for source in sources:
                if source["id"] in SOURCES:
                    raise ValueError(f"Duplicate source in {path.name}: {source['id']}")
                SOURCES[source["id"]] = Source(**({"updatedAt": "2026-12-07"} | source))


_load_city_guides()

PLACES = {place.id: place for city in CITIES.values() for place in city.places}
# 后续从地图查到的城市也会写入 CITIES，计算攻略版本时只取这份快照。
CURATED_CITIES = frozenset(CITIES)
UNSUPPORTED_DESTINATION = "暂未找到该城市的景点资料，请确认目的地写法（如「洛阳」或「洛阳市」）后重试。"


def destination_name(value: str) -> str:
    name = value.strip()
    # 保留「芒市」「津市」等两字地名中的「市」。
    if len(name) > 2:
        name = name.removesuffix("市")
    return ALIASES.get(name.lower(), name)


def register_city(city: City, sources: Iterable[Source] = ()) -> City:
    """把城市和景点登记到检索与排期共用的目录。"""
    for source in sources:
        SOURCES.setdefault(source.id, source)
    CITIES[city.name] = city
    for place in city.places:
        PLACES[place.id] = place
    ALIASES.setdefault(city.name.lower(), city.name)
    return city


def known_city(value: str) -> City | None:
    return CITIES.get(destination_name(value))
