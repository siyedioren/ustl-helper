import datetime as dt
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

tmp = tempfile.TemporaryDirectory()
TEST_PANEL_KEY = "test-only-panel-key-0123456789abcdef0123456789abcdef"
os.environ.update(
    USTL_DATA=tmp.name,
    USTL_URL="https://ustl.test",
    PANEL_KEY=TEST_PANEL_KEY,
    WX_SECRET="mock",
    USTL_ADMINS="admin_uid_0000000000000000",
)
from fastapi.testclient import TestClient
import app as appmod
from app import app, Image

c = TestClient(app)
admin = {"Authorization": "Bearer " + TEST_PANEL_KEY}
ADMIN_UID = "admin_uid_0000000000000000"


def post(name, headers=None, **kw):
    return c.post("/api/" + name, json=kw, headers=headers)


def png_bytes(size=(4, 4), color=(200, 10, 10), fmt="PNG", mode="RGB"):
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, fmt)
    return buf.getvalue()


def weather_payload(code=0, temp=12.4, feels=10.6, humidity=55, wind=10.4,
                    direction=90, is_day=1, precip=0.0, daily_codes=None,
                    mins=None, maxs=None, times=None):
    return {
        "current": {
            "temperature_2m": temp,
            "relative_humidity_2m": humidity,
            "apparent_temperature": feels,
            "weather_code": code,
            "wind_speed_10m": wind,
            "wind_direction_10m": direction,
            "is_day": is_day,
            "precipitation": precip,
        },
        "daily": {
            "weather_code": daily_codes or [3, 95],
            "temperature_2m_min": mins or [1.6, 2.2],
            "temperature_2m_max": maxs or [5.2, 8.0],
            "time": times or ["2026-01-01", "2026-01-02"],
        },
    }


class Base(unittest.TestCase):
    def setUp(self):
        with appmod.database() as db:
            for table in ("sessions", "records", "reports", "posts", "photos", "visits", "managers"):
                db.execute(f"DELETE FROM {table}")
        appmod.weather_cache.clear()

    def login(self, openid, code="mock-code"):
        with patch("app.fetch", return_value={"openid": openid}):
            r = post("login", code=code)
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["code"], 0)
        self.assertEqual(data["openid"], openid)
        self.assertTrue(data["token"])
        return {"Authorization": "Bearer " + data["token"]}

    def upload(self, headers, data=None, filename="pic.png", content_type="image/png", query=""):
        if data is None:
            data = png_bytes()
        return c.post("/api/upload" + query, headers=headers,
                      files={"file": (filename, data, content_type)})

    def submit_photo(self, headers, caption="说明", author="作者"):
        r = self.upload(headers)
        self.assertEqual(r.status_code, 200, r.text)
        file_id = r.json()["fileID"]
        key = file_id.rsplit("/", 1)[-1]
        s = post("photoManage", headers, action="submit", image=file_id, caption=caption, author=author)
        self.assertEqual(s.status_code, 200, s.text)
        return key, file_id

    def approved_photo(self, headers, caption="说明", author="作者"):
        key, file_id = self.submit_photo(headers, caption, author)
        a = post("photoManage", admin, action="approve", id=key)
        self.assertEqual(a.status_code, 200, a.text)
        return key, file_id


class Test(Base):
    def test_auth(self):
        for op in ("reset", "inbox", "save", "close"):
            self.assertEqual(post("campus", action=op).status_code, 403)
        self.assertEqual(post("campus", action="report").status_code, 401)
        self.assertEqual(post("managers").status_code, 403)

    def test_campus(self):
        fields = dict(kind="phone", key="维修")
        self.assertEqual(post("campus", admin, action="save", value={"phone": "bad"}, source="测试", **fields).status_code, 400)
        self.assertTrue(post("campus", admin, action="save", value={"phone": "12345"}, source="测试", **fields).is_success)
        self.assertEqual(post("campus", action="list").json()["data"][0]["value"]["phone"], "12345")
        self.assertTrue(post("campus", admin, action="reset", **fields).is_success)

    def test_posts(self):
        doc = dict(title="测试", source="学校", category="通知", summary="摘要")
        self.assertEqual(post("postManage", action="add", doc=doc).status_code, 403)
        self.assertTrue(post("postManage", admin, action="add", doc=doc).is_success)
        key = post("homeAggregate").json()["data"]["post"]["_id"]
        self.assertTrue(post("postManage", admin, action="delete", id=key).is_success)

    @patch("app.fetch", return_value={"openid": "mock_user_for_preview_123"})
    def test_user(self, _):
        token = post("login", code="test").json()["token"]
        u = {"Authorization": "Bearer " + token}
        report = dict(action="report", title="测试", key="1", kind="map", note="测试位置更新")
        self.assertTrue(post("campus", u, **report).is_success)
        self.assertEqual(post("campus", u, **report).status_code, 429)
        ticket = post("campus", admin, action="inbox").json()["data"][0]
        self.assertTrue(post("campus", admin, action="close", id=ticket["_id"]).is_success)
        post("userStats", u, action="track")
        self.assertEqual(post("userStats", admin, action="stats").json()["data"]["dau"], 1)
        buf = io.BytesIO()
        Image.new("RGB", (3, 3)).save(buf, "PNG")
        image = c.post("/api/upload", headers=u, files={"file": ("pic.png", buf.getvalue(), "image/png")}).json()["fileID"]
        self.assertTrue(post("photoManage", u, action="submit", image=image).is_success)
        self.assertEqual(c.get(image).status_code, 404)
        self.assertTrue(post("photoManage", admin, action="approve", id=image.split("/")[-1]).is_success)
        self.assertEqual(c.get(image).status_code, 200)
        self.assertTrue(post("photoManage", admin, action="listApproved").json()["data"])


class TestAuth(Base):
    def test_panel_key_strength_warning_does_not_leak_value(self):
        weak_values = ["test-only", "short-secret-value", "a" * 40]
        for value in weak_values:
            self.assertTrue(appmod.panel_key_is_weak(value), value)
            message = appmod.panel_key_warning(value)
            self.assertTrue(message, value)
            self.assertNotIn(value, message)
            stream = io.StringIO()
            self.assertEqual(appmod.warn_weak_panel_key(value, stream), message)
            output = stream.getvalue()
            self.assertIn("PANEL_KEY", output)
            self.assertIn("强度不足", output)
            self.assertNotIn(value, output)
        strong = "0123456789abcdef0123456789abcdef"
        self.assertFalse(appmod.panel_key_is_weak(strong))
        self.assertEqual(appmod.panel_key_warning(strong), "")
        stream = io.StringIO()
        self.assertEqual(appmod.warn_weak_panel_key(strong, stream), "")
        self.assertEqual(stream.getvalue(), "")
        self.assertFalse(appmod.panel_key_is_weak(""))
        self.assertEqual(appmod.panel_key_warning(""), "")
        stream = io.StringIO()
        self.assertEqual(appmod.warn_weak_panel_key("", stream), "")
        self.assertEqual(stream.getvalue(), "")
        # 当前测试 fixture 使用的是强值，导入时不应产生告警
        self.assertFalse(appmod.panel_key_is_weak(appmod.panel))
        self.assertEqual(appmod.panel_key_warning(appmod.panel), "")

    def test_startup_warns_for_weak_panel_key_without_leaking_value(self):
        weak = "weak-startup-panel-key"
        with tempfile.TemporaryDirectory() as data_dir:
            env = dict(os.environ, USTL_DATA=data_dir, PANEL_KEY=weak)
            proc = subprocess.run(
                [sys.executable, "-c", "import app"],
                cwd=Path(__file__).parent,
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("PANEL_KEY", proc.stderr)
        self.assertIn("强度不足", proc.stderr)
        self.assertNotIn(weak, proc.stderr)

    def test_empty_panel_key_keeps_console_disabled_and_openid_admin_works(self):
        adm = self.login(ADMIN_UID)
        with patch.object(appmod, "panel", ""):
            res = post("checkAdmin", admin)
            self.assertEqual((res.json()["isAdmin"], res.json()["openid"]), (False, ""))
            self.assertEqual(post("managers", admin).status_code, 403)
            res = post("checkAdmin", adm)
            self.assertEqual((res.json()["isAdmin"], res.json()["openid"]), (True, ADMIN_UID))
            self.assertEqual(post("photoManage", adm, action="listPending").status_code, 200)

    def test_login_success_and_wechat_request(self):
        with patch("app.fetch", return_value={"openid": "openid_1", "session_key": "x"}) as fetch:
            r = post("login", code="wx-code")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["code"], 0)
        self.assertEqual(body["openid"], "openid_1")
        self.assertTrue(body["token"])
        self.assertIsNone(body["data"])
        self.assertEqual(fetch.call_count, 1)
        url = fetch.call_args[0][0]
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        self.assertEqual(parsed.hostname, "api.weixin.qq.com")
        self.assertEqual(parsed.path, "/sns/jscode2session")
        self.assertEqual(qs["js_code"], ["wx-code"])
        self.assertEqual(qs["secret"], ["mock"])
        self.assertEqual(qs["grant_type"], ["authorization_code"])
        self.assertTrue(qs["appid"][0])

    def test_login_code_validation(self):
        with patch("app.fetch") as fetch:
            self.assertEqual(post("login").status_code, 400)
            self.assertEqual(post("login", code="").status_code, 400)
            self.assertEqual(post("login", code="   ").status_code, 400)
            self.assertEqual(post("login", code="x" * 257).status_code, 400)
            self.assertEqual(post("login", code=123).status_code, 400)
            fetch.assert_not_called()

    def test_login_not_configured(self):
        with patch.object(appmod, "secret", ""):
            with patch("app.fetch") as fetch:
                r = post("login", code="wx-code")
                self.assertEqual(r.status_code, 503)
                self.assertEqual(r.json()["detail"], "微信登录尚未配置")
                fetch.assert_not_called()

    def test_login_wechat_failures(self):
        with patch("app.fetch", side_effect=OSError("network down")):
            r = post("login", code="wx-code")
            self.assertEqual(r.status_code, 502)
            self.assertEqual(r.json()["detail"], "微信登录暂不可用")
        with patch("app.fetch", return_value={"errcode": 40029, "errmsg": "invalid code"}):
            r = post("login", code="wx-code")
            self.assertEqual(r.status_code, 401)
            self.assertEqual(r.json()["detail"], "登录凭证无效")
        with patch("app.fetch", return_value=["not", "a", "dict"]):
            r = post("login", code="wx-code")
            self.assertEqual(r.status_code, 502)

    def test_login_creates_hashed_session_and_cleans_expired(self):
        with appmod.database() as db:
            db.execute("INSERT INTO sessions VALUES(?,?,?)", ("expired-token-hash", "old", int(time.time()) - 1))
        u = self.login("openid_session")
        token = u["Authorization"].split(" ", 1)[1]
        with appmod.database() as db:
            rows = db.execute("SELECT token,uid,expiry FROM sessions").fetchall()
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(row["token"], appmod.digest(token))
            self.assertNotEqual(row["token"], token)
            self.assertEqual(row["uid"], "openid_session")
            self.assertGreater(row["expiry"], time.time() + 86000)
            db.execute("UPDATE sessions SET expiry=?", (int(time.time()) - 1,))
        r = post("checkAdmin", u)
        self.assertEqual((r.json()["isAdmin"], r.json()["openid"]), (False, ""))

    def test_checkadmin_identity_variants(self):
        normal = self.login("openid_normal")
        adm = self.login(ADMIN_UID)
        r_anon = post("checkAdmin")
        self.assertEqual(r_anon.status_code, 200)
        self.assertEqual((r_anon.json()["isAdmin"], r_anon.json()["openid"]), (False, ""))
        for headers in ({"Authorization": "Bearer nope"}, {"Authorization": "Basic " + TEST_PANEL_KEY}):
            res = post("checkAdmin", headers)
            self.assertEqual((res.json()["isAdmin"], res.json()["openid"]), (False, ""))
        res = post("checkAdmin", normal)
        self.assertEqual((res.json()["isAdmin"], res.json()["openid"]), (False, "openid_normal"))
        res = post("checkAdmin", adm)
        self.assertEqual((res.json()["isAdmin"], res.json()["openid"]), (True, ADMIN_UID))
        res = post("checkAdmin", admin)
        self.assertEqual((res.json()["isAdmin"], res.json()["openid"]), (True, "console"))

    def test_health_and_manage_headers(self):
        r = c.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"status": "ok", "wechatConfigured": True})
        with patch.object(appmod, "secret", ""):
            self.assertEqual(c.get("/health").json(), {"status": "ok", "wechatConfigured": False})
        m = c.get("/manage")
        self.assertEqual(m.status_code, 200)
        self.assertIn("text/html", m.headers["content-type"])
        self.assertEqual(m.headers["cache-control"], "no-store")
        self.assertEqual(m.headers["x-frame-options"], "DENY")
        self.assertEqual(m.headers["referrer-policy"], "no-referrer")
        self.assertIn("了科小站", m.text)

    def test_docs_disabled_and_unknown_routes(self):
        for path in ("/docs", "/redoc", "/openapi.json"):
            self.assertEqual(c.get(path).status_code, 404)
        self.assertEqual(c.get("/nope").status_code, 404)
        r = post("doesNotExist", admin)
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["detail"], "未实现的接口")
        self.assertEqual(post("doesNotExist").status_code, 403)
        self.assertEqual(c.get("/api/campus").status_code, 405)
        self.assertEqual(c.post("/api/campus").status_code, 422)
        self.assertEqual(c.post("/api/login", json=[]).status_code, 422)


class TestUpload(Base):
    def test_upload_requires_login_and_file(self):
        self.assertEqual(self.upload({}).status_code, 401)
        self.assertEqual(self.upload({"Authorization": "Bearer nope"}).status_code, 401)
        u = self.login("openid_upload_auth")
        self.assertEqual(c.post("/api/upload", headers=u).status_code, 422)
        with appmod.database() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM photos").fetchone()[0], 0)

    def test_upload_rejects_non_image_and_oversize(self):
        u = self.login("openid_upload_bad")
        cases = [
            (b"not an image at all", "text/plain", "bad.txt"),
            (b"", "image/png", "empty.png"),
            (b"\x89PNG\r\n\x1a\n" + b"0" * 20, "image/png", "truncated.png"),
            (b"\x00" * (5 * 1024 * 1024 + 1), "image/png", "huge.png"),
        ]
        for data, ctype, name in cases:
            r = self.upload(u, data=data, filename=name, content_type=ctype)
            self.assertEqual(r.status_code, 400, (name, r.text))
        with appmod.database() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM photos").fetchone()[0], 0)
        huge_pixels = png_bytes(size=(4000, 4000), color=1, mode="1")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            r = self.upload(u, data=huge_pixels, filename="bomb.png")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["detail"], "无法处理图片")

    def test_upload_success_and_media_visibility(self):
        owner = self.login("openid_upload_owner")
        other = self.login("openid_upload_other")
        raw = png_bytes(size=(2000, 1000))
        r = self.upload(owner, data=raw)
        self.assertEqual(r.status_code, 200, r.text)
        file_id = r.json()["fileID"]
        key = file_id.rsplit("/", 1)[-1]
        self.assertRegex(key, r"^[a-f0-9]{48}$")
        self.assertEqual(file_id, "https://ustl.test/media/" + key)
        with appmod.database() as db:
            row = db.execute("SELECT * FROM photos WHERE id=?", (key,)).fetchone()
            self.assertEqual(row["uid"], "openid_upload_owner")
            self.assertEqual(row["status"], "draft")
            self.assertTrue(row["image"].startswith(b"\xff\xd8"))
            sent = Image.open(io.BytesIO(row["image"]))
            self.assertLessEqual(max(sent.size), 1600)
        self.assertEqual(c.get(file_id).status_code, 404)
        self.assertEqual(c.get(file_id, headers=other).status_code, 404)
        r_owner = c.get(file_id, headers=owner)
        self.assertEqual(r_owner.status_code, 200)
        self.assertEqual(r_owner.headers["content-type"], "image/jpeg")
        self.assertEqual(r_owner.headers["cache-control"], "private, no-store")
        self.assertTrue(r_owner.content.startswith(b"\xff\xd8"))
        self.assertEqual(c.get(file_id, headers=admin).status_code, 200)
        self.assertEqual(c.get("https://ustl.test/media/" + "0" * 48).status_code, 404)

    def test_upload_avatar_is_public_and_not_moderated(self):
        owner = self.login("openid_avatar")
        r = self.upload(owner, query="?avatar=true")
        self.assertEqual(r.status_code, 200, r.text)
        file_id = r.json()["fileID"]
        key = file_id.rsplit("/", 1)[-1]
        with appmod.database() as db:
            row = db.execute("SELECT status FROM photos WHERE id=?", (key,)).fetchone()
            self.assertEqual(row["status"], "avatar")
        self.assertEqual(c.get(file_id).status_code, 200)
        self.assertEqual(post("photoManage", owner, action="submit", image=file_id).status_code, 400)
        for act in ("approve", "reject"):
            self.assertEqual(post("photoManage", admin, action=act, id=key).status_code, 400)
        self.assertEqual(post("photoManage", admin, action="listApproved").json()["data"], [])
        self.assertEqual(post("photoManage", admin, action="listPending").json()["data"], [])

    def test_avatar_uploads_count_toward_daily_quota(self):
        u = self.login("openid_avatar_quota")
        data = png_bytes(size=(2, 2))
        for i in range(9):
            r = self.upload(u, data=data)
            self.assertEqual(r.status_code, 200, (i, r.text))
        r = self.upload(u, data=data, query="?avatar=true")
        self.assertEqual(r.status_code, 200, r.text)
        avatar_id = r.json()["fileID"]
        avatar_key = avatar_id.rsplit("/", 1)[-1]
        with appmod.database() as db:
            counts = {
                row[0]: row[1]
                for row in db.execute(
                    "SELECT status,count(*) FROM photos WHERE uid=? GROUP BY status",
                    ("openid_avatar_quota",),
                ).fetchall()
            }
        self.assertEqual(counts, {"draft": 9, "avatar": 1})
        for query in ("", "?avatar=true"):
            r = self.upload(u, data=data, query=query)
            self.assertEqual(r.status_code, 429, query)
            self.assertEqual(r.json()["detail"], "今日上传已达上限")
        # 超额失败不能误删已有头像
        self.assertEqual(c.get(avatar_id).status_code, 200)
        with appmod.database() as db:
            row = db.execute("SELECT status FROM photos WHERE id=?", (avatar_key,)).fetchone()
            self.assertEqual(row["status"], "avatar")
            self.assertEqual(
                db.execute("SELECT count(*) FROM photos WHERE uid=?", ("openid_avatar_quota",)).fetchone()[0],
                10,
            )

    def test_new_avatar_clears_old_avatar_only_for_same_user(self):
        u1 = self.login("openid_avatar_replace_1")
        u2 = self.login("openid_avatar_replace_2")
        other_avatar = self.upload(u2, query="?avatar=true").json()["fileID"]
        other_draft = self.upload(u2).json()["fileID"]
        own_draft = self.upload(u1).json()["fileID"]
        first_avatar = self.upload(u1, query="?avatar=true").json()["fileID"]
        first_key = first_avatar.rsplit("/", 1)[-1]
        self.assertEqual(c.get(first_avatar).status_code, 200)
        second_avatar = self.upload(u1, query="?avatar=true").json()["fileID"]
        second_key = second_avatar.rsplit("/", 1)[-1]
        self.assertNotEqual(first_key, second_key)
        self.assertEqual(c.get(first_avatar).status_code, 404)
        self.assertEqual(c.get(first_avatar, headers=u1).status_code, 404)
        self.assertEqual(c.get(first_avatar, headers=admin).status_code, 404)
        self.assertEqual(c.get(second_avatar).status_code, 200)
        self.assertEqual(c.get(other_avatar).status_code, 200)
        self.assertEqual(c.get(own_draft, headers=u1).status_code, 200)
        self.assertEqual(c.get(other_draft, headers=u2).status_code, 200)
        with appmod.database() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM photos WHERE id=?", (first_key,)).fetchone())
            rows = db.execute(
                "SELECT id,uid,status FROM photos WHERE uid=?", ("openid_avatar_replace_1",)
            ).fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual({r["status"] for r in rows}, {"draft", "avatar"})
            self.assertEqual([r["id"] for r in rows if r["status"] == "avatar"], [second_key])
            self.assertIsNotNone(
                db.execute("SELECT 1 FROM photos WHERE id=?", (own_draft.rsplit("/", 1)[-1],)).fetchone()
            )
            self.assertEqual(
                db.execute(
                    "SELECT status FROM photos WHERE id=?", (other_avatar.rsplit("/", 1)[-1],)
                ).fetchone()["status"],
                "avatar",
            )
            self.assertIsNotNone(
                db.execute("SELECT 1 FROM photos WHERE id=?", (other_draft.rsplit("/", 1)[-1],)).fetchone()
            )

    def test_failed_avatar_insert_keeps_old_avatar(self):
        u = self.login("openid_avatar_insert_fail")
        old_avatar = self.upload(u, query="?avatar=true").json()["fileID"]
        old_key = old_avatar.rsplit("/", 1)[-1]
        with patch.object(appmod.secrets, "token_hex", return_value=old_key):
            with self.assertRaises(sqlite3.IntegrityError):
                self.upload(u, query="?avatar=true")
        self.assertEqual(c.get(old_avatar).status_code, 200)
        with appmod.database() as db:
            rows = db.execute(
                "SELECT id,status FROM photos WHERE uid=?", ("openid_avatar_insert_fail",)
            ).fetchall()
            self.assertEqual([(r["id"], r["status"]) for r in rows], [(old_key, "avatar")])

    def test_upload_quota_per_user(self):
        u1 = self.login("openid_quota_1")
        u2 = self.login("openid_quota_2")
        data = png_bytes(size=(2, 2))
        for i in range(10):
            r = self.upload(u1, data=data)
            self.assertEqual(r.status_code, 200, (i, r.text))
        r = self.upload(u1, data=data)
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.json()["detail"], "今日上传已达上限")
        with appmod.database() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM photos").fetchone()[0], 10)
        self.assertEqual(self.upload(u2, data=data).status_code, 200)
        with appmod.database() as db:
            db.execute("UPDATE photos SET stamp=stamp-86401 WHERE uid=?", ("openid_quota_1",))
        self.assertEqual(self.upload(u1, data=data).status_code, 200)
        with appmod.database() as db:
            count = db.execute("SELECT count(*) FROM photos WHERE uid=?", ("openid_quota_1",)).fetchone()[0]
            self.assertEqual(count, 1)


class TestPhotos(Base):
    def test_submit_requires_login_ownership_and_valid_fields(self):
        u1 = self.login("openid_photo_1")
        u2 = self.login("openid_photo_2")
        self.assertEqual(post("photoManage", action="submit", image="x").status_code, 401)
        r = self.upload(u1)
        file_id = r.json()["fileID"]
        key = file_id.rsplit("/", 1)[-1]
        self.assertEqual(post("photoManage", u1, action="submit").status_code, 400)
        self.assertEqual(post("photoManage", u1, action="submit", image="").status_code, 400)
        self.assertEqual(post("photoManage", u1, action="submit", image="/media/" + "f" * 48).status_code, 400)
        self.assertEqual(post("photoManage", u2, action="submit", image=file_id).status_code, 400)
        self.assertEqual(post("photoManage", u1, action="submit", image=file_id, caption="x" * 301).status_code, 400)
        self.assertEqual(post("photoManage", u1, action="submit", image=file_id, author="x" * 51).status_code, 400)
        self.assertEqual(post("photoManage", u1, action="submit", image=file_id, caption=123).status_code, 400)
        ok = post("photoManage", u1, action="submit", image=file_id, caption="  校园照片  ", author="  同学  ")
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(post("photoManage", u1, action="submit", image=file_id).status_code, 400)
        with appmod.database() as db:
            row = db.execute("SELECT status,caption,author FROM photos WHERE id=?", (key,)).fetchone()
            self.assertEqual((row["status"], row["caption"], row["author"]), ("pending", "校园照片", "同学"))

    def test_moderation_flow_and_media_access(self):
        u1 = self.login("openid_mod_1")
        u2 = self.login("openid_mod_2")
        key, file_id = self.submit_photo(u1, caption="说明文字", author="作者甲")
        self.assertEqual(post("photoManage", action="listApproved").json()["data"], [])
        self.assertEqual(post("photoManage", action="listPending").status_code, 403)
        self.assertEqual(post("photoManage", u1, action="listPending").status_code, 403)
        pending = post("photoManage", admin, action="listPending")
        self.assertEqual(pending.status_code, 200)
        self.assertEqual(len(pending.json()["data"]), 1)
        item = pending.json()["data"][0]
        self.assertEqual(item["_id"], key)
        self.assertEqual(item["caption"], "说明文字")
        self.assertEqual(item["author"], "作者甲")
        self.assertEqual(item["status"], "pending")
        self.assertEqual(item["featured"], 0)
        self.assertEqual(item["image"], "https://ustl.test/media/" + key)
        self.assertIsInstance(item["createTime"], (int, float))
        self.assertGreater(item["createTime"], 1_000_000_000_000)
        self.assertEqual(c.get(file_id).status_code, 404)
        self.assertEqual(c.get(file_id, headers=u2).status_code, 404)
        self.assertEqual(c.get(file_id, headers=u1).status_code, 200)
        self.assertEqual(c.get(file_id, headers=admin).status_code, 200)
        self.assertEqual(post("photoManage", u1, action="approve", id=key).status_code, 403)
        self.assertEqual(post("photoManage", admin, action="approve", id="nope").status_code, 400)
        self.assertEqual(post("photoManage", admin, action="approve", id=key).status_code, 200)
        self.assertEqual(post("photoManage", admin, action="approve", id=key).status_code, 400)
        self.assertEqual(c.get(file_id).status_code, 200)
        listed = post("photoManage", action="listApproved").json()["data"]
        self.assertEqual([p["_id"] for p in listed], [key])
        self.assertEqual(listed[0]["status"], "approved")
        self.assertEqual(listed[0]["featured"], 0)
        self.assertEqual(post("photoManage", admin, action="listPending").json()["data"], [])
        self.assertEqual(post("photoManage", u1, action="setFeatured", id=key, featured=True).status_code, 403)
        self.assertEqual(post("photoManage", admin, action="setFeatured", id=key, featured=True).status_code, 200)
        self.assertEqual(post("photoManage", action="listApproved").json()["data"][0]["featured"], 1)
        self.assertEqual(post("photoManage", admin, action="setFeatured", id=key, featured=False).status_code, 200)
        self.assertEqual(post("photoManage", action="listApproved").json()["data"][0]["featured"], 0)
        self.assertEqual(post("photoManage", admin, action="setFeatured", id="nope", featured=True).status_code, 400)
        self.assertEqual(post("photoManage", admin, action="setFeatured", featured=True).status_code, 400)
        self.assertEqual(post("photoManage", admin, action="delete", id="nope").status_code, 400)
        self.assertEqual(post("photoManage", admin, action="delete", id=key).status_code, 200)
        self.assertEqual(c.get(file_id).status_code, 404)
        self.assertEqual(post("photoManage", admin, action="delete", id=key).status_code, 400)
        self.assertEqual(post("photoManage", action="listApproved").json()["data"], [])

    def test_admin_delete_avatar_permissions_and_media(self):
        owner = self.login("openid_avatar_delete_owner")
        other = self.login("openid_avatar_delete_other")
        file_id = self.upload(owner, query="?avatar=true").json()["fileID"]
        key = file_id.rsplit("/", 1)[-1]
        self.assertEqual(post("photoManage", action="delete", id=key).status_code, 403)
        self.assertEqual(post("photoManage", owner, action="delete", id=key).status_code, 403)
        self.assertEqual(post("photoManage", other, action="delete", id=key).status_code, 403)
        self.assertEqual(post("photoManage", admin, action="delete", id="f" * 48).status_code, 400)
        for act in ("approve", "reject", "setFeatured"):
            self.assertEqual(
                post("photoManage", admin, action=act, id=key, featured=True).status_code, 400
            )
        self.assertEqual(c.get(file_id).status_code, 200)
        self.assertEqual(post("photoManage", admin, action="delete", id=key).status_code, 200)
        self.assertEqual(c.get(file_id).status_code, 404)
        self.assertEqual(c.get(file_id, headers=owner).status_code, 404)
        self.assertEqual(c.get(file_id, headers=admin).status_code, 404)
        self.assertEqual(post("photoManage", admin, action="delete", id=key).status_code, 400)
        with appmod.database() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM photos WHERE id=?", (key,)).fetchone())
        # OpenID 管理员（非 PANEL_KEY）同样可删除头像
        openid_admin = self.login(ADMIN_UID)
        second_id = self.upload(owner, query="?avatar=true").json()["fileID"]
        second_key = second_id.rsplit("/", 1)[-1]
        self.assertEqual(
            post("photoManage", openid_admin, action="delete", id=second_key).status_code, 200
        )
        self.assertEqual(c.get(second_id).status_code, 404)

    def test_reject_draft_and_unknown_actions(self):
        u = self.login("openid_rej")
        key, _ = self.submit_photo(u)
        self.assertEqual(post("photoManage", admin, action="reject", id=key).status_code, 200)
        with appmod.database() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM photos WHERE id=?", (key,)).fetchone())
        self.assertEqual(post("photoManage", admin, action="reject", id=key).status_code, 400)
        self.assertEqual(post("photoManage", admin, action="listPending").json()["data"], [])
        r = self.upload(u)
        draft_key = r.json()["fileID"].rsplit("/", 1)[-1]
        self.assertEqual(post("photoManage", admin, action="reject", id=draft_key).status_code, 400)
        self.assertEqual(post("photoManage", admin, action="delete", id=draft_key).status_code, 400)
        self.assertEqual(post("photoManage", admin, action="approve", id=draft_key).status_code, 400)
        self.assertEqual(post("photoManage", admin, action="setFeatured", id=draft_key, featured=True).status_code, 400)
        self.assertEqual(post("photoManage", admin, action="bogus", id=draft_key).status_code, 400)
        self.assertEqual(post("photoManage", admin, action="bogus").status_code, 400)
        self.assertEqual(post("photoManage", admin, action="listPending", limit=0).status_code, 400)

    def test_list_pagination_ordering_and_validation(self):
        u = self.login("openid_list")
        keys = []
        for i in range(3):
            key, _ = self.approved_photo(u, caption=f"图{i}", author="人")
            keys.append(key)
        with appmod.database() as db:
            for stamp, key in zip((1000, 2000, 3000), keys):
                db.execute("UPDATE photos SET stamp=? WHERE id=?", (stamp, key))
        listed = post("photoManage", action="listApproved").json()["data"]
        self.assertEqual([p["_id"] for p in listed], [keys[2], keys[1], keys[0]])
        page = post("photoManage", action="listApproved", limit=2, skip=1).json()["data"]
        self.assertEqual([p["_id"] for p in page], [keys[1], keys[0]])
        self.assertEqual(post("photoManage", admin, action="setFeatured", id=keys[0], featured=True).status_code, 200)
        first = post("photoManage", action="listApproved", limit=2).json()["data"]
        self.assertEqual(first[0]["_id"], keys[0])
        self.assertEqual(first[0]["featured"], 1)
        for params in (
            dict(limit=0), dict(limit=51), dict(limit="5"), dict(limit=True), dict(limit=None),
            dict(skip=-1), dict(skip=100001), dict(skip="0"), dict(skip=True),
        ):
            self.assertEqual(post("photoManage", action="listApproved", **params).status_code, 400, params)
            self.assertEqual(post("photoManage", admin, action="listPending", **params).status_code, 400, params)
        self.assertEqual(post("photoManage", action="listApproved", limit=50, skip=0).status_code, 200)


class TestCampus(Base):
    def test_report_validation_and_rate_limit(self):
        self.assertEqual(post("campus", action="list").status_code, 200)
        self.assertEqual(post("campus", action="list").json()["data"], [])
        self.assertEqual(post("campus", action="report").status_code, 401)
        u1 = self.login("openid_report_1")
        u2 = self.login("openid_report_2")
        base = dict(action="report", kind="other", key="k", title="标题", note="这是一条纠错说明")
        self.assertEqual(post("campus", u1, **{**base, "kind": "bogus"}).status_code, 400)
        self.assertEqual(post("campus", u1, **{**base, "kind": ""}).status_code, 400)
        self.assertEqual(post("campus", u1, **{**base, "note": "短"}).status_code, 400)
        self.assertEqual(post("campus", u1, **{**base, "note": "  短  "}).status_code, 400)
        self.assertEqual(post("campus", u1, **{**base, "note": "x" * 401}).status_code, 400)
        self.assertEqual(post("campus", u1, **{**base, "title": "x" * 121}).status_code, 400)
        self.assertEqual(post("campus", u1, **{**base, "key": ""}).status_code, 400)
        self.assertEqual(post("campus", u1, **{**base, "note": 123}).status_code, 400)
        r = post("campus", u1, **base)
        self.assertEqual(r.status_code, 200, r.text)
        dup = post("campus", u1, **base)
        self.assertEqual(dup.status_code, 429)
        self.assertEqual(dup.json()["detail"], "请稍后再提交")
        self.assertEqual(post("campus", u2, **base).status_code, 200)
        with appmod.database() as db:
            rows = db.execute("SELECT uid,body,pending FROM reports ORDER BY rowid").fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["uid"], "openid_report_1")
            self.assertEqual(rows[0]["pending"], 1)
            self.assertEqual(json.loads(rows[0]["body"])["note"], base["note"])
            db.execute("UPDATE reports SET created=created-61 WHERE uid=?", ("openid_report_1",))
        self.assertEqual(post("campus", u1, **base).status_code, 200)
        self.assertEqual(post("campus", u1, **base).status_code, 429)

    def test_inbox_close_permissions_and_fields(self):
        u = self.login("openid_inbox")
        self.assertEqual(post("campus", u, action="report", kind="map", key="1", title="标题", note="位置有误说明").status_code, 200)
        self.assertEqual(post("campus", action="inbox").status_code, 403)
        self.assertEqual(post("campus", u, action="inbox").status_code, 403)
        inbox = post("campus", admin, action="inbox")
        self.assertEqual(inbox.status_code, 200)
        items = inbox.json()["data"]
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["kind"], "map")
        self.assertEqual(item["key"], "1")
        self.assertEqual(item["title"], "标题")
        self.assertEqual(item["note"], "位置有误说明")
        self.assertTrue(item["_id"])
        self.assertIsInstance(item["created"], int)
        self.assertLess(abs(item["created"] / 1000 - time.time()), 10)
        self.assertEqual(post("campus", action="close", id=item["_id"]).status_code, 403)
        self.assertEqual(post("campus", u, action="close", id=item["_id"]).status_code, 403)
        self.assertEqual(post("campus", admin, action="close").status_code, 400)
        self.assertEqual(post("campus", admin, action="close", id="missing").status_code, 400)
        self.assertEqual(post("campus", admin, action="close", id=item["_id"]).status_code, 200)
        self.assertEqual(post("campus", admin, action="inbox").json()["data"], [])
        with appmod.database() as db:
            row = db.execute("SELECT pending FROM reports WHERE id=?", (item["_id"],)).fetchone()
            self.assertEqual(row["pending"], 0)
        self.assertEqual(post("campus", admin, action="close", id=item["_id"]).status_code, 200)

    def test_save_reset_validation(self):
        self.assertEqual(post("campus", action="save", kind="phone", key="k", value={"phone": "12345"}, source="s").status_code, 403)
        self.assertEqual(post("campus", action="reset", kind="phone", key="k").status_code, 403)
        u = self.login("openid_campus_user")
        self.assertEqual(post("campus", u, action="save", kind="phone", key="k", value={"phone": "12345"}, source="s").status_code, 403)
        self.assertEqual(post("campus", u, action="reset", kind="phone", key="k").status_code, 403)
        self.assertEqual(post("campus", admin, action="save", kind="phone", key="k", value="x", source="s").status_code, 400)
        self.assertEqual(post("campus", admin, action="save", kind="phone", key="k", value={"phone": "12345"}).status_code, 400)
        self.assertEqual(post("campus", admin, action="save", kind="phone", key="k", value={"phone": "bad"}, source="s").status_code, 400)
        self.assertEqual(post("campus", admin, action="save", kind="phone", key="k", value={"phone": "12345"}, source="s").status_code, 200)
        rows = post("campus", action="list").json()["data"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["kind"], "phone")
        self.assertEqual(rows[0]["key"], "k")
        self.assertEqual(rows[0]["value"], {"phone": "12345"})
        self.assertEqual(rows[0]["source"], "s")
        self.assertIsInstance(rows[0]["updated"], int)
        self.assertGreater(rows[0]["updated"], 1_000_000_000_000)

        # site
        def save_site(url, key="站点"):
            return post("campus", admin, action="save", kind="site", key=key,
                        value={"url": url}, source="来源")
        self.assertEqual(save_site("https://example.com/a?b=1").status_code, 200)
        self.assertEqual(save_site("http://example.com").status_code, 200)
        for bad in ("ftp://example.com", "javascript:alert(1)", "http:///path",
                    "http://user:pass@example.com", "http://:pass@example.com",
                    "http://[bad", "http://／example.com", "not a url", ""):
            self.assertEqual(save_site(bad).status_code, 400, bad)

        # map / life
        def save_coord(kind, extra, lat, lon):
            value = dict(extra)
            if lat is not None:
                value["latitude"] = lat
            if lon is not None:
                value["longitude"] = lon
            return post("campus", admin, action="save", kind=kind, key="点位", value=value, source="来源")
        self.assertEqual(save_coord("map", {"name": "图书馆"}, 41.1, 123.0).status_code, 200)
        self.assertEqual(save_coord("life", {"address": "东门"}, 41.1, 123.0).status_code, 200)
        for lat, lon in ((90.1, 123.0), (-91, 123.0), (0, 181.0), (0, -180.1), (True, 123.0), ("41", 123.0), (None, 123.0)):
            self.assertEqual(save_coord("map", {"name": "图书馆"}, lat, lon).status_code, 400, (lat, lon))
        self.assertEqual(save_coord("life", {}, 41.1, 123.0).status_code, 400)
        self.assertEqual(save_coord("map", {"name": ""}, 41.1, 123.0).status_code, 400)

        # term
        term = dict(term="2024春", startdata="2024-01-01", weekcount=20, vacationstart=19)
        self.assertEqual(post("campus", admin, action="save", kind="term", key="2024春", value=term, source="校历").status_code, 200)
        saved = [r for r in post("campus", action="list").json()["data"] if r["kind"] == "term"][0]
        self.assertEqual(saved["value"], dict(term, shortName="2024春"))
        bad_terms = [
            dict(term, startdata="2024-01-02"),
            dict(term, startdata="2024-13-01"),
            dict(term, startdata="bad"),
            dict(term, weekcount=0),
            dict(term, weekcount=37),
            dict(term, weekcount=10, vacationstart=11),
            dict(term, vacationstart=0),
            dict(term, weekcount=20.0),
            dict(term, weekcount=True),
            dict(term, weekcount="20"),
            dict(term, term=""),
        ]
        for bad in bad_terms:
            self.assertEqual(post("campus", admin, action="save", kind="term", key="2024春", value=bad, source="校历").status_code, 400, bad)
        self.assertEqual(post("campus", admin, action="save", kind="term", key="2024秋", value=term, source="校历").status_code, 400)
        self.assertEqual(post("campus", admin, action="save", kind="unknown", key="k", value={}, source="s").status_code, 400)
        self.assertEqual(post("campus", admin, action="save", kind="phone", key="k", value={"phone": "12345"}, source="s" * 121).status_code, 400)
        self.assertEqual(post("campus", admin, action="save", key="k", value={"phone": "12345"}, source="s").status_code, 400)
        self.assertEqual(post("campus", admin, action="save", kind="phone", value={"phone": "12345"}, source="s").status_code, 400)
        self.assertEqual(post("campus", admin, action="bogus", kind="phone", key="k").status_code, 400)
        self.assertEqual(post("campus", u, action="bogus").status_code, 403)
        self.assertEqual(post("campus", admin, action="reset", kind="site", key="站点").status_code, 200)
        self.assertEqual(post("campus", admin, action="reset", kind="site", key="不存在").status_code, 200)
        self.assertEqual(post("campus", admin, action="reset").status_code, 400)
        kinds = {(r["kind"], r["key"]) for r in post("campus", action="list").json()["data"]}
        self.assertNotIn(("site", "站点"), kinds)
        self.assertIn(("phone", "k"), kinds)


class TestPosts(Base):
    def test_postmanage_permissions_crud_and_validation(self):
        u = self.login("openid_post_user")
        doc = dict(title="测试公告", source="学校", category="通知", summary="摘要")
        self.assertEqual(post("postManage", action="add", doc=doc).status_code, 403)
        self.assertEqual(post("postManage", u, action="add", doc=doc).status_code, 403)
        self.assertEqual(post("postManage", admin, action="delete").status_code, 400)
        self.assertEqual(post("postManage", admin, action="add", doc="x").status_code, 400)
        self.assertEqual(post("postManage", admin, action="bogus", doc=doc).status_code, 400)
        for missing in ("title", "summary", "category", "source"):
            bad = dict(doc)
            bad.pop(missing)
            self.assertEqual(post("postManage", admin, action="add", doc=bad).status_code, 400, missing)
        for field_name, size in (("title", 100), ("summary", 500), ("category", 30), ("source", 120), ("content", 6000)):
            bad = dict(doc)
            bad[field_name] = "x" * (size + 1)
            self.assertEqual(post("postManage", admin, action="add", doc=bad).status_code, 400, field_name)
        self.assertEqual(post("postManage", admin, action="add", doc={**doc, "title": 1}).status_code, 400)
        self.assertEqual(post("postManage", admin, action="add", doc={**doc, "url": "https://evil.example"}).status_code, 400)
        self.assertEqual(post("postManage", admin, action="add", doc={**doc, "url": "/other"}).status_code, 400)
        self.assertEqual(post("postManage", admin, action="add", doc={**doc, "url": "/pages/plus/info/announcements"}).status_code, 200)
        self.assertEqual(post("postManage", admin, action="add", doc={**doc, "date": "2026-05-01", "content": "正文"}).status_code, 200)
        listed = post("newsFetch").json()["data"]
        self.assertEqual(len(listed), 2)
        for item in listed:
            self.assertEqual(item["type"], "announcement")
            self.assertIn("_id", item)
        by_title = {p["title"]: p for p in listed}
        self.assertEqual(by_title["测试公告"]["date"], str(appmod.today()))
        dated = [p for p in listed if p.get("date") == "2026-05-01"][0]
        self.assertEqual(dated["content"], "正文")
        self.assertIn("/pages/plus/info/announcements", [p.get("url") for p in listed])
        pinned = dict(doc, title="置顶", isTop=True)
        self.assertEqual(post("postManage", admin, action="add", doc=pinned).status_code, 200)
        listed = post("newsFetch").json()["data"]
        self.assertEqual(listed[0]["title"], "置顶")
        self.assertIs(listed[0]["isTop"], True)
        pid = listed[0]["_id"]
        upd = dict(doc, title="已修改", summary="新摘要", content="新内容")
        self.assertEqual(post("postManage", admin, action="update", id=pid, doc=upd).status_code, 200)
        listed = post("newsFetch").json()["data"]
        self.assertEqual(listed[0]["title"], "已修改")
        self.assertEqual(listed[0]["summary"], "新摘要")
        self.assertIs(listed[0]["isTop"], False)
        self.assertEqual(post("postManage", admin, action="update", id="missing", doc=upd).status_code, 400)
        self.assertEqual(post("postManage", admin, action="update", doc=upd).status_code, 400)
        self.assertEqual(post("postManage", admin, action="delete", id=pid).status_code, 200)
        self.assertEqual(post("postManage", admin, action="delete", id=pid).status_code, 400)
        self.assertEqual(post("postManage", admin, action="delete", id="missing").status_code, 400)

    def test_newsfetch_category_filter_and_limit(self):
        def add(title, category):
            doc = dict(title=title, source="学校", category=category, summary="摘要")
            r = post("postManage", admin, action="add", doc=doc)
            self.assertEqual(r.status_code, 200)
        add("通知一", "通知")
        add("活动一", "活动")
        add("通知二", "通知")
        self.assertEqual(len(post("newsFetch").json()["data"]), 3)
        self.assertEqual(len(post("newsFetch", category="全部").json()["data"]), 3)
        self.assertEqual({p["title"] for p in post("newsFetch", category="通知").json()["data"]}, {"通知一", "通知二"})
        self.assertEqual(post("newsFetch", category="不存在").json()["data"], [])
        self.assertEqual(post("newsFetch", category=123).status_code, 400)
        for i in range(52):
            add(f"批量{i}", "通知")
        self.assertEqual(len(post("newsFetch", category="全部").json()["data"]), 50)
        self.assertEqual(post("homeAggregate").json()["data"]["swiper"], [])
        self.assertIsNotNone(post("homeAggregate").json()["data"]["post"])


class TestStats(Base):
    def test_track_pageview_validation_and_stats(self):
        self.assertEqual(post("userStats", action="track").status_code, 401)
        self.assertEqual(post("userStats", action="pageView", page="home").status_code, 401)
        u1 = self.login("openid_stats_1")
        u2 = self.login("openid_stats_2")
        self.assertEqual(post("userStats", u1, action="pageView").status_code, 400)
        self.assertEqual(post("userStats", u1, action="pageView", page="").status_code, 400)
        self.assertEqual(post("userStats", u1, action="pageView", page="x" * 101).status_code, 400)
        self.assertEqual(post("userStats", u1, action="pageView", page=123).status_code, 400)
        self.assertEqual(post("userStats", u1, action="track").status_code, 200)
        self.assertEqual(post("userStats", u1, action="track", page="ignored").status_code, 200)
        self.assertEqual(post("userStats", u1, action="pageView", page="home").status_code, 200)
        self.assertEqual(post("userStats", u1, action="pageView", page="home").status_code, 200)
        self.assertEqual(post("userStats", u2, action="track").status_code, 200)
        self.assertEqual(post("userStats", u2, action="pageView", page="home").status_code, 200)
        self.assertEqual(post("userStats", u2, action="pageView", page="detail").status_code, 200)
        with appmod.database() as db:
            rows = db.execute("SELECT page,hits,uid FROM visits").fetchall()
            home = [r for r in rows if r["page"] == "home"]
            detail = [r for r in rows if r["page"] == "detail"]
            track = [r for r in rows if r["page"] == ""]
            self.assertEqual(len(home), 2)
            self.assertEqual(sum(r["hits"] for r in home), 3)
            self.assertEqual({r["uid"] for r in home},
                             {appmod.digest("openid_stats_1"), appmod.digest("openid_stats_2")})
            self.assertEqual([r["hits"] for r in detail], [1])
            self.assertEqual(len(track), 2)
            self.assertEqual(sum(r["hits"] for r in track), 3)
            self.assertNotIn("openid_stats_1", {r["uid"] for r in rows})
        self.assertEqual(post("userStats", action="stats").status_code, 403)
        self.assertEqual(post("userStats", u1, action="stats").status_code, 403)
        self.assertEqual(post("userStats", action="pageStats").status_code, 403)
        self.assertEqual(post("userStats", u1, action="pageStats").status_code, 403)
        res = post("userStats", admin, action="stats")
        self.assertEqual(res.status_code, 200)
        data = res.json()["data"]
        self.assertEqual((data["totalUsers"], data["dau"], data["wau"], data["mau"]), (2, 2, 2, 2))
        self.assertEqual(data["date"], str(appmod.today()))
        self.assertEqual(data["trend"][0]["day"], str(appmod.today()))
        self.assertEqual(data["trend"][0]["uv"], 2)
        pages = post("userStats", admin, action="pageStats").json()["data"]
        self.assertEqual(pages, [
            {"page": "home", "pv": 3, "uv": 2},
            {"page": "detail", "pv": 1, "uv": 1},
        ])
        old_day = str(appmod.today() - dt.timedelta(days=8))
        with appmod.database() as db:
            db.execute("INSERT INTO visits VALUES(?,?,?,1)", (old_day, appmod.digest("openid_old"), ""))
        data = post("userStats", admin, action="stats").json()["data"]
        self.assertEqual((data["totalUsers"], data["dau"], data["wau"], data["mau"]), (3, 2, 2, 3))
        days = [t["day"] for t in data["trend"]]
        self.assertEqual(days, sorted(days, reverse=True))


class TestAdmins(Base):
    def test_managers_console_only(self):
        u = self.login("openid_not_admin")
        adm = self.login(ADMIN_UID)
        self.assertEqual(post("managers").status_code, 403)
        self.assertEqual(post("managers", u).status_code, 403)
        r = post("managers", adm)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["detail"], "仅限站点管理者")
        self.assertEqual(post("managers", admin).json()["data"], [])
        for bad in ("short", "a" * 19, "a" * 65, "has space 000000000000000", "中文" * 10, 123, ""):
            self.assertEqual(post("managers", admin, action="add", uid=bad).status_code, 400, bad)
        self.assertEqual(post("managers", admin, action="delete", uid="short").status_code, 400)
        target = "manager_uid_1234567890123456"
        r = post("managers", admin, action="add", uid=target)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["data"], [target])
        r = post("managers", admin, action="add", uid=target)
        self.assertEqual(r.json()["data"], [target])
        m = self.login(target)
        res = post("checkAdmin", m)
        self.assertEqual((res.json()["isAdmin"], res.json()["openid"]), (True, target))
        self.assertEqual(post("campus", m, action="inbox").status_code, 200)
        self.assertEqual(post("userStats", m, action="stats").status_code, 200)
        self.assertEqual(post("photoManage", m, action="listPending").status_code, 200)
        self.assertEqual(post("postManage", m, action="add", doc=dict(
            title="管理员公告", source="来源", category="通知", summary="摘要")).status_code, 200)
        self.assertEqual(post("admin/catalog", m).status_code, 200)
        self.assertEqual(post("managers", m).status_code, 403)
        r = post("managers", admin, action="delete", uid=target)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["data"], [])
        res = post("checkAdmin", m)
        self.assertEqual((res.json()["isAdmin"], res.json()["openid"]), (False, target))
        self.assertEqual(post("campus", m, action="inbox").status_code, 403)
        self.assertEqual(post("userStats", m, action="stats").status_code, 403)
        self.assertEqual(post("admin/catalog", m).status_code, 403)
        self.assertEqual(post("managers", admin, action="delete", uid="a" * 30).status_code, 200)

    def test_admin_catalog_permissions_and_content(self):
        u = self.login("openid_catalog")
        adm = self.login(ADMIN_UID)
        self.assertEqual(post("admin/catalog").status_code, 403)
        self.assertEqual(post("admin/catalog", {"Authorization": "Bearer nope"}).status_code, 403)
        self.assertEqual(post("admin/catalog", u).status_code, 403)
        r = post("admin/catalog", admin)
        self.assertEqual(r.status_code, 200)
        expected = json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(r.json(), {"code": 0, "data": expected})
        self.assertEqual(post("admin/catalog", adm).json()["data"], expected)


class TestPublic(Base):
    def test_home_aggregate(self):
        self.assertEqual(post("homeAggregate").json()["data"], {"swiper": [], "post": None})
        u = self.login("openid_home")
        keys = []
        for i in range(6):
            key, _ = self.approved_photo(u, caption=f"照片{i}", author="作者")
            keys.append(key)
        with appmod.database() as db:
            for i, key in enumerate(keys):
                db.execute("UPDATE photos SET stamp=? WHERE id=?", (100 + i, key))
        oldest = keys[0]
        self.assertEqual(post("photoManage", admin, action="setFeatured", id=oldest, featured=True).status_code, 200)
        doc = dict(title="普通公告", source="学校", category="通知", summary="摘要")
        self.assertEqual(post("postManage", admin, action="add", doc=doc).status_code, 200)
        pinned = dict(doc, title="置顶公告", isTop=True)
        self.assertEqual(post("postManage", admin, action="add", doc=pinned).status_code, 200)
        agg = post("homeAggregate").json()["data"]
        self.assertEqual(len(agg["swiper"]), 1)
        self.assertEqual(agg["swiper"][0]["_id"], oldest)
        self.assertEqual(agg["swiper"][0]["image"], "https://ustl.test/media/" + oldest)
        self.assertEqual(agg["swiper"][0]["caption"], "照片0")
        self.assertEqual(agg["post"]["title"], "置顶公告")
        self.assertTrue(post("getExams").json()["code"] == 0)
        self.assertIsInstance(post("getExams").json()["data"], list)
        with appmod.database() as db:
            db.execute("INSERT OR REPLACE INTO exams VALUES(?,?,?,?)", ("考研初试", 12, 21, 4))
            db.execute("INSERT OR REPLACE INTO exams VALUES(?,?,?,?)", ("英语四六级（上半年）", 6, 14, 1))
        exams = post("getExams").json()["data"]
        self.assertEqual(exams, [
            {"name": "英语四六级（上半年）", "month": 6, "day": 14},
            {"name": "考研初试", "month": 12, "day": 21},
        ])
        res = post("resolveFiles", list=["cloud://a", "cloud://b"])
        self.assertEqual(res.json()["data"], ["", ""])
        self.assertEqual(post("resolveFiles").json()["data"], [])
        for bad in (None, 123, "ab", ["a", 1], {"a": 1}):
            self.assertEqual(post("resolveFiles", list=bad).status_code, 400, bad)

    def test_weather_mock_cache_and_errors(self):
        payload = weather_payload()
        with patch("app.fetch", return_value=payload) as fetch:
            r = post("weather")
            self.assertEqual(r.status_code, 200, r.text)
            data = r.json()["data"]
            self.assertEqual(fetch.call_count, 1)
            url = fetch.call_args[0][0]
            parsed = urlparse(url)
            qs = parse_qs(parsed.query)
            self.assertEqual(parsed.hostname, "api.open-meteo.com")
            self.assertEqual(qs["latitude"], ["41.104"])
            self.assertEqual(qs["longitude"], ["123.062"])
            self.assertEqual(data["sky"], "晴")
            self.assertEqual(data["temp"], 12)
            self.assertEqual(data["feelsLike"], 11)
            self.assertEqual(data["humidity"], 55)
            self.assertEqual(data["windDir"], "东风")
            self.assertEqual(data["windScale"], "10 km/h")
            self.assertIs(data["isDay"], True)
            self.assertEqual(data["precipitation"], 0.0)
            self.assertEqual(data["rainProb"], 0)
            self.assertEqual(data["future"], [
                {"date": "2026-01-01", "sky": "阴", "min": 2, "max": 5},
                {"date": "2026-01-02", "sky": "雷雨", "min": 2, "max": 8},
            ])
            self.assertEqual((data["min"], data["max"]), (2, 5))
            r2 = post("weather")
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(r2.json()["data"]["temp"], 12)
        appmod.weather_cache["until"] = time.time() - 1
        with patch("app.fetch", return_value=weather_payload(temp=20.2, direction=359, is_day=0, precip=1.5)) as fetch:
            data = post("weather").json()["data"]
            self.assertEqual(data["temp"], 20)
            self.assertEqual(data["windDir"], "北风")
            self.assertIs(data["isDay"], False)
            self.assertEqual(data["precipitation"], 1.5)
            self.assertEqual(fetch.call_count, 1)
        appmod.weather_cache.clear()
        with patch("app.fetch", side_effect=OSError("offline")):
            r = post("weather")
            self.assertEqual(r.status_code, 503)
            self.assertEqual(r.json()["detail"], "天气暂不可用")
            self.assertNotIn("value", appmod.weather_cache)
        with patch("app.fetch", return_value={}):
            self.assertEqual(post("weather").status_code, 503)
        mapping = [(0, "晴"), (1, "多云"), (3, "阴"), (45, "雾"), (71, "雪"), (85, "雪"), (95, "雷雨"), (61, "雨")]
        for code, sky in mapping:
            appmod.weather_cache.clear()
            with patch("app.fetch", return_value=weather_payload(code=code)):
                data = post("weather").json()["data"]
                self.assertEqual(data["sky"], sky, code)
        appmod.weather_cache.clear()
        with patch("app.fetch", return_value=weather_payload(daily_codes=[0, 45], mins=[1.4, 2.6], maxs=[4.6, 9.4])):
            data = post("weather").json()["data"]
            self.assertEqual([f["sky"] for f in data["future"]], ["晴", "雾"])
            self.assertEqual([f["min"] for f in data["future"]], [1, 3])
            self.assertEqual([f["max"] for f in data["future"]], [5, 9])


if __name__ == "__main__":
    unittest.main()
