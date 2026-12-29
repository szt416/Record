#!/usr/bin/env python3
"""Personal Tsubasa exit, Linux/systemd. Run as root: python3 installer.py HOST PORT.
Uses the upstream gateway (IP forwarding, NAT and firewall rules). For noncommercial use.
Run the installed manage.py with links, stop, start or uninstall. Keep links private.
"""
import hashlib, ipaddress, json, os, platform, re, secrets, shutil, subprocess, sys, tarfile, tempfile, time, urllib.request
from pathlib import Path

ROOT = Path('/opt/tsubasa-private')
UNIT = Path('/etc/systemd/system/tsubasa-private.service')
BIN = ROOT / 'tsubasa-tun'
VER = '313.43'
HASH = {'amd64':'7602b5024d66b56d0b546d570c5fe7ea928478d445b0319ab530f4db08e890ae',
        'arm64':'b46975a6e4e631561d805ec0cbf4b2b7e7526247db7478835fb0f6bb0d698d6e'}

def require(ok, msg):
    if not ok: raise RuntimeError(msg)

def out(*args): return subprocess.check_output(args, text=True).strip()
def ctl(*args): subprocess.run(['systemctl', *args], check=True)
def sockets(port): return out('ss','-H','-aunp','sport = :'+port)

def args(port):
    return [str(BIN),'-mode','server','-listen',':'+port,'-tun-addr','10.9.0.1/24','-gateway','-fec','-streams','-multi','-peers',str(ROOT/'peers.toml')]

def unit(port):
    return '''[Unit]
Description=Private Tsubasa exit
After=network-online.target
Wants=network-online.target
[Service]
ExecStart='''+' '.join(args(port))+'''
UMask=0077
NoNewPrivileges=yes
Restart=on-failure
RestartSec=15
[Install]
WantedBy=multi-user.target
'''

def check(port):
    arch={'x86_64':'amd64','aarch64':'arm64','arm64':'arm64'}.get(platform.machine())
    require(arch and platform.system()=='Linux','需要 amd64/arm64 Linux')
    require(Path('/run/systemd/system').is_dir(),'需要 systemd')
    for exe in ('systemctl','ip','ss'): require(shutil.which(exe),'缺少 '+exe)
    require(Path('/dev/net/tun').is_char_device(),'缺少 /dev/net/tun，请联系商家开启 TUN')
    with open('/dev/net/tun','r+b',buffering=0): pass
    caps=int(Path('/proc/self/status').read_text().split('CapEff:')[1].split()[0],16)
    require(caps & (1<<12),'容器缺少 CAP_NET_ADMIN')
    forward=Path('/proc/sys/net/ipv4/ip_forward')
    require(forward.read_text().strip()=='1' or os.access(forward,os.W_OK),'IPv4 转发被禁止')
    probes=[['nft','list','tables'],['iptables','-t','nat','-S']]
    require(any(shutil.which(c[0]) and subprocess.run(c,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0 for c in probes),'需要可用的 nftables 或 iptables NAT')
    require(not sockets(port),'UDP 端口被占用')
    net=ipaddress.ip_network('10.9.0.0/24')
    for row in json.loads(out('ip','-j','-4','route','show','table','all')):
        dst=row.get('dst')
        if dst and dst not in ('default','0.0.0.0/0'):
            require(not net.overlaps(ipaddress.ip_network(dst,strict=False)),'已有路由与隧道网段冲突')
    require(out('ip','-4','route','show','default'),'没有 IPv4 默认路由')
    require(not any(os.path.lexists(p) for p in (ROOT,UNIT)), '已有安装，拒绝覆盖。查看链接请运行 python3 /opt/tsubasa-private/manage.py links')
    require(out('systemctl','show','-p','LoadState','--value',UNIT.name)=='not-found','同名服务已存在')
    return arch

def download(arch):
    name=f'tsubasa-{VER}-linux-{arch}'
    url=f'https://github.com/AFK-in-RL/tsubasa/releases/download/v{VER}/{name}.tar.gz'
    with tempfile.TemporaryFile() as f, urllib.request.urlopen(url,timeout=60) as resp:
        digest=hashlib.sha256()
        for block in iter(lambda:resp.read(1024*1024),b''):
            digest.update(block); f.write(block)
        require(digest.hexdigest()==HASH[arch],'发布包校验失败')
        f.seek(0)
        with tarfile.open(fileobj=f,mode='r:gz') as t:
            member=t.getmember(name+'/tsubasa-tun')
            require(member.isfile(),'发布包格式异常')
            return t.extractfile(member).read()

def peers():
    return ''.join('[{}]\npassword = "{}"\nips = ["10.9.0.{}"]\n\n'.format(name,secrets.token_hex(32),i) for i,name in enumerate(('android','ios'),2))

def links(host,port):
    data=out(*args(port),'-link',host)
    require(data.count('tsubasa://')==2 and data.count(host+':'+port)==2,'生成链接失败')
    return data

def show(data):
    if sys.stdout.isatty(): print('以下两条链接含密码，请勿转发或截图分享。\n'+data)
    else: print('请在私人终端执行 python3 /opt/tsubasa-private/manage.py links')

def cleanup():
    for p in (BIN,ROOT/'peers.toml',ROOT/'endpoint.json',ROOT/'manage.py'):
        if p.is_file(): p.unlink()
    ROOT.rmdir()

def install(host,port):
    require(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}',host),'请输入域名或 IPv4')
    require(re.fullmatch(r'[1-9][0-9]{0,4}',port) and 1024<=int(port)<=65535,'端口错误')
    arch=check(port)
    print('预检通过，下载并校验官方版本 '+VER,flush=True)
    binary=download(arch)
    ROOT.mkdir(mode=0o700)
    created=False
    try:
        BIN.write_bytes(binary); BIN.chmod(0o700)
        (ROOT/'peers.toml').write_text(peers())
        (ROOT/'endpoint.json').write_text(json.dumps([host,port]))
        shutil.copyfile(__file__,ROOT/'manage.py')
        data=links(host,port)
        with UNIT.open('x') as f:
            created=True; f.write(unit(port))
        UNIT.chmod(0o644); ctl('daemon-reload'); ctl('start',UNIT.name)
        time.sleep(4); ctl('is-active','--quiet',UNIT.name)
        pid=out('systemctl','show','-p','MainPID','--value',UNIT.name)
        require(pid!='0' and 'pid='+pid+',' in sockets(port),'UDP 监听验证失败')
        ctl('enable',UNIT.name)
    except BaseException:
        if created:
            ctl('disable','--now',UNIT.name); UNIT.unlink(); ctl('daemon-reload')
        cleanup(); raise
    print('服务已启动，已验证本机 UDP 监听。请用手机测试公网连接。')
    show(data)

def main(argv):
    require(os.geteuid()==0,'请用 root 执行')
    os.umask(0o077); os.environ.pop('TSUBASA_PASSWORD',None)
    os.environ['PATH']='/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'
    if len(argv)==2: return install(*argv)
    require(len(argv)==1 and argv[0] in ('links','stop','start','uninstall'),'用法 HOST PORT 或 links/stop/start/uninstall')
    require(ROOT.resolve()==ROOT and ROOT.stat().st_uid==0 and ROOT.stat().st_mode & 0o777==0o700,'安装目录不匹配')
    host,port=json.loads((ROOT/'endpoint.json').read_text())
    require(not UNIT.is_symlink() and UNIT.read_text()==unit(port),'服务定义不匹配')
    if argv[0]=='links': return show(links(host,port))
    if argv[0]=='start': return ctl('enable','--now',UNIT.name)
    ctl('disable','--now',UNIT.name)
    if argv[0]=='uninstall':
        UNIT.unlink(); ctl('daemon-reload'); cleanup()

if __name__=='__main__':
    try: main(sys.argv[1:])
    except Exception as e: sys.exit('操作失败 '+str(e))
