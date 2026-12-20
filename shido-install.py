"""Shido temporary hold candidate. Stage by default. Local systemd FilePV only."""
import argparse,hashlib,http.client,io,json,os,platform,pwd,re,shutil,subprocess,sys,tarfile,tempfile,time
from pathlib import Path
C=51370000
CHAIN='shido_9008-1'
NAME='Shido-Phase1-51370000'
DEST=Path('/opt/shido-hold-51370000')
ROOT=Path('/etc/systemd/system')
ARCHIVE='2992d7762def854d1af74bb5e5dd636a57102524b1103c8e26a7722da5b63891'
DIGEST={'shidod':'a61551fbb0c2353c439cd2285d74fc4c7477b0e7b497a1d2b9ebd8802ca177f2',
'libwasmvm.x86_64.so':'df9bb3c1d5e7fbe9a0e9591a630a9d735d6a61bb5187269b68311deabbb7bd2d',
'observe.py':'d75fc04cfcd341091bdaa506a41985e51935dc40425c5892b596bba8e4e8087d'}
def need(ok,msg):
 if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def safe(d):
 st=d.stat()
 need(d.is_dir() and not d.is_symlink() and st.st_uid==0 and not st.st_mode&0o022,'unsafe directory '+str(d))
def verify(d):
 safe(d)
 for n,h in DIGEST.items():
  p=d/n
  need(not p.is_symlink() and p.is_file() and p.stat().st_uid==0 and not p.stat().st_mode&0o022 and sha(p.read_bytes())==h,'invalid '+n)
def stage():
 safe(DEST.parent)
 if not DEST.exists():
  raw=Path(NAME+'.tar.gz').read_bytes()
  need(sha(raw)==ARCHIVE,'wrong archive')
  tmp=Path(tempfile.mkdtemp(dir=DEST.parent))
  try:
   with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as t:
    for n in DIGEST:
     member=t.getmember(NAME+'/'+('shidod-hold' if n=='shidod' else n))
     need(member.isfile(),'unexpected archive entry')
     p=tmp/n
     p.write_bytes(t.extractfile(member).read())
     p.chmod(0o755 if n=='shidod' else 0o644)
   verify(tmp)
   tmp.chmod(0o755)
   tmp.rename(DEST)
  finally:
   if tmp.exists():shutil.rmtree(tmp)
 verify(DEST)
def run(*a):
 return subprocess.check_output(a,text=True,timeout=120).strip()
def prop(unit,key):
 return run('systemctl','show',unit,'-p',key,'--value')
def plan(exe,args,declared):
 need(re.fullmatch(r'/[A-Za-z0-9._/+@-]+/shidod',exe) and args[:2]==[exe,'start'],'requires direct shidod start')
 tail=args[2:]
 if len(tail)==1 and tail[0].startswith('--home='):home=tail[0][7:]
 elif len(tail)==2 and tail[0]=='--home':home=tail[1]
 elif not tail:home=None
 else:raise ValueError('custom start flags require manual review')
 need(home is None or re.fullmatch(r'/[A-Za-z0-9._/@+-]+',home),'unusual home path')
 need(declared.count('argv[]=')==1 and 'path='+exe+' ; argv[]='+' '.join(args)+' ;' in declared,'running command differs from systemd')
 return home,('[Service]\nEnvironment="SHIDO_HOLD_BOUNDARY='+CHAIN+'@'+str(C)+'"\nEnvironment="LD_LIBRARY_PATH='+str(DEST)+'"\nExecStart=\nExecStart='+str(DEST/'shidod')+' '+' '.join(args[1:])+'\n')
def rpc(port):
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=4)
 try:
  c.request('GET','/status')
  return json.loads(c.getresponse().read(1048576))['result']
 finally:c.close()
def inspect(unit):
 need(prop(unit,'ActiveState')=='active' and prop(unit,'NeedDaemonReload')=='no','service inactive or has pending systemd edits')
 pid=int(prop(unit,'MainPID'))
 need(pid>1,'missing daemon')
 p=Path('/proc')/str(pid)
 exe=os.readlink(p/'exe')
 args=(p/'cmdline').read_bytes().decode().rstrip(chr(0)).split(chr(0))
 home,conf=plan(exe,args,prop(unit,'ExecStart'))
 user=prop(unit,'User') or 'root'
 account=pwd.getpwuid(int(user)) if user.isdigit() else pwd.getpwnam(user)
 need(p.stat().st_uid==account.pw_uid,'service user differs')
 env=dict(v.split('=',1) for v in (p/'environ').read_bytes().decode().split(chr(0)) if '=' in v)
 need(not any(env.get(k) for k in ('LD_LIBRARY_PATH','LD_PRELOAD','SHIDO_HOLD_BOUNDARY','SHIDOD_HOME','SHIDO_HOME','SHIDOD_PRIV_VALIDATOR_LADDR','SHIDOD_HALT_HEIGHT')),'custom runtime settings need review')
 base=Path(home or env.get('HOME',account.pw_dir)+'/.shidod')
 cfg=(base/'config/config.toml').read_text()
 need(re.search(r'(?m)^\s*priv_validator_laddr\s*=\s*""\s*(?:#.*)?$',cfg) and (base/'data/priv_validator_state.json').is_file(),'requires standard local signer')
 return pid,user,conf,base
def status(port):
 s=rpc(port)
 need(s['node_info']['network']==CHAIN and s['sync_info']['catching_up'] is False,'wrong chain or catching up')
 h=int(s['sync_info']['latest_block_height'])
 need(0<h<C,'cutoff reached or invalid height')
 return h,s['validator_info']['address']
def main():
 a=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
 a.add_argument('--unit',default='shidod.service')
 a.add_argument('--port',type=int,default=26657)
 mode=a.add_mutually_exclusive_group()
 mode.add_argument('--simulate',action='store_true',help='Read-only preview after staging. No service changes.')
 mode.add_argument('--activate',choices=[str(C)])
 opts=a.parse_args()
 unit=opts.unit
 need(os.geteuid()==0 and platform.system()=='Linux' and platform.machine()=='x86_64','run with sudo on Linux amd64')
 need(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@-]*\.service',unit) and 0<opts.port<65536,'invalid unit or port')
 os.environ['PATH']='/usr/sbin:/usr/bin:/sbin:/bin'
 os.umask(0o022)
 pid,user,conf,base=inspect(unit)
 h,addr=status(opts.port)
 print('Service',unit,'user',user,'local height',h,'validator',addr)
 folder=ROOT/(unit+'.d')
 drop=folder/'99-shido-hold-51370000.conf'
 if opts.simulate:
  print('SIMULATION ONLY. Checking existing staged files.')
  need(DEST.exists(),'run staging first')
  verify(DEST)
  need((DEST/'shidod').stat().st_mode & 0o111 == 0o111,'staged binary lacks execute permissions')
  safe(ROOT)
  if os.path.lexists(folder):safe(folder)
  need(not os.path.lexists(drop),'override already exists')
  print('Staged hashes match. Blocks remaining at local observation',C-h)
  print('Would create',drop)
  print(conf,end='')
  print('Would run systemctl daemon-reload and then systemctl restart',unit)
  print('PASS - preview only. No files installed, no service changes, no activation.')
  return
 stage()
 if not opts.activate:
  print('STAGED ONLY. Existing service unchanged. Wait for coordinated activation.')
  return
 need(input('Only in your assigned slot with coordinator approval and one local signer. Type HOLD 51370000 to restart: ')=='HOLD 51370000','cancelled')
 need(inspect(unit)==(pid,user,conf,base) and status(opts.port)[1]==addr,'node changed')
 safe(ROOT)
 folder.mkdir(exist_ok=True)
 safe(folder)
 with drop.open('x') as f:f.write(conf)
 print('Override installed at',drop,'No automatic rollback.',flush=True)
 run('systemctl','daemon-reload')
 need('argv[]='+str(DEST/'shidod')+' start ' in prop(unit,'ExecStart'),'override not effective')
 need(status(opts.port)[1]==addr and int(prop(unit,'MainPID'))==pid,'node changed before restart')
 run('systemctl','restart',unit)
 end=time.monotonic()+120
 while time.monotonic()<end:
  time.sleep(3)
  now=int(prop(unit,'MainPID'))
  if now<=1:continue
  p=Path('/proc')/str(now)
  need(os.path.samefile(p/'exe',DEST/'shidod'),'unexpected running binary')
  try:s=rpc(opts.port)
  except (OSError,http.client.HTTPException):continue
  if s['sync_info']['catching_up']:continue
  need(s['node_info']['network']==CHAIN and s['validator_info']['address']==addr,'unexpected node identity')
  need(str(DEST/'libwasmvm.x86_64.so') in (p/'maps').read_text(),'wrong runtime')
  logs=run('journalctl','--no-pager','-b','-u',unit,'_PID='+str(now),'-o','cat')
  if any('Shido signing cutoff enabled' in l and CHAIN in l and str(C) in l for l in logs.splitlines()):
   print('Hold enabled',addr,'at',C,'current height',s['sync_info']['latest_block_height'])
   return
 raise ValueError('activation unconfirmed')
if __name__=='__main__':
 try:main()
 except Exception as e:
  print('STOP',str(e) if isinstance(e,(ValueError,OSError)) else type(e).__name__)
  if '--activate' in sys.argv:print('Report to coordinator immediately. Override may be active. Do not retry or reset signing state.')
  sys.exit(1)
