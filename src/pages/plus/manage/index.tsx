import { withTheme } from "@/components/theme";
import { View, Button, Input, Picker } from "@tarojs/components";
import Taro from "@tarojs/taro";
import { useEffect, useState } from "react";
import { campusCall, invalidateCampus, useCampus } from "@/hooks/campus";
import type { Kind } from "@/config/campus";
import "../editor.scss";
import { AdminGate, Retry } from "@/components/request";

type Ticket = { _id: string; kind: Kind | "other"; title: string; key: string; note: string; created: number };
type Entry = { kind: Kind; key: string; label: string; data: Record<string, string | number> };
const labels = { phone: "电话簿", site: "网址导航", map: "校园地图", life: "周边生活", term: "校历" };
const kinds = Object.keys(labels) as Kind[];
const coords = { latitude: "纬度（GCJ-02）", longitude: "经度（GCJ-02）" };
const fields: Record<Kind, Record<string, string>> = {
  phone: { phone: "公开号码" },
  site: { url: "完整网址" },
  map: { name: "地点名称", ...coords },
  life: { address: "地址", ...coords },
  term: { term: "学期名称", startdata: "开学周周一（YYYY-MM-DD）", weekcount: "总周数（含假期）", vacationstart: "假期从第几周开始" },
};

function Manage() {
  return <AdminGate><CampusEditor /></AdminGate>;
}

function CampusEditor() {
  const campus = useCampus();
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [synced, setSynced] = useState(false);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, showError] = useState("");
  const [kind, choose] = useState<Kind>("phone");
  const [entry, select] = useState<Entry>();
  const [form, fill] = useState<Record<string,string>>({});
  const [source, setSource] = useState("");
  const [ticket, link] = useState<Ticket>();

  const load = async () => {
    try {
      showError("");
      setTickets(await campusCall<Ticket[]>("inbox"));
      setReady(true);
    } catch { showError("待核实列表加载失败，请重试。"); }
  };
  useEffect(() => {
    invalidateCampus();
    void campus.refresh().then(() => setSynced(true));
    void load();
  }, []);

  const entries: Entry[] = [
    ...campus.phones.map(p => ({ kind:"phone" as const, key:p.name, label:p.name, data:{ phone:p.phone } })),
    ...campus.sites.flatMap(group => group.items.map(p => ({ kind:"site" as const, key:p.name, label:p.name, data:{ url:p.url } }))),
    ...campus.buildings.map(p => ({ kind:"map" as const, key:String(p.id), label:p.name, data:{ name:p.name, latitude:p.latitude, longitude:p.longitude } })),
    ...campus.life.map(p => ({ kind:"life" as const, key:p.name, label:p.name, data:{ address:p.address, latitude:p.latitude, longitude:p.longitude } })),
    ...campus.terms.map(t => ({ kind:"term" as const, key:t.term, label:t.term, data:{ ...t } })),
    { kind:"term", key:"新增学期", label:"＋ 新增学期", data:{} },
  ];
  const options = entries.filter(e => e.kind === kind);
  const edit = (item?: Entry, related?: Ticket) => {
    select(item);
    link(related);
    if (!item) return;
    choose(item.kind);
    const values: Record<string,string> = {};
    for (const key of Object.keys(fields[item.kind])) values[key] = String(item.data[key] ?? "");
    fill(values);
    setSource(campus.byKey.get(item.kind + ":" + item.key)?.source || "");
    Taro.pageScrollTo({scrollTop:0, duration:150});
  };
  const handle = async (action: "save" | "reset" | "close", issue?: Ticket) => {
    if (busy) return;
    const data: Record<string,unknown> = { kind, key:entry?.key };
    if (action === "save") {
      if (!entry || !source.trim() || Object.values(form).some(s => !s.trim())) {
        Taro.showToast({title:"请填写所有字段和来源",icon:"none"});
        return;
      }
      const value: Record<string,string|number> = {};
      for (const key of Object.keys(form)) {
        value[key] = ["latitude","longitude","weekcount","vacationstart"].includes(key) ? Number(form[key]) : form[key].trim();
      }
      if (kind === "term") {
        data.key = value.term;
        if (entry.key === "新增学期" && campus.terms.some(t => t.term === data.key)) {
          Taro.showToast({ title:"学期已存在，请选择编辑", icon:"none" }); return;
        }
      }
      data.value = value;
      data.source = source;
    }
    if (issue) data.id = issue._id;
    const title = { save:"确认发布已核实的内容？", reset:"撤销这个条目的云端更新？", close:"将反馈标记为已处理？" }[action];
    const content = action === "reset" ? "恢复本地原始数据。仅在云端新增的学期会移除。" :
      action === "save" ? "同学们刷新后将看到更新。请单独标记相关反馈为已处理。" : "此操作不会更改公开数据。";
    setBusy(true);
    try {
      if (!(await Taro.showModal({ title, content })).confirm) return;
      await campusCall(action, data);
      if (action !== "close") {
        invalidateCampus();
        await campus.refresh();
      }
      edit();
      await load();
      Taro.showToast({title:action === "save" ? "已发布" : "已处理"});
    } catch (e) {
      Taro.showToast({title:e instanceof Error && e.message.length < 32 ? e.message : "操作未完成，请重试",icon:"none"});
    } finally { setBusy(false); }
  };

  if (!ready || !synced) return <View className="editor"><View className="paper">{error || "正在加载校园资料…"}
    {error && <Button onClick={load}>重试</Button>}</View></View>;
  return <View className="editor">
    <View className="paper">
      <View className="heading">管理校园信息</View>
      {campus.offline && <Button onClick={campus.refresh}>同步失败，点击重试</Button>}
      <Picker range={kinds.map(k => labels[k])} value={kinds.indexOf(kind)} onChange={e => { choose(kinds[Number(e.detail.value)]); edit(); }}>
        <View className="pick">{labels[kind]}　▾</View>
      </Picker>
      <Picker range={options.map(o => o.label)} value={Math.max(0,options.findIndex(o => o.key === entry?.key))} onChange={e => edit(options[Number(e.detail.value)])}>
        <View className="pick">{entry?.label || "选择要维护的条目"}　▾</View>
      </Picker>
      {entry && <>
        {ticket && <View className="hint">待核实 · {ticket.note}</View>}
        {Object.entries(fields[kind]).map(([field,label]) => <View key={field}>
          {label}<Input value={form[field]} disabled={field === "term" && entry.key !== "新增学期"} maxlength={300}
            onInput={e => fill({...form,[field]:e.detail.value})} />
        </View>)}
        核实来源（公开显示）
        <Input maxlength={120} placeholderClass="station-placeholder" placeholder="学校公告标题、日期或实地核实记录" value={source} onInput={e => setSource(e.detail.value)} />
        <Button disabled={busy || campus.offline} onClick={() => handle("save")}>核实并发布</Button>
        {campus.byKey.has(kind + ":" + entry.key) && <Button className="secondary" disabled={busy || campus.offline} onClick={() => handle("reset")}>撤销云端更新</Button>}
      </>}
    </View>
    <View className="heading">待核实 · {tickets.length}{tickets.length === 50 ? "+" : ""}</View>
    {error && <Retry message={error} retry={load} />}
    {!error && !tickets.length && <View className="paper">暂无待核实的反馈</View>}
    {tickets.map(t => {
      const target = entries.find(e => e.kind === t.kind && e.key === t.key);
      return <View key={t._id} className="paper">
        <View className="heading">{t.title}</View>
        <View className="hint">{new Date(t.created).toLocaleDateString()}</View>
        <View>{t.note}</View>
        {target && <Button disabled={busy} onClick={() => edit(target,t)}>核对原条目</Button>}
        <Button disabled={busy} className="secondary" onClick={() => handle("close",t)}>标记已处理</Button>
      </View>;
    })}
  </View>;
}

export default withTheme(Manage);
