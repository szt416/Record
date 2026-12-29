#!/usr/bin/env python3
"""Personal Tsubasa installer for OpenRC. Reuse the verified Linux installer next to this file."""
import os, sys, subprocess, shutil, time, platform, hashlib, json, ipaddress
from pathlib import Path

NAME='tsubasa-private'
RC=Path('/etc/init.d')/NAME
PID=Path('/run/tsubasa-private.pid')
BASE=Path(__file__).resolve().with_name('tsubasa-install.py')

def need(ok,msg):
    if not ok: raise RuntimeError(msg)

def run(*cmd): subprocess.run(cmd,check=True)

def active():
    return subprocess.run(['rc-service',NAME,'status'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0

def service(port):
    return '''#!/sbin/openrc-run
description="Private Tsubasa exit"
supervisor=supervise-daemon
command=/opt/tsubasa-private/tsubasa-tun
command_args="'''+ ' '.join(args(port)[1:])+'''"
pidfile=/run/tsubasa-private.pid
respawn_delay=10
respawn_max=3
respawn_period=60
umask=0077
depend() {
    need net
}
'''

def preflight(port):
    arch={'x86_64':'amd64','aarch64':'arm64','arm64':'arm64'}.get(platform.machine())
    need(arch and sys.platform=='linux','需要 Linux amd64 或 arm64')
    need(not any(os.path.lexists(p) for p in (ROOT,RC,PID,UNIT)), '安装文件已存在，未覆盖。查看链接请用 python3 /opt/tsubasa-private/manage.py links')
    need(Path('/dev/net/tun').is_char_device(),'请联系商家给 LXC 开通 /dev/net/tun')
    with open('/dev/net/tun','r+b',buffering=0): pass
    need(int(Path('/proc/self/status').read_text().split('CapEff:')[1].split()[0],16)&4096,'LXC 缺少 CAP_NET_ADMIN')
    forward=Path('/proc/sys/net/ipv4/ip_forward')
    need(forward.read_text().strip()=='1' or os.access(forward,os.W_OK),'容器不能启用 IPv4 转发')
    for tool in ('rc-update','rc-service','supervise-daemon'): need(shutil.which(tool),'缺少 '+tool)
    def works(*cmd):
        return shutil.which(cmd[0]) and subprocess.run(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
    pkgs=[]
    if not works('ip','-j','-4','route','show','table','all') or not shutil.which('ss'): pkgs.append('iproute2')
    if not (shutil.which('nft') or shutil.which('iptables')): pkgs.append('iptables')
    if pkgs:
        need(Path('/etc/alpine-release').exists() and shutil.which('apk'),'缺少系统包 '+' '.join(pkgs))
        print('安装缺少的依赖 '+' '.join(pkgs),flush=True)
        run('apk','add','--no-cache',*pkgs)
    need(works('nft','list','tables') or works('iptables','-t','nat','-S'),'容器不能访问 nftables 或 iptables NAT')
    need(not sockets(port),'UDP 端口已被占用')
    need(out('ip','-4','route','show','default'),'缺少 IPv4 默认路由')
    for row in json.loads(out('ip','-j','-4','route','show','table','all')):
        dst=row.get('dst')
        if dst and dst not in ('default','0.0.0.0/0'):
            need(not ipaddress.ip_network('10.9.0.0/24').overlaps(ipaddress.ip_network(dst,strict=False)),'已有路由冲突')
    return arch

def stop():
    if Path('/etc/runlevels/default',NAME).is_symlink(): run('rc-update','del',NAME,'default')
    if active() or PID.exists(): run('rc-service',NAME,'stop')

def install_rc(host,port):
    need(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}',host) and re.fullmatch('[1-9][0-9]{0,4}',port) and 1024<=int(port)<=65535,'域名或端口错误')
    arch=preflight(port)
    print('OpenRC 预检通过，下载并校验官方发布包',flush=True)
    binary=download(arch)
    ROOT.mkdir(mode=0o700)
    created=False
    try:
        BIN.write_bytes(binary); BIN.chmod(0o700)
        (ROOT/'peers.toml').write_text(peers())
        (ROOT/'endpoint.json').write_text(json.dumps([host,port]))
        shutil.copyfile(__file__,ROOT/'manage.py')
        (ROOT/'tsubasa-install.py').write_bytes(source)
        data=links(host,port)
        with RC.open('x') as f:
            created=True; f.write(service(port))
        RC.chmod(0o755)
        run('rc-service',NAME,'start'); time.sleep(4)
        need(active() and any(Path('/proc',p,'exe').resolve()==BIN for p in re.findall(r'pid=(\d+),',sockets(port))),'服务未正常监听 UDP，请检查 TUN 和 NAT 权限')
        run('rc-update','add',NAME,'default')
    except BaseException:
        if created: stop(); RC.unlink()
        base=ROOT/'tsubasa-install.py'
        if base.is_file(): base.unlink()
        cleanup(); raise
    print('OpenRC 服务已启动，已验证本机 UDP 监听。请用手机验证公网连接。')
    show(data)

def dispatch(argv):
    if Path('/run/systemd/system').is_dir() and not RC.exists():
        os.execv(sys.executable,[sys.executable,'-I',str(BASE),*argv])
    if not (Path('/sbin/openrc-run').is_file() and Path('/run/openrc/softlevel').exists()):
        print('PID 1:',Path('/proc/1/comm').read_text().strip())
        print('系统:',next((x for x in platform.freedesktop_os_release().get('PRETTY_NAME','').splitlines()),'未知') if hasattr(platform,'freedesktop_os_release') else platform.machine())
        raise RuntimeError('未检测到运行中的 OpenRC 或 systemd，未安装')
    if len(argv)==2: return install_rc(*argv)
    need(len(argv)==1 and argv[0] in ('links','stop','start','uninstall'),'用法 HOST PORT 或 links/stop/start/uninstall')
    need(ROOT.resolve()==ROOT and ROOT.stat().st_uid==0 and ROOT.stat().st_mode&0o777==0o700,'安装目录不匹配')
    host,port=json.loads((ROOT/'endpoint.json').read_text())
    need(not RC.is_symlink() and RC.read_text()==service(port),'启动文件不匹配')
    if argv[0]=='links': return show(links(host,port))
    if argv[0]=='start':
        if not active(): run('rc-service',NAME,'start')
        return run('rc-update','add',NAME,'default')
    stop()
    if argv[0]=='uninstall':
        RC.unlink(); BASE.unlink(); cleanup()

if __name__=='__main__':
    try:
        need(os.geteuid()==0,'请使用 root')
        os.umask(0o077); os.environ.pop('TSUBASA_PASSWORD',None)
        os.environ['PATH']='/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'
        source=BASE.read_bytes()
        need(hashlib.sha256(source).hexdigest()=='bade56d52a43e9d2f3099791e41e6d7a2e5c448fe7415a334ea315b7e40b0e87','原安装器校验失败')
        shared={'__name__':'linux_base','__file__':str(BASE)}
        exec(compile(source,str(BASE),'exec'),shared)
        for key in 'ROOT UNIT BIN re args sockets out download peers links cleanup show'.split(): globals()[key]=shared[key]
        dispatch(sys.argv[1:])
    except Exception as e: sys.exit('操作失败 '+str(e))
