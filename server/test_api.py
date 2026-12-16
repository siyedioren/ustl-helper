import os, tempfile, unittest, io
from unittest.mock import patch
tmp=tempfile.TemporaryDirectory()
os.environ.update(USTL_DATA=tmp.name,PANEL_KEY="test-only",WX_SECRET="mock")
from fastapi.testclient import TestClient
from app import app,Image
c=TestClient(app)
admin={"Authorization":"Bearer test-only"}
def post(name,headers=None,**kw):
    return c.post("/api/"+name,json=kw,headers=headers)
class Test(unittest.TestCase):
    def test_auth(self):
        for op in ("reset","inbox","save","close"):
            self.assertEqual(post("campus",action=op).status_code,403)
        self.assertEqual(post("campus",action="report").status_code,401)
        self.assertEqual(post("managers").status_code,403)
    def test_campus(self):
        fields=dict(kind="phone",key="维修")
        self.assertEqual(post("campus",admin,action="save",value={"phone":"bad"},source="测试",**fields).status_code,400)
        self.assertTrue(post("campus",admin,action="save",value={"phone":"12345"},source="测试",**fields).is_success)
        self.assertEqual(post("campus",action="list").json()["data"][0]["value"]["phone"],"12345")
        self.assertTrue(post("campus",admin,action="reset",**fields).is_success)
    def test_posts(self):
        doc=dict(title="测试",source="学校",category="通知",summary="摘要")
        self.assertEqual(post("postManage",action="add",doc=doc).status_code,403)
        self.assertTrue(post("postManage",admin,action="add",doc=doc).is_success)
        key=post("homeAggregate").json()["data"]["post"]["_id"]
        self.assertTrue(post("postManage",admin,action="delete",id=key).is_success)
    @patch("app.fetch",return_value={"openid":"mock_user_for_preview_123"})
    def test_user(self,_):
        token=post("login",code="test").json()["token"]
        u={"Authorization":"Bearer "+token}
        report=dict(action="report",title="测试",key="1",kind="map",note="测试位置更新")
        self.assertTrue(post("campus",u,**report).is_success)
        self.assertEqual(post("campus",u,**report).status_code,429)
        ticket=post("campus",admin,action="inbox").json()["data"][0]
        self.assertTrue(post("campus",admin,action="close",id=ticket["_id"]).is_success)
        post("userStats",u,action="track")
        self.assertEqual(post("userStats",admin,action="stats").json()["data"]["dau"],1)
        buf=io.BytesIO()
        Image.new("RGB",(3,3)).save(buf,"PNG")
        image=c.post("/api/upload",headers=u,files={"file":("pic.png",buf.getvalue(),"image/png")}).json()["fileID"]
        self.assertTrue(post("photoManage",u,action="submit",image=image).is_success)
        self.assertEqual(c.get(image).status_code,404)
        self.assertTrue(post("photoManage",admin,action="approve",id=image.split("/")[-1]).is_success)
        self.assertEqual(c.get(image).status_code,200)
        self.assertTrue(post("photoManage",admin,action="listApproved").json()["data"])
