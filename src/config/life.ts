export interface LifeItem {
  name: string;
  address: string;
  tags: string[];
  category: string[];
  desc?: string;
  latitude: number;
  longitude: number;
  phone?: string;
  wechat?: string;
}



export const LIFE_DATA: LifeItem[] = [
  {
    name: "万达广场",
    address: "鞍山市立山区千山中路278号",
    tags: ["购物", "美食", "电影"],
    category: ["购物休闲"],
    desc: "集购物、餐饮、娱乐、休闲于一体的大型商业综合体，距离学校较近。",
    latitude: 41.107654,
    longitude: 123.058584,
  },
  {
    name: "大福鲜果",
    address: "龙源公寓附近",
    tags: ["水果", "零食"],
    category: ["美食餐饮"],
    desc: "主营新鲜水果、进口果切及休闲零食，支持校内配送。",
    latitude: 41.106282,
    longitude: 123.061821,
  },
  {
    name: "龙源北门小夜市",
    address: "龙源公寓北门",
    tags: ["夜宵", "小吃"],
    category: ["美食餐饮"],
    desc: "晚间开放的路边小吃摊聚集地，烧烤、炸串、饮品等种类丰富。",
    latitude: 41.107820,
    longitude: 123.064111,
  },
  {
    name: "鞍山市中心医院（铁东院区）",
    address: "鞍山市铁东区南中华路77号",
    tags: ["医院", "急诊"],
    category: ["医疗健康"],
    desc: "鞍山市综合性三级医院，设有急诊、内科、外科等科室。",
    latitude: 41.104660,
    longitude: 122.998305,
  },
  {
    name: "赛斯健身",
    address: "龙源公寓附近",
    tags: ["健身", "运动", "洗浴"],
    category: ["运动健身", "洗浴"],
    desc: "健身房，支持力量训练、有氧运动等，店内配有风筒、沙发、空调和 WiFi 全屋覆盖，还有台球，会员可在店内免费洗浴，可微信/电话咨询。",
    latitude: 41.107113,
    longitude: 123.063200,
    phone: "15241296246",
    wechat: "15241296246",
  },
];
