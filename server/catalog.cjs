const esbuild = require("esbuild");
const fs = require("fs");
const {outputFiles} = esbuild.buildSync({entryPoints:["src/config/campus.ts"],platform:"node",bundle:true,write:false});
const mod = {};
new Function("module",outputFiles[0].text)(mod);
const c=mod.exports.mergeCampus([]);
const data={
  phone:c.phones.map(({name,phone})=>[name,name,{phone}]),
  map:c.buildings.map(({id,name,latitude,longitude})=>[String(id),name,{name,latitude,longitude}]),
  life:c.life.map(({name,address,latitude,longitude})=>[name,name,{address,latitude,longitude}]),
  site:c.sites.flatMap(g=>g.items.map(({name,url})=>[name,name,{url}])),
  term:c.terms.map(({term,startdata,weekcount,vacationstart})=>[term,term,{term,startdata,weekcount,vacationstart}])
};
fs.writeFileSync("server/catalog.json",JSON.stringify(data))
