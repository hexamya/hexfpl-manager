"""Prepare an owner-only Mini App on a trusted Linux host (no root required)."""
import argparse
import getpass
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
SERVICE = "hexfpl-manager.service"

def run(*args):
    subprocess.run([str(x) for x in args], cwd=ROOT, check=True)

def private_dir(path):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    st=path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise RuntimeError("Secret directory must be owned by you and mode 0700")

def secret(path, label, minimum):
    if path.exists() or path.is_symlink():
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
        with os.fdopen(fd,"r",encoding="utf-8") as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
                raise RuntimeError("Existing secret file is not private")
            value=f.read(4097).rstrip("\r\n")
        if not minimum<=len(value)<=4096:
            raise RuntimeError("Invalid existing secret length")
        return
    value=getpass.getpass(label+": ")
    if not minimum<=len(value)<=4096 or "\n" in value or "\r" in value:
        raise RuntimeError("Invalid secret length")
    if value!=getpass.getpass("Confirm "+label+": "):
        raise RuntimeError("Secrets do not match")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as f:
        f.write(value+"\n")

def quote(value):
    value=str(value)
    if any(ord(c)<32 for c in value):
        raise ValueError("Unsupported path")
    return '"'+value.replace("\\","\\\\").replace('"','\\"').replace("%","%%").replace("$","$$")+'"'

def unit(root, config, owner, port, lineup):
    args=[root/".venv/bin/python",root/"auth_lab/web_server.py","--port",str(port),
          "--telegram-owner-id",str(owner),"--telegram-bot-token-file",config/"bot-token",
          "--vault-passphrase-file",config/"vault-passphrase"]
    if lineup:
        args.append("--enable-lineup-save")
    return "\n".join(["[Unit]","Description=HexFPL personal Telegram Mini App",
        "StartLimitIntervalSec=300","StartLimitBurst=3","",
        "[Service]","Type=simple","WorkingDirectory="+quote(root),
        "ExecStart="+" ".join(quote(v) for v in args),
        "Restart=on-failure","RestartSec=10","UMask=0077","NoNewPrivileges=yes",
        "Environment=PYTHONUNBUFFERED=1","","[Install]","WantedBy=default.target",""])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8000)
    parser.add_argument("--lineup-save",action="store_true",help="Opt in to lineup saving only")
    parser.add_argument("--mock",action="store_true")
    args=parser.parse_args()
    if args.mock:
        out=unit(Path("/home/demo/a b"),Path("/home/demo/secret"),42,8000,False)
        assert '"--telegram-owner-id" "42"' in out
        assert "--enable-lineup-save" not in out
        assert "--enable-lineup-save" in unit(Path("/x"),Path("/y"),42,8001,True)
        assert quote("/tmp/a%b$c")=='"/tmp/a%%b$$c"'
        print("PASS: service unit generation, read-only default and explicit lineup opt-in")
        return
    if os.getuid()==0 or not sys.stdin.isatty():
        raise RuntimeError("Run interactively as a dedicated unprivileged Linux account")
    if not 1024<=args.port<=65535:
        raise RuntimeError("Choose a non-privileged port")
    owner=int(input("Your numeric Telegram user ID: ").strip())
    if owner<=0:
        raise RuntimeError("Invalid owner ID")
    domain=input("HTTPS hostname (e.g. fpl.example.com): ").strip().lower()
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,63}",domain) or ".." in domain:
        raise RuntimeError("Use a DNS hostname without protocol/path")
    home=Path.home()
    config=home/".config/hexfpl-manager"
    private_dir(config)
    secret(config/"bot-token","Telegram bot token",20)
    secret(config/"vault-passphrase","Existing FPL vault passphrase",12)
    vault=home/".local/share/hexfpl-manager"
    private_dir(vault)
    if not (vault/"session.enc").is_file():
        print("No existing FPL vault. Mini App will show disconnected state until restored.")
    # Build and run synthetic checks before installing any service.
    run(sys.executable,"-m","venv",ROOT/".venv")
    python=ROOT/".venv/bin/python"
    run(python,"-m","pip","install","-r","auth_lab/requirements-web.txt","requests")
    run(python,"auth_lab/run_checks.py")
    run("npm","--prefix","web","install","--no-audit","--no-fund")
    run("npm","--prefix","web","run","build")
    units=home/".config/systemd/user"
    units.mkdir(parents=True,exist_ok=True)
    path=units/SERVICE
    if path.is_symlink():
        raise RuntimeError("Refusing symlink service unit")
    path.write_text(unit(ROOT,config,owner,args.port,args.lineup_save),encoding="utf-8")
    print("\nService prepared (not started). Configure HTTPS first.")
    print("Run: systemctl --user daemon-reload")
    print("Run: systemctl --user enable --now "+SERVICE)
    print("For persistence after SSH logout: sudo loginctl enable-linger "+getpass.getuser())
    print("Caddy reverse proxy example (merge into existing configuration):")
    print(domain+" {\n    reverse_proxy 127.0.0.1:"+str(args.port)+"\n}")
    print("BotFather menu URL: https://"+domain+"/")
    print("Keep backend port private; configure login rate limits at your reverse proxy.")
    print("Existing vault is single-owner. Stop old instance before moving it; never run two refreshers.")
    print("No automated first-time FPL OAuth linking; provider authorization is still required.")

if __name__=="__main__":
    try:
        main()
    except (RuntimeError,ValueError,OSError,subprocess.CalledProcessError) as e:
        print("Setup failed:",type(e).__name__,file=sys.stderr)
        sys.exit(1)
