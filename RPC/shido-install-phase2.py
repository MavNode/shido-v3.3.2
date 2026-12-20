"""Stage RC1 by default. Use --rpc only for a dedicated non-validator RPC service."""
import argparse
import sys
import hashlib
import io
import os
from pathlib import Path
import platform
import shutil
import stat
import tempfile
import zipfile

ARCHIVE = 'Shido-Phase2-3.3.2-rc.1-linux-amd64.zip'
DEST = Path('/opt/shido-recovery-3.3.2-rc.1')
FILES = {
    'shidod': 'b7dc8e61efb869eb780323e562079769ed8b3b8c7ef98ca479b0f4001f40fa47',
    'libwasmvm.x86_64.so': '7f44bbf01efa3faef2de12fa7b6bdf304aadbcbae2fb0d99cdaa5531e99dd8e7',
}
LIMIT = 240 * 1024 * 1024

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()
def check_bytes(name, data):
    require(hashlib.sha256(data).hexdigest() == FILES[name], 'Checksum mismatch for ' + name)
    require(data[:6] == b'\x7fELF\x02\x01' and data[18:20] == b'\x3e\x00', 'Expected Linux amd64 ELF')

def read_zip(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= LIMIT, 'Missing or invalid ZIP')
    with zipfile.ZipFile(io.BytesIO(path.read_bytes())) as z:
        require(sorted(z.namelist()) == sorted(FILES), 'Unexpected or duplicate archive members')
        result = {}
        for member in z.infolist():
            require(0 < member.file_size <= LIMIT and stat.S_ISREG(member.external_attr >> 16), 'Invalid ZIP member')
            data = z.read(member)
            check_bytes(member.filename, data)
            result[member.filename] = data
        return result

def safe_dir(directory):
    st = directory.lstat()
    require(stat.S_ISDIR(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022, 'Unsafe directory ' + str(directory))

def verify(directory):
    safe_dir(directory)
    require(sorted(p.name for p in directory.iterdir()) == sorted(FILES), 'Existing directory contains unexpected files')
    for name in FILES:
        path = directory / name
        st = path.lstat()
        mode = 0o755 if name == 'shidod' else 0o644
        require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and stat.S_IMODE(st.st_mode) == mode and st.st_size <= LIMIT, 'Unsafe installed file')
        check_bytes(name, path.read_bytes())

def install(files, preview):
    safe_dir(DEST.parent)
    if os.path.lexists(DEST):
        verify(DEST)
        print('Already staged and verified at', DEST)
        return
    if preview:
        print('Would install verified files at', DEST)
        return
    require(os.geteuid() == 0, 'Use sudo for staging')
    tmp = Path(tempfile.mkdtemp(dir=DEST.parent))
    try:
        for name, data in files.items():
            f = tmp / name
            f.write_bytes(data)
            f.chmod(0o755 if name == 'shidod' else 0o644)
        verify(tmp)
        tmp.chmod(0o755)
        require(not os.path.lexists(DEST), 'Target appeared during staging')
        tmp.rename(DEST)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)
    verify(DEST)
    print('Staged and verified at', DEST)

import base64
import http.client
import json
import re
import subprocess
import time

CUT = 51370000
CHAIN = 'shido_9008-1'
BLOCK = '272BDD312D080975EC6F6CF17D26C516FEE49847420E7F85C629D9A4D2FDCB6A'
ROOT_HASH = '798F43B35D3C1209C9661D60245CFBD64A072DEB680B4013D5A057369CAD9892'
OLD = Path('/opt/shido-hold-51370000')
HOLD = 'a61551fbb0c2353c439cd2285d74fc4c7477b0e7b497a1d2b9ebd8802ca177f2'
SYSTEM = Path('/etc/systemd/system')
PROC = Path('/proc')
BOUNDARY = CHAIN + '@' + str(CUT)

def ctl(*args):
    return subprocess.check_output(['/usr/bin/systemctl', *args], text=True, timeout=180).strip()

def prop(unit, key):
    return ctl('show', unit, '-p', key, '--value')

def rpc(port, route):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        conn.request('GET', '/' + route)
        r = conn.getresponse()
        require(r.status == 200, 'local RPC unavailable')
        return json.loads(r.read(1048576))['result']
    finally:
        conn.close()

def config(argv):
    require(argv[:2] == [str(OLD/'shidod'), 'start'], 'Expected the Phase 1 hold service')
    tail = argv[2:]
    if not tail:
        home = None
    elif len(tail) == 1 and tail[0].startswith('--home='):
        home = tail[0][7:]
    elif len(tail) == 2 and tail[0] == '--home':
        home = tail[1]
    else:
        raise ValueError('Custom start options require manual review')
    require(home is None or re.fullmatch(r'/[A-Za-z0-9._/@+-]+', home), 'Unsupported home')
    cmd = str(DEST/'shidod') + ' ' + ' '.join(argv[1:])
    override = ('[Service]\nUnsetEnvironment=SHIDO_HOLD_BOUNDARY\n'
                'Environment="LD_LIBRARY_PATH=' + str(DEST) + '"\n'
                'ExecStart=\nExecStart=' + cmd + '\n')
    return home, cmd, override

def rpc_config(argv):
    require(len(argv)>=2 and argv[1]=='start' and re.fullmatch(r'/[A-Za-z0-9._/@+-]+/shidod',argv[0]), 'Expected direct shidod start')
    require(all(re.fullmatch(r'[A-Za-z0-9_.,:/@+=-]+',a) for a in argv), 'Unsupported command quoting or expansion')
    options = {}
    args = iter(argv[2:])
    for arg in args:
        flag, eq, value = arg.partition('=')
        require(flag.startswith('--') and flag not in options, 'Unexpected or duplicate arguments')
        if not eq:
            value = next(args, '')
        require(value and not value.startswith('-'), 'Use explicit option values')
        require(flag in ('--home','--chain-id','--minimum-gas-prices','--pruning','--log_level','--log-level',
                         '--log_format','--log-format','--p2p.laddr','--p2p.persistent_peers','--p2p.seeds',
                         '--rpc.laddr','--api.enable','--api.address','--grpc.enable','--grpc.address',
                         '--json-rpc.enable','--json-rpc.api','--json-rpc.address','--json-rpc.ws-address'),
                'Unsupported RPC start option. Operator review required.')
        options[flag] = value
    require(options.get('--chain-id',CHAIN)==CHAIN,'Wrong chain flag')
    home=options.get('--home')
    require(not home or home.startswith('/'),'Use absolute node home')
    cmd=str(DEST/'shidod')+' '+' '.join(argv[1:])
    if '--chain-id' not in options:
        cmd+=' --chain-id '+CHAIN
    return home,cmd,('[Service]\nUnsetEnvironment=SHIDO_HOLD_BOUNDARY\nEnvironment="LD_LIBRARY_PATH='+str(DEST)+'"\nExecStart=\nExecStart='+cmd+'\n')

def check_listener(proc,port):
    # Refuse an unrelated RPC daemon or reverse proxy on a shared host.
    sockets=set()
    for fd in (proc/'fd').iterdir():
        try:
            sockets.add(os.readlink(fd))
        except FileNotFoundError:
            continue
    for table in ('tcp','tcp6'):
        path=proc/'net'/table
        if not path.exists():
            continue
        for line in path.read_text().splitlines()[1:]:
            fields=line.split()
            ip,number=fields[1].split(':')
            if fields[3]=='0A' and int(number,16)==port and ip in ('0100007F','00000000','0'*32,'0000000000000000FFFF00000100007F'):
                if 'socket:['+fields[9]+']' in sockets:
                    return
    raise ValueError('Local RPC port does not belong to selected service')

def identity(port, rpc_mode=False):
    status = rpc(port, 'status')
    sync = status['sync_info']
    require(status['node_info']['network'] == CHAIN and sync['catching_up'] is False, 'Wrong network or syncing')
    require(int(sync['latest_block_height']) == CUT and sync['latest_block_hash'] == BLOCK, 'Wrong halt block')
    info = rpc(port, 'abci_info')['response']
    require(int(info['last_block_height']) == CUT and
            base64.b64decode(info['last_block_app_hash'], validate=True).hex().upper() == ROOT_HASH,
            'Wrong application state')
    v = status['validator_info']
    require(re.fullmatch('[A-F0-9]{40}',v['address']), 'Invalid consensus address')
    if rpc_mode:
        require(int(v['voting_power'])==0,'RPC mode refuses validators')
        roster=rpc(port,'validators?height=51370000&per_page=100')
        rows=roster['validators']
        require(int(roster['block_height'])==CUT and len(rows)==int(roster['total'])==17 and
                len({row['address'] for row in rows})==17 and
                all(row['address'].upper()!=v['address'] for row in rows),'RPC identity in validator set or incomplete roster')
    else:
        require(int(v['voting_power'])>0,'Expected active validator')
    return v['address']

def signer(home, rpc_mode=False):
    path = home/'data/priv_validator_state.json'
    require(path.is_file() and not path.is_symlink() and path.stat().st_size < 16384, 'Unknown signing state')
    raw = path.read_bytes()
    if rpc_mode:
        state=json.loads(raw)
        require(int(state['height'])==int(state['round'])==int(state['step'])==0 and
                not state.get('signature') and not state.get('signbytes'), 'RPC mode requires unused signing state')
    else:
        require(0 < int(json.loads(raw)['height']) <= CUT, 'Unexpected last signed height')
    return hashlib.sha256(raw).digest()

def environment(proc):
    return dict(v.split('=',1) for v in (proc/'environ').read_bytes().decode().split(chr(0)) if '=' in v)

def inspect(unit, port, rpc_mode=False):
    safe_dir(DEST.parent)
    verify(DEST)
    safe_dir(SYSTEM)
    folder = SYSTEM/(unit + '.d')
    if not rpc_mode or os.path.lexists(folder):
        safe_dir(folder)
    first = folder/'99-shido-hold-51370000.conf'
    drop = folder/'zz-shido-recovery-51370001.conf'
    require(not os.path.lexists(drop), 'Existing recovery override. Do not retry.')
    if rpc_mode:
        require(not os.path.lexists(first),'RPC mode refuses a Phase 1 override')
    else:
        require(first.is_file() and not first.is_symlink() and first.stat().st_uid == 0 and
            not first.stat().st_mode & 0o022, 'Expected Phase 1 installer override')
    require(prop(unit,'ActiveState') == 'active' and prop(unit,'NeedDaemonReload') == 'no', 'Hold must be active without pending edits')
    require(not prop(unit,'EnvironmentFiles'), 'EnvironmentFile requires operator review')
    pid = int(prop(unit,'MainPID'))
    require(pid > 1, 'No running daemon')
    p = PROC/str(pid)
    if not rpc_mode:
        require(os.readlink(p/'exe') == str(OLD/'shidod') and sha((p/'exe').read_bytes()) == HOLD, 'Incorrect hold binary')
    argv = (p/'cmdline').read_bytes().decode().rstrip(chr(0)).split(chr(0))
    env = environment(p)
    if rpc_mode:
        custom,cmd,conf=rpc_config(argv)
        require(os.path.samefile(p/'exe',argv[0]) and os.readlink(p/'exe') not in (str(OLD/'shidod'),str(DEST/'shidod')), 'Wrong RPC daemon')
        require(not env.get('SHIDO_HOLD_BOUNDARY') and not env.get('LD_LIBRARY_PATH'),'Custom runtime or hold configuration')
        require('argv[]='+' '.join(argv)+' ;' in prop(unit,'ExecStart'),'Service arguments differ')
        check_listener(p,port)
    else:
        custom, cmd, conf = config(argv)
        expected = ('[Service]\nEnvironment="SHIDO_HOLD_BOUNDARY='+BOUNDARY+'"\nEnvironment="LD_LIBRARY_PATH='+str(OLD)+'"\nExecStart=\nExecStart='+' '.join(argv)+'\n')
        require(first.read_text() == expected and 'argv[]='+' '.join(argv)+' ;' in prop(unit,'ExecStart'), 'Nonstandard hold configuration')
        require(env.get('SHIDO_HOLD_BOUNDARY') == BOUNDARY and env.get('LD_LIBRARY_PATH') == str(OLD), 'Wrong hold settings')
    require(not any(env.get(k) for k in ('LD_PRELOAD','SHIDOD_HOME','SHIDO_HOME','SHIDOD_PRIV_VALIDATOR_LADDR','SHIDOD_HALT_HEIGHT')), 'Custom environment')
    home = Path(custom or env['HOME']+'/.shidod')
    require(home.is_absolute(), 'Missing absolute node home')
    cfg = (home/'config/config.toml').read_text()
    for key, value in [('priv_validator_laddr',''),('priv_validator_key_file','config/priv_validator_key.json'),('priv_validator_state_file','data/priv_validator_state.json')]:
        require(re.search(r'(?m)^\s*'+key+r'\s*=\s*"'+re.escape(value)+r'"\s*(?:#.*)?$',cfg), 'Unsupported signer configuration')
    keyfile = home/'config/priv_validator_key.json'
    require(keyfile.is_file() and not keyfile.is_symlink(), 'Local signer file unavailable')
    if rpc_mode:
        require(not any(k.endswith('PRIV_VALIDATOR_LADDR') and v for k,v in env.items()),'External signer environment')
    addr = identity(port,rpc_mode)
    return pid, prop(unit,'User') or 'root', home, signer(home,rpc_mode), addr, drop, cmd, conf

def switch(unit, port, activate, rpc_mode=False):
    require(os.geteuid() == 0, 'Use sudo for service inspection')
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@-]*\.service',unit) and 0 < port < 65536, 'Invalid service or RPC port')
    plan = inspect(unit, port,rpc_mode)
    pid, user, home, state, addr, drop, cmd, conf = plan
    print('Verified cutoff', CUT, 'RPC' if rpc_mode else 'validator', addr, 'service', unit, 'user', user)
    print('Proposed override', drop)
    print(conf, end='')
    if not activate:
        print('Preview only. No service changes.')
        return
    phrase='RPC RESTART 51370001' if rpc_mode else 'RESTART 51370001'
    require(input('Only after coordinated approval. Type '+phrase+' to proceed: ')==phrase,'Cancelled')
    require(inspect(unit, port,rpc_mode) == plan, 'State changed during confirmation')
    if rpc_mode:
        drop.parent.mkdir(mode=0o755,exist_ok=True)
        safe_dir(drop.parent)
    print('Stopping the selected service. On any failure contact the coordinator. No automatic rollback.',flush=True)
    ctl('stop',unit)
    require(prop(unit,'ActiveState') == 'inactive' and prop(unit,'MainPID') == '0' and not (PROC/str(pid)).exists(), 'Old process still present')
    require(signer(home,rpc_mode) == state, 'Signer changed during shutdown')
    verify(DEST)
    with drop.open('x') as out:
        out.write(conf)
        out.flush()
        os.fsync(out.fileno())
    ctl('daemon-reload')
    require('argv[]='+cmd+' ;' in prop(unit,'ExecStart') and (prop(unit,'User') or 'root') == user and
            prop(unit,'ActiveState') == 'inactive' and prop(unit,'NeedDaemonReload') == 'no', 'Unexpected effective unit')
    require(signer(home,rpc_mode) == state, 'Signer changed before startup')
    ctl('start',unit)
    deadline = time.monotonic()+120
    while time.monotonic() < deadline:
        time.sleep(2)
        new = int(prop(unit,'MainPID'))
        if new <= 1:
            continue
        p = PROC/str(new)
        require(os.path.samefile(p/'exe',DEST/'shidod') and not environment(p).get('SHIDO_HOLD_BOUNDARY'), 'Unexpected running process')
        try:
            s = rpc(port,'status')
            app = rpc(port,'abci_info')['response']
        except (OSError, http.client.HTTPException):
            continue
        require(str(DEST/'libwasmvm.x86_64.so') in (p/'maps').read_text(), 'Unexpected runtime')
        require(s['node_info']['network']==CHAIN and s['validator_info']['address']==addr, 'Validator identity differs')
        if rpc_mode:
            check_listener(p,port)
            require(int(s['validator_info']['voting_power'])==0 and signer(home,True)==state, 'Unexpected RPC signer activity')
        height = int(app['last_block_height'])
        require(height >= CUT, 'Unexpected application height')
        if height == CUT:
            require(base64.b64decode(app['last_block_app_hash']).hex().upper()==ROOT_HASH, 'Unexpected halt hash')
        print('RC1 running, local application height',height,'RPC' if rpc_mode else 'validator',addr)
        print('Report status to coordinator. Local startup alone does not establish a network restart.')
        return
    raise ValueError('Startup unconfirmed. Do not reset signer state or revert the binary.')

def main():
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--simulate',action='store_true',help='Preview file installation')
    mode.add_argument('--preflight',action='store_true',help='Check the running service and preview changes')
    mode.add_argument('--activate',choices=['51370001'],help='Coordinated restart only')
    parser.add_argument('--rpc',action='store_true',help='Dedicated non-validator RPC without a Phase 1 hold')
    parser.add_argument('--unit',default='shidod.service')
    parser.add_argument('--port',type=int,default=26657)
    args = parser.parse_args()
    require(platform.system()=='Linux' and platform.machine()=='x86_64','Linux amd64 only')
    files = read_zip(Path(__file__).resolve().with_name(ARCHIVE))
    if args.preflight or args.activate:
        switch(args.unit,args.port,bool(args.activate),args.rpc)
        return
    install(files,args.simulate)
    print('No service or signer changes.')

if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as error:
        if any(arg.split('=')[0]=='--activate' for arg in sys.argv):
            print('Activation incomplete or unconfirmed. Report service status. Do not retry or roll back automatically.')
        raise SystemExit('STOP - '+str(error))
