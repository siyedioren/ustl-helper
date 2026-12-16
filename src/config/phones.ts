interface PhoneItem {
  name: string;
  phone: string;
  category: string;
  desc?: string;
}

export const PHONE_DATA: PhoneItem[] = [
  { name: "校内宿舍物业经理", phone: "13804926228", category: "后勤服务" },
  { name: "校内宿舍24小时报修 / 维修电话", phone: "5928444", category: "后勤服务", desc: "小号：888444" },
  { name: "学校报警", phone: "5928110", category: "安全医疗", desc: "小号：888110" },
  { name: "校医电话", phone: "5929221", category: "安全医疗" },
];

