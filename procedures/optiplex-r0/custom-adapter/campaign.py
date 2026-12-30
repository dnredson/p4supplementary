#!/usr/bin/env python3
import argparse,csv,hashlib,json,os,random,subprocess,time
from pathlib import Path
from analyze import analyze
R=Path(__file__).resolve().parent
os.environ.setdefault("DOCKER_API_VERSION","1.43")

def run_cmd(cmd,**kwargs):return subprocess.run(cmd,check=True,**kwargs)
def cmd(c,role,rel,*extra):
    limit=[]
    if role=='send':
        duration=int(extra[extra.index('--duration')+1]);limit=['timeout','--kill-after=5s',str(duration*3+20)+'s']
    return ['docker','exec',c,*limit,'python3','/experiment/endpoint.py',role,'--out','/experiment/'+str(rel),*extra]
def wait_ready(p,path):
    for _ in range(200):
        if p.poll() is not None:raise RuntimeError('Receiver exited; inspect receiver.log')
        if (path/'ready').exists():return
        time.sleep(.1)
    raise RuntimeError('Receiver not ready; inspect receiver.log')
def rel(path):return path.relative_to(R)
def probe(path):
    path.mkdir(parents=True,exist_ok=False)
    with (path/'receiver.log').open('w') as rf,(path/'sender.log').open('w') as sf:
        p=subprocess.Popen(cmd('p4fh-h2','probe_rx',rel(path)),stdout=rf,stderr=subprocess.STDOUT)
        try:
            wait_ready(p,path);run_cmd(cmd('p4fh-h1','probe_tx',rel(path)),stdout=sf,stderr=subprocess.STDOUT,timeout=10)
            if p.wait(timeout=15)!=0:raise RuntimeError('Probe rejected; inspect probe.json and logs')
        finally:
            if p.poll() is None:p.terminate();p.wait()
    print('Probe PASS: custom 123 and TCP destination forwarded; custom 124 and wrong destination dropped; timestamp and field2 intact.')
def measure(path,proto,rate,duration,warm,tail,seed,socket_mode):
    path.mkdir(); extra=['--protocol',proto,'--rate',str(rate),'--duration',str(duration),'--seed',str(seed),'--socket-mode',socket_mode]
    with (path/'receiver.log').open('w') as rf,(path/'sender.log').open('w') as sf:
        p=subprocess.Popen(cmd('p4fh-h2','receive',rel(path),*extra),stdout=rf,stderr=subprocess.STDOUT)
        try:
            wait_ready(p,path);run_cmd(cmd('p4fh-h1','send',rel(path),*extra),stdout=sf,stderr=subprocess.STDOUT,timeout=duration*3+40);time.sleep(2)
        finally:
            (path/'stop').touch()
            try: rc=p.wait(timeout=15)
            except subprocess.TimeoutExpired:p.terminate();p.wait();raise RuntimeError('Receiver stop timeout')
        if rc:raise RuntimeError('Receiver failed; inspect receiver.log')
    return analyze(path,warm,tail)
def snapshot(path):
    names=['p4fh-h1','p4fh-h2','p4fh-s1','p4fh-s2']; (path/'docker_inspect.json').write_bytes(subprocess.check_output(['docker','inspect',*names])); (path/'lscpu.txt').write_bytes(subprocess.check_output(['lscpu']))
    for s in names[2:]:
        (path/(s+'-rules.txt')).write_bytes(subprocess.check_output(['docker','exec','-i',s,'simple_switch_CLI','--thrift-port','9090'],input=b'table_dump MyIngress.ipv4_lpm\ntable_dump MyIngress.meuProtocolo_table\ntable_dump MyIngress.tcp_table\n',stderr=subprocess.STDOUT))
    hashes={str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [*R.glob('*.py'),*R.glob('*.sh'),*R.glob('build/*.py'),*R.glob('build/*.p4'),*R.glob('build/*.json')]};(path/'sha256.json').write_text(json.dumps(hashes,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--probe',action='store_true');g.add_argument('--pilot',action='store_true');g.add_argument('--full',action='store_true');p.add_argument('--out',required=True);p.add_argument('--socket-mode',choices=['persistent','per-packet'],default='persistent');p.add_argument('--only',choices=['tcp100','custom100','tcp400','custom400']);p.add_argument('--accept-adapter',action='store_true');a=p.parse_args()
    if not a.accept_adapter:p.error('Explicit --accept-adapter required: this is not a recovered native P4 generator.')
    if os.geteuid()!=0:p.error('Run with sudo in dedicated guest')
    out=(R/a.out).resolve();rel(out)
    prepared=json.loads((R/'build/prepared_sha256.json').read_text())
    if not all(hashlib.sha256((R/'build'/k).read_bytes()).hexdigest()==v for k,v in prepared.items()):raise SystemExit('Prepared sources changed; abort')
    marker=R/'build/setup_complete.json'
    if not marker.is_file():raise SystemExit('Setup has not completed in this directory; do not run probe yet')
    compiled=json.loads(marker.read_text())
    if hashlib.sha256((R/'build/generated.json').read_bytes()).hexdigest()!=compiled['compiled_sha256']:raise SystemExit('Compiled JSON changed; abort')
    for c in ['p4fh-h1','p4fh-h2','p4fh-s1','p4fh-s2']:
        info=json.loads(subprocess.check_output(['docker','inspect',c]))[0]
        if not info['State']['Running'] or info['Config']['Labels'].get('p4ff.owner')!='flowforge-historical-adapter':raise SystemExit('Missing or invalid experimental container: '+c)
        mount=next((m for m in info['Mounts'] if m['Destination']=='/experiment'),None)
        if not mount or Path(mount['Source']).resolve()!=R:raise SystemExit('Container belongs to another directory: '+c)
        if c in ['p4fh-s1','p4fh-s2']:
            actual=subprocess.check_output(['docker','exec',c,'sha256sum',compiled['shared_code_dir']+'/generated.json'],text=True).split()[0]
            if actual!=compiled['compiled_sha256']:raise SystemExit('Pipeline mismatch: '+c)
    if a.only and not a.pilot:p.error('--only requires --pilot')
    if a.probe:probe(out);raise SystemExit(0)
    out.mkdir(parents=True,exist_ok=False);snapshot(out);probe(out/'probe')
    duration,warm,tail=(1920,60,60) if a.full else (64,2,2)
    plan=[(p,r) for p in ['tcp','custom'] for r in [100,200,300,400]];random.Random(42).shuffle(plan)
    if a.only:plan=[(p,r) for p,r in plan if p+str(r)==a.only]
    (out/'plan.json').write_text(json.dumps({'plan':plan,'duration':duration,'warm':warm,'tail':tail,'seed':42,'mode':'historical-adapter','socket_mode':a.socket_mode},indent=2));rows=[]
    for proto,rate in plan:
        print('Running',proto,rate,flush=True)
        m=measure(out/('%s_%d'%(proto,rate)),proto,rate,duration,warm,tail,42+rate,a.socket_mode);rows.append(m)
        with (out/'summary.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(m));w.writeheader();w.writerows(rows)
        print(json.dumps(m),flush=True)
        if a.full and not m['gate']:raise SystemExit('Failed gate; preserve all output; investigate before further full runs')
    print('Approved:',sum(r['gate'] for r in rows),'/',len(rows));raise SystemExit(0 if all(r['gate'] for r in rows) else 2)
