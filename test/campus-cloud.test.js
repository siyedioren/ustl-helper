const mockRecords = new Map();
const mockReports = new Map();
let mockAdmin = false;
jest.mock("wx-server-sdk", () => ({
  init: () => {},
  getWXContext: () => ({OPENID:"test"}),
  database: () => ({
    collection(name) {
      const rows = name === "campus_records" ? mockRecords : mockReports;
      let condition = {};
      const q = {
        where(c) { condition = c; return q; },
        limit(){return q;}, orderBy(){return q;}, skip(){return q;},
        async get() {
          if (name === "admins") return {data:mockAdmin ? [{}] : []};
          return {data:[...rows.values()].filter(row => Object.keys(condition).every(k=>condition[k]===row[k]))};
        },
        async add({data}) {rows.set(data._id,data);},
        doc(id) {return {
          set:async ({data})=>rows.set(id,data),
          remove:async ()=>rows.delete(id),
          update:async ({data})=>Object.assign(rows.get(id),data),
        };}
      };
      return q;
    }
  })
}), {virtual:true});
const { main } = require("../cloudfunctions/campus");
const data = {kind:"map",key:"3",title:"测试地点",note:"位置标记错误"};
beforeEach(()=>{ mockAdmin=false; mockRecords.clear(); mockReports.clear(); });
test("纠错仅进入待核实队列，不能写入公共数据",async()=>{
  expect((await main({...data,action:"report"})).code).toBe(0);
  expect((await main({...data,action:"report"})).code).toBe(3);
  expect((await main({action:"list"})).data).toEqual([]);
  mockAdmin=true;
  const {data:[ticket]}=await main({action:"inbox"});
  expect(ticket.note).toBe(data.note);
  await main({action:"close",id:ticket._id});
  expect((await main({action:"inbox"})).data).toEqual([]);
});
test.each(["inbox","save","reset","close"])("普通用户不能执行 %s",async action=>{
  expect((await main({...data,action})).code).toBe(2);
});
test("核实来源后发布和撤销，不保存额外字段",async()=>{
  mockAdmin=true;
  const change={...data,action:"save",value:{latitude:41,longitude:123,name:"测试地点",other:1}};
  expect((await main(change)).code).toBe(1);
  expect((await main({...change,source:"实地核对"})).code).toBe(0);
  expect((await main({action:"list"})).data[0].value.other).toBeUndefined();
  await main({...data,action:"reset"});
  expect(mockRecords.size).toBe(0);
});
test("拒绝无效学期和超出范围的坐标",async()=>{
  mockAdmin=true;
  const save=value=>main({action:"save",key:"示例",kind:"term",source:"校历",value});
  const term={term:"示例",startdata:"2026-03-02",weekcount:20,vacationstart:18};
  expect((await save({...term,startdata:"2026-03-03"})).code).toBe(1);
  expect((await save({...term,vacationstart:21})).code).toBe(1);
  expect((await save(term)).code).toBe(0);
  expect((await main({...data,action:"save",source:"实测",value:{latitude:100,longitude:123,name:"测试"}})).code).toBe(1);
});
