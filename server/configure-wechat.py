"""Run interactively in a private root terminal on ECS."""
import getpass,os,re,sys,tempfile,subprocess
from pathlib import Path
if not sys.stdin.isatty() or os.geteuid():
    raise SystemExit("请在服务器 root 交互终端中运行")
path=Path("/etc/ustl-helper.env")
text=path.read_text()
value=getpass.getpass("了科小站 AppSecret（输入不回显）: ").strip()
if not re.fullmatch("[A-Za-z0-9_-]{24,128}",value):
    raise SystemExit("格式不符合要求，未修改")
if text.count("WX_SECRET=")!=1:
    raise SystemExit("配置文件需核对，未修改")
def write(content):
    with tempfile.NamedTemporaryFile(mode="w",dir=path.parent,delete=False) as f:
        f.write(content)
    os.replace(f.name,path)
write(re.sub(r"(?m)^WX_SECRET=.*$","WX_SECRET="+value,text))
def restart():
    subprocess.run(["systemctl","restart","ustl-helper"],check=False)
    return subprocess.call(["systemctl","is-active","--quiet","ustl-helper"])==0
if not restart():
    write(text)
    restart()
    raise SystemExit("启动失败，已回滚")
print("已保存，请使用小程序验证真实登录")
