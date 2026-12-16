const cloud = require("wx-server-sdk");
const { createHash } = require("crypto");
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV });
const db = cloud.database();
const records = db.collection("campus_records");
const reports = db.collection("campus_reports");
const hash = value => createHash("sha256").update(value).digest("hex").slice(0, 32);
const text = (v, n) => typeof v === "string" && !!v.trim() && v.length <= n;
const invalid = { code: 1, message: "请检查填写内容" };

function validate(kind, value) {
  if (!value || typeof value !== "object") return null;
  const { phone, url, latitude, longitude, name, address, startdata, weekcount, vacationstart, term } = value;
  if (kind === "phone" && typeof phone === "string" && /^\+?[\d-]{5,20}$/.test(phone)) return { phone };
  if (kind === "site" && text(url, 300) && /^https?:\/\/[^\s]+$/i.test(url)) {
    try { if (new URL(url).hostname) return { url }; } catch { return null; }
  }
  if (kind === "term") {
    const day = new Date(startdata + "T00:00:00Z");
    if (text(term, 40) && /^20\d\d-\d\d-\d\d$/.test(startdata) && day.getUTCDay() === 1 &&
        day.toISOString().slice(0, 10) === startdata && Number.isInteger(weekcount) && weekcount >= 1 &&
        weekcount <= 36 && Number.isInteger(vacationstart) && vacationstart >= 1 && vacationstart <= weekcount)
      return { term, shortName: term, startdata, weekcount, vacationstart };
  }
  if (Number.isFinite(latitude) && Math.abs(latitude) <= 90 && Number.isFinite(longitude) && Math.abs(longitude) <= 180) {
    if (kind === "map" && text(name, 100)) return { name, latitude, longitude };
    if (kind === "life" && text(address, 150)) return { address, latitude, longitude };
  }
  return null;
}

exports.main = async (event = {}) => {
  const { OPENID } = cloud.getWXContext();
  if (!OPENID) return { code: 2, message: "请在微信内打开" };
  const { action, kind, key, note, source, id } = event;
  try {
    if (action === "list") {
      const data = [];
      for (;;) {
        const page = await records.orderBy("_id", "asc").skip(data.length).limit(100).get();
        data.push(...page.data);
        if (page.data.length < 100) break;
      }
      return { code: 0, data };
    }
    if (action === "report") {
      if (!["map","life","phone","site","term","other"].includes(kind) || !text(key,100) ||
        !text(note,400) || note.trim().length < 4 || !text(event.title,120)) return invalid;
      const token = hash(OPENID + ":" + Math.floor(Date.now()/60000));
      const existing = await reports.where({ _id: token }).limit(1).get();
      if (existing.data.length) return { code: 3, message: "提交过于频繁，请稍后再试" };
      await reports.add({ data: { _id: token, kind, key, title: event.title, note: note.trim(), pending: true, created: Date.now() } });
      return { code: 0 };
    }
    const admin = await db.collection("admins").where({ openid: OPENID }).limit(1).get();
    if (!admin.data.length) return { code: 2, message: "仅管理员可操作" };
    if (action === "inbox") {
      const { data } = await reports.where({ pending: true }).orderBy("created", "asc").limit(50).get();
      return { code: 0, data };
    }
    if (action === "close" && typeof id === "string" && /^[a-f0-9]{32}$/.test(id)) {
      await reports.doc(id).update({ data: { pending: false, closed: Date.now() } });
      return { code: 0 };
    }
    if (!text(key,100)) return invalid;
    const record = records.doc(hash(kind + ":" + key));
    if (action === "reset") {
      await record.remove();
      return { code: 0 };
    }
    const value = validate(kind, event.value);
    if (action !== "save" || !value || !text(source,120) || (kind === "term" && key !== value.term)) return invalid;
    await record.set({ data: { kind, key, value, source: source.trim(), updated: Date.now() } });
    return { code: 0 };
  } catch {
    return { code: -1, message: "服务暂不可用，请稍后再试" };
  }
};
