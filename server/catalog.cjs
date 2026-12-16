// 生成 server/catalog.json：打包 src/config/campus.ts 后取 mergeCampus([]) 的合并结果。
// 用法：node server/catalog.cjs [输出路径]（默认写到本脚本同目录的 catalog.json）
const esbuild = require("esbuild");
const fs = require("fs");
const path = require("path");

const SERVER_DIR = __dirname;
const REPO_ROOT = path.resolve(SERVER_DIR, "..");
const ENTRY = path.join(REPO_ROOT, "src", "config", "campus.ts");
const DEFAULT_OUT = path.join(SERVER_DIR, "catalog.json");

function buildCatalog() {
  const result = esbuild.buildSync({
    entryPoints: [ENTRY],
    absWorkingDir: REPO_ROOT,
    platform: "node",
    bundle: true,
    write: false,
  });
  if (result.outputFiles.length !== 1) {
    throw new Error(`esbuild 应产出 1 个文件，实际 ${result.outputFiles.length} 个`);
  }
  const mod = {};
  new Function("module", result.outputFiles[0].text)(mod);
  if (!mod.exports || typeof mod.exports.mergeCampus !== "function") {
    throw new Error("打包结果缺少 mergeCampus 导出");
  }
  const c = mod.exports.mergeCampus([]);
  return {
    phone: c.phones.map(({name, phone}) => [name, name, {phone}]),
    map: c.buildings.map(({id, name, latitude, longitude}) => [String(id), name, {name, latitude, longitude}]),
    life: c.life.map(({name, address, latitude, longitude}) => [name, name, {address, latitude, longitude}]),
    site: c.sites.flatMap(g => g.items.map(({name, url}) => [name, name, {url}])),
    term: c.terms.map(({term, startdata, weekcount, vacationstart}) => [term, term, {term, startdata, weekcount, vacationstart}]),
  };
}

function writeAtomic(outPath, text) {
  fs.mkdirSync(path.dirname(outPath), {recursive: true});
  let mode = null;
  try {
    mode = fs.statSync(outPath).mode & 0o777;
  } catch {}
  const tmpPath = `${outPath}.tmp-${process.pid}`;
  try {
    fs.writeFileSync(tmpPath, text);
    if (mode !== null) fs.chmodSync(tmpPath, mode);
    fs.renameSync(tmpPath, outPath);
  } catch (err) {
    try {
      fs.rmSync(tmpPath, {force: true});
    } catch {}
    throw err;
  }
}

function main() {
  const outPath = process.argv[2] ? path.resolve(process.argv[2]) : DEFAULT_OUT;
  const data = buildCatalog();
  writeAtomic(outPath, JSON.stringify(data));
  console.log(`已生成 ${outPath}`);
}

try {
  main();
} catch (err) {
  console.error(`catalog 生成失败: ${err && err.message ? err.message : err}`);
  process.exitCode = 1;
}
