import datetime as dt
import hashlib
import io
import json

import os
import re
import secrets
import sqlite3
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import urlopen

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from PIL import Image, ImageOps

from migrations import migrate

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse({"detail":"请检查填写内容"}, status_code=422)
root = Path(os.getenv("USTL_DATA", "/var/lib/ustl-helper"))
base = os.getenv("USTL_URL", "https://ustl.fwyl.asia").rstrip("/")
admins = set(os.getenv("USTL_ADMINS", "").split(",")) - {""}
secret = os.getenv("WX_SECRET", "")
panel = os.getenv("PANEL_KEY", "")
PANEL_KEY_MIN_LENGTH = 32

def panel_key_is_weak(value):
    """非空 PANEL_KEY 过短或字符种类过少时视为弱值；空值保持允许（console 登录不可用）。"""
    if not value:
        return False
    return len(value) < PANEL_KEY_MIN_LENGTH or len(set(value)) < 8

def panel_key_warning(value):
    """返回弱 PANEL_KEY 告警文本；不包含传入的 key 值，强值或空值返回空串。"""
    if not panel_key_is_weak(value):
        return ""
    return (
        "[ustl-helper] 警告：PANEL_KEY 强度不足"
        f"（建议至少 {PANEL_KEY_MIN_LENGTH} 位且包含足够多不同字符，"
        "可用 openssl rand -hex 32 生成）；弱密钥可能被在线猜解，请尽快轮换。"
    )

def warn_weak_panel_key(value, stream=None):
    message = panel_key_warning(value)
    if message:
        print(message, file=stream if stream is not None else sys.stderr)
    return message

warn_weak_panel_key(panel)
Image.MAX_IMAGE_PIXELS = 12000000

@contextmanager
def database():
    db = sqlite3.connect(root / "campus.db", timeout=8)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()

def init():
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "campus.db", timeout=8)
    try:
        migrate(db)
    finally:
        db.close()
init()

def today():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()

def require(ok, message="请检查填写内容", status=400):
    if not ok:
        raise HTTPException(status, message)

def field(d, name, size=100, optional=False):
    v = d.get(name, "")
    require(isinstance(v, str) and len(v) <= size and (optional or v.strip()))
    return v.strip()

def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()

def identity(db, request):
    raw = request.headers.get("authorization","")
    token = raw[7:] if raw.startswith("Bearer ") else ""
    if panel and secrets.compare_digest(token.encode(),panel.encode()):
        return "console", True
    row = db.execute("SELECT uid FROM sessions WHERE token=? AND expiry>?",(digest(token),time.time())).fetchone()
    uid = row[0] if row else ""
    return uid, bool(uid and (uid in admins or db.execute("SELECT 1 FROM managers WHERE uid=?",(uid,)).fetchone()))

def ok(data=None, **extra):
    return {"code":0,"data":data,**extra}

def fetch(url):
    with urlopen(url,timeout=5) as res:
        return json.load(res)

@app.get("/health")
def health():
    with database() as db:
        db.execute("SELECT 1 FROM records LIMIT 1")
    return {"status":"ok","wechatConfigured":bool(secret)}

@app.post("/api/login")
def login(body:dict):
    require(secret,"微信登录尚未配置",503)
    params = urlencode(dict(appid="wxe9892702f2a9a5a8",secret=secret,js_code=field(body,"code",256),grant_type="authorization_code"))
    try:
        uid=fetch("https://api.weixin.qq.com/sns/jscode2session?"+params).get("openid")
    except Exception:
        raise HTTPException(502,"微信登录暂不可用") from None
    require(uid,"登录凭证无效",401)
    token=secrets.token_urlsafe(32)
    with database() as db:
        db.execute("DELETE FROM sessions WHERE expiry<=?",(time.time(),))
        db.execute("INSERT INTO sessions VALUES(?,?,?)",(digest(token),uid,time.time()+86400))
    return ok(openid=uid,token=token)

def validate(kind,v):
    require(isinstance(v,dict))
    if kind=="phone":
        phone=field(v,"phone",20)
        require(re.fullmatch(r"\+?[0-9-]{5,20}",phone))
        return dict(phone=phone)
    if kind=="site":
        url=field(v,"url",300)
        try:
            u=urlparse(url)
            host=u.hostname
        except ValueError:
            raise HTTPException(400,"网址格式错误") from None
        require(u.scheme in ("http","https") and host and not u.username and not u.password)
        return dict(url=url)
    if kind in ("map","life"):
        label="name" if kind=="map" else "address"
        lat,lon=v.get("latitude"),v.get("longitude")
        require(all(type(x) in (int,float) and abs(x)<=m for x,m in [(lat,90),(lon,180)]))
        return {label:field(v,label,150),"latitude":lat,"longitude":lon}
    if kind=="term":
        start=field(v,"startdata",10)
        try:
            day=dt.date.fromisoformat(start)
        except ValueError:
            raise HTTPException(400,"日期格式错误")
        a,b=v.get("weekcount"),v.get("vacationstart")
        require(day.weekday()==0 and type(a)==type(b)==int and 1<=b<=a<=36)
        name=field(v,"term",40)
        return dict(term=name,shortName=name,startdata=start,weekcount=a,vacationstart=b)
    raise HTTPException(400,"不支持的类别")

def campus(db,d,uid,admin):
    action=d.get("action")
    if action=="list":
        return ok([json.loads(r[0]) for r in db.execute("SELECT body FROM records")])
    if action=="report":
        require(uid,"请先登录",401)
        note=field(d,"note",400)
        require(len(note)>=4)
        entry=dict(kind=field(d,"kind"),key=field(d,"key"),title=field(d,"title",120),note=note)
        require(entry["kind"] in ("phone","site","map","life","term","other"))
        now=int(time.time())
        db.execute("BEGIN IMMEDIATE")
        require(not db.execute("SELECT 1 FROM reports WHERE uid=? AND created>?",(uid,now-60)).fetchone(),"请稍后再提交",429)
        db.execute("INSERT INTO reports(id,uid,created,body) VALUES(?,?,?,?)",(secrets.token_hex(16),uid,now,json.dumps(entry)))
        return ok()
    require(admin,"仅限管理员",403)
    if action=="inbox":
        return ok([dict(json.loads(r["body"]),_id=r["id"],created=r["created"]*1000) for r in db.execute("SELECT * FROM reports WHERE pending=1 ORDER BY created LIMIT 50")])
    if action=="close":
        require(db.execute("UPDATE reports SET pending=0 WHERE id=?",(field(d,"id"),)).rowcount)
        return ok()
    kind,key=field(d,"kind"),field(d,"key")
    if action=="reset":
        db.execute("DELETE FROM records WHERE kind=? AND name=?",(kind,key))
        return ok()
    require(action=="save")
    v=validate(kind,d.get("value"))
    require(kind!="term" or key==v["term"])
    data=dict(kind=kind,key=key,value=v,source=field(d,"source",120),updated=int(time.time()*1000))
    db.execute("INSERT OR REPLACE INTO records VALUES(?,?,?)",(kind,key,json.dumps(data)))
    return ok()

def posts(db,d):
    category=field(d,"category",30,True)
    rows=db.execute("SELECT id,body FROM posts ORDER BY pinned DESC,stamp DESC")
    data=[dict(json.loads(r[1]),_id=r[0]) for r in rows]
    return [p for p in data if category in ("","全部",p.get("category"))][:50]

def edit_post(db,d):
    action=d.get("action")
    if action=="delete":
        require(db.execute("DELETE FROM posts WHERE id=?",(field(d,"id"),)).rowcount)
        return ok()
    doc=d.get("doc")
    require(isinstance(doc,dict) and action in ("add","update"))
    body={k:field(doc,k,n,k in ("date","content","url")) for k,n in dict(title=100,summary=500,category=30,source=120,date=30,content=6000,url=500).items()}
    require(not body["url"] or body["url"].startswith("/pages/"),"仅支持小程序内路径")
    body.update(isTop=bool(doc.get("isTop")),type="announcement",date=body["date"] or str(today()))
    key=secrets.token_hex(16) if action=="add" else field(d,"id")
    if action=="update":
        require(db.execute("SELECT 1 FROM posts WHERE id=?",(key,)).fetchone())
    db.execute("INSERT OR REPLACE INTO posts VALUES(?,?,?,?)",(key,body["isTop"],time.time(),json.dumps(body)))
    return ok()

def stats(db,d,uid,admin):
    action=d.get("action")
    if action in ("track","pageView"):
        require(uid,"请先登录",401)
        page=field(d,"page") if action=="pageView" else ""
        db.execute("INSERT INTO visits VALUES(?,?,?,1) ON CONFLICT(day,uid,page) DO UPDATE SET hits=hits+1",(str(today()),digest(uid),page))
        return ok()
    require(admin,"仅限管理员",403)
    if action=="pageStats":
        return ok([dict(r) for r in db.execute("SELECT page,sum(hits) pv,count(distinct uid) uv FROM visits WHERE page!='' GROUP BY page ORDER BY pv DESC")])
    def count(days):
        return db.execute("SELECT count(distinct uid) FROM visits WHERE day>=?",(str(today()-dt.timedelta(days=days-1)),)).fetchone()[0]
    trend=[dict(r) for r in db.execute("SELECT day,count(distinct uid) uv FROM visits GROUP BY day ORDER BY day DESC LIMIT 30")]
    return ok(dict(totalUsers=count(100000),dau=count(1),wau=count(7),mau=count(30),date=str(today()),trend=trend))

@app.post("/api/upload")
def upload(request:Request,file:UploadFile,avatar:bool=False):
    with database() as db:
        uid,_=identity(db,request)
        require(uid,"请先登录",401)
        require(db.execute("SELECT count(*) FROM photos WHERE uid=? AND stamp>?",(uid,time.time()-86400)).fetchone()[0]<10,"今日上传已达上限",429)
        raw=file.file.read(5*1024*1024+1)
        require(len(raw)<=5*1024*1024,"图片不能超过5MB")
        try:
            image=Image.open(io.BytesIO(raw),formats=["JPEG","PNG","WEBP"])
            if image.width*image.height>12000000:
                raise ValueError()
            image.thumbnail((1600,1600))
            out=io.BytesIO()
            ImageOps.exif_transpose(image).convert("RGB").save(out,"JPEG",quality=85)
        except Exception:
            raise HTTPException(400,"无法处理图片")
        key=secrets.token_hex(24)
        db.execute("BEGIN IMMEDIATE")
        require(db.execute("SELECT count(*) FROM photos WHERE uid=? AND stamp>?",(uid,time.time()-86400)).fetchone()[0]<10,"今日上传已达上限",429)
        db.execute("DELETE FROM photos WHERE status='draft' AND stamp<?",(time.time()-86400,))
        db.execute("INSERT INTO photos VALUES(?,?,?,?,?,?,0,?)",(key,uid,time.time(),"avatar" if avatar else "draft","","",out.getvalue()))
        if avatar:
            # 新头像插入成功后再清理本人旧头像；插入失败时不会执行清理且事务回滚
            db.execute("DELETE FROM photos WHERE uid=? AND status='avatar' AND id<>?",(uid,key))
        return ok(fileID=base+"/media/"+key)

@app.get("/media/{key}")
def media(key:str,request:Request):
    with database() as db:
        uid,admin=identity(db,request)
        row=db.execute("SELECT * FROM photos WHERE id=?",(key,)).fetchone()
        require(row and (row["status"] in ("approved","avatar") or admin or (uid and uid==row["uid"])),"图片不存在",404)
        return Response(row["image"],media_type="image/jpeg",headers={"Cache-Control":"private, no-store"})

def photos(db,d,uid,admin):
    a=d.get("action")
    if a=="submit":
        require(uid,"请先登录",401)
        key=field(d,"image",300).split("/")[-1]
        require(db.execute("UPDATE photos SET status='pending',caption=?,author=? WHERE id=? AND uid=? AND status='draft'",(field(d,"caption",300,True),field(d,"author",50,True),key,uid)).rowcount)
        return ok()
    if a!="listApproved":
        require(admin,"仅限管理员",403)
    if a in ("listApproved","listPending"):
        status="approved" if a=="listApproved" else "pending"
        limit,skip=d.get("limit",50),d.get("skip",0)
        require(type(limit)==type(skip)==int and 1<=limit<=50 and 0<=skip<=100000)
        rows=db.execute("SELECT id _id,caption,author,status,featured,stamp*1000 createTime FROM photos WHERE status=? ORDER BY featured DESC,stamp DESC LIMIT ? OFFSET ?",(status,limit,skip))
        return ok([dict(r,image=base+"/media/"+r["_id"]) for r in rows])
    key=field(d,"id")
    if a=="reject":
        result=db.execute("DELETE FROM photos WHERE id=? AND status IN ('approved','pending')",(key,))
    elif a=="delete":
        result=db.execute("DELETE FROM photos WHERE id=? AND status IN ('approved','pending','avatar')",(key,))
    elif a=="approve":
        result=db.execute("UPDATE photos SET status='approved' WHERE id=? AND status='pending'",(key,))
    elif a=="setFeatured":
        result=db.execute("UPDATE photos SET featured=? WHERE id=? AND status='approved'",(bool(d.get("featured")),key))
    else:
        raise HTTPException(400,"未知操作")
    require(result.rowcount)
    return ok()

weather_cache={}
def weather():
    if weather_cache.get("until",0)>time.time():
        return ok(weather_cache["value"])
    try:
        result=fetch("https://api.open-meteo.com/v1/forecast?latitude=41.104&longitude=123.062&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m,wind_direction_10m,is_day,precipitation&daily=weather_code,temperature_2m_max,temperature_2m_min&timezone=Asia%2FShanghai")
        now,daily=result["current"],result["daily"]
        def sky(code):
            if code==0: return "晴"
            if code<=2: return "多云"
            if code==3: return "阴"
            if code<50: return "雾"
            if 70<=code<80 or code in (85,86): return "雪"
            return "雷雨" if code>=95 else "雨"
        forecast=[dict(date=day,sky=sky(daily["weather_code"][i]),min=round(daily["temperature_2m_min"][i]),max=round(daily["temperature_2m_max"][i])) for i,day in enumerate(daily["time"])]
        data=dict(sky=sky(now["weather_code"]),temp=round(now["temperature_2m"]),feelsLike=round(now["apparent_temperature"]),humidity=now["relative_humidity_2m"],windDir=["北","东北","东","东南","南","西南","西","西北"][round(now["wind_direction_10m"]/45)%8]+"风",windScale=str(round(now["wind_speed_10m"]))+" km/h",future=forecast,min=forecast[0]["min"],max=forecast[0]["max"],isDay=bool(now["is_day"]),precipitation=now["precipitation"],rainProb=0)
        weather_cache.update(value=data,until=time.time()+900)
        return ok(data)
    except Exception:
        raise HTTPException(503,"天气暂不可用") from None

@app.get("/manage")
def manage():
    return FileResponse(Path(__file__).with_name("manage.html"),headers={"Cache-Control":"no-store","X-Frame-Options":"DENY","Referrer-Policy":"no-referrer"})

@app.post("/api/{name}")
def api(name:str,body:dict,request:Request):
    if name=="weather":
        return weather()
    with database() as db:
        uid,admin=identity(db,request)
        if name=="checkAdmin": return ok(isAdmin=admin,openid=uid)
        if name=="campus": return campus(db,body,uid,admin)
        if name=="userStats": return stats(db,body,uid,admin)
        if name=="newsFetch": return ok(posts(db,body))
        if name=="photoManage": return photos(db,body,uid,admin)
        if name=="homeAggregate":
            images=photos(db,{"action":"listApproved","limit":5},uid,admin)["data"]
            return ok(dict(swiper=[p for p in images if p["featured"]],post=next(iter(posts(db,{})),None)))
        if name=="getExams": return ok([dict(r) for r in db.execute("SELECT name,month,day FROM exams ORDER BY sort,name")])
        if name=="resolveFiles":
            items=body.get("list",[])
            require(isinstance(items,list) and all(isinstance(x,str) for x in items))
            return ok(["" for _ in items])
        require(admin,"仅限管理员",403)
        if name=="postManage": return edit_post(db,body)
        if name=="managers":
            require(uid=="console","仅限站点管理者",403)
            if body.get("action") in ("add","delete"):
                target=field(body,"uid")
                require(re.fullmatch(r"[a-zA-Z0-9_-]{20,64}",target))
                db.execute("INSERT OR IGNORE INTO managers VALUES(?)" if body["action"]=="add" else "DELETE FROM managers WHERE uid=?",(target,))
            return ok([r[0] for r in db.execute("SELECT uid FROM managers")])
        raise HTTPException(404,"未实现的接口")

@app.post("/api/admin/catalog")
def catalog(request:Request):
    with database() as db:
        require(identity(db,request)[1],"仅限管理员",403)
    return ok(json.loads(Path(__file__).with_name("catalog.json").read_text()))
