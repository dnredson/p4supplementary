"""Prepared only. Requires an explicit researcher-authorized invocation for one condition.
Original generators are externally terminated after a 1920-second wall-time window.
No Poisson, Scapy implementation, kernel, image or VM resource is changed.
"""
import argparse,atexit,csv,hashlib,json,os,subprocess,time,uuid
from pathlib import Path
os.environ['DOCKER_API_VERSION']='1.43'
def dex(c,*args):return ['docker','exec',c,*args]
def run(cmd,**kw):return subprocess.run(cmd,check=True,**kw)
CHILDREN=[]
def signal_pidfile(container,path,signal):
    result=subprocess.run(dex(container,'cat',path),capture_output=True,text=True)
    if result.returncode==0 and result.stdout.strip().isdigit():subprocess.run(dex(container,'kill','-'+signal,result.stdout.strip()),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def cleanup_children():
    for process,stop in reversed(CHILDREN):
        if process.poll() is None:
            try:stop();process.wait(timeout=4)
            except Exception:
                process.terminate()
                try:process.wait(timeout=2)
                except Exception:pass
atexit.register(cleanup_children)
def inside_exists(c,path):return subprocess.run(dex(c,'test','-e',path),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0

def main(a):
 planbytes=a.plan.read_bytes();digest=hashlib.sha256(planbytes).hexdigest();plan=json.loads(planbytes)
 if not a.authorize_definitive or a.approved_plan_sha256!=digest:raise SystemExit('No approved plan hash and explicit --authorize-definitive; no collection started')
 condition=next(x for x in plan['conditions'] if x['id']==a.condition);proto=condition['protocol'];rate=condition['nominal_rate_msg_s'];duration=plan['real_collection_seconds']
 if proto=='custom' and a.adapter is None:raise SystemExit('--adapter required for Custom')
 if proto=='tcp' and (a.tcp_receiver is None or not a.tcp_receiver.is_file()):raise SystemExit('--tcp-receiver must name the reviewed historical timestamp/unit correction')
 assert duration==1920 and plan['number_of_slices']==32
 names=['ntcp-host1','ntcp-host2','ntcp-sw1','ntcp-sw2'] if proto=='tcp' else ['p4fh-h1','p4fh-h2','p4fh-s1','p4fh-s2']
 other=['p4fh-h1','p4fh-h2','p4fh-s1','p4fh-s2'] if proto=='tcp' else ['ntcp-host1','ntcp-host2','ntcp-sw1','ntcp-sw2']
 for name in names:
  info=json.loads(subprocess.check_output(['docker','inspect',name]))[0]
  if not info['State']['Running']:raise SystemExit('Reviewed topology not active: '+name)
 for name in other:
  info=subprocess.run(['docker','inspect','-f','{{.State.Running}}',name],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
  if info.returncode==0 and info.stdout.strip()=='true':raise SystemExit('Other experimental topology still active: '+name)
 if 'codex' in subprocess.check_output(['ps','-eo','comm='],text=True).lower():raise SystemExit('Codex active in guest')
 a.out.mkdir(parents=True,exist_ok=False);token=uuid.uuid4().hex;pidfile='/tmp/full-tx-'+token+'.pid';rxpid='/tmp/full-rx-'+token+'.pid';prefix='/tmp/full-observer-'+token
 meta=dict(condition=condition,plan_sha256=digest,real_collection_seconds=duration,termination='explicit external SIGTERM at deadline; preserve partial batch and all logs',measurement='32 equal real-time reception windows; source capture for actual transmitted count')
 (a.out/'plan.json').write_bytes(planbytes)
 (a.out/'containers-before.json').write_bytes(subprocess.check_output(['docker','inspect',*names]))
 with (a.out/'before.txt').open('x') as f:
  for c in names:f.write(c+'\n');f.flush();run(dex(c,'cat','/proc/net/dev'),stdout=f)
 if proto=='tcp':run(['docker','cp',str(a.tcp_receiver),names[1]+':/tmp/receiver_tcp.py'])
 observercode=(Path(__file__).with_name('source_observer.py')).read_bytes()
 observerlog=(a.out/'observer-original.txt').open('x');observererr=(a.out/'observer.err').open('x')
 obs=subprocess.Popen(['docker','exec','-i',names[0],'python3','-','--protocol',proto,'--iface','host1-p1-sw1-p1' if proto=='tcp' else 'fhh1','--prefix',prefix],stdin=subprocess.PIPE,stdout=observerlog,stderr=observererr)
 CHILDREN.append((obs,lambda:subprocess.run(dex(names[0],'touch',prefix+'.stop'),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)))
 obs.stdin.write(observercode);obs.stdin.close()
 for _ in range(200):
  if obs.poll() is not None:raise RuntimeError('Source capture stopped')
  if inside_exists(names[0],prefix+'.ready'):break
  time.sleep(.1)
 else:raise RuntimeError('Source capture not ready')
 rf=(a.out/'receiver-original.txt').open('x');re=(a.out/'receiver.err').open('x')
 if proto=='tcp':
  rxcmd=dex(names[1],'sh','-c','echo $$ > "$1"; exec python3 /tmp/receiver_tcp.py --protocol tcp --port 12345','sh',rxpid)
  source=['python3','/geradores/generator.py','--time',str(duration),'--mean',str(rate),'--interface','host1-p1-sw1-p1','--port','12345','--protocol','tcp','--target','10.0.2.2']
 else:
  local=a.adapter/'results'/('full-'+token);local.mkdir(parents=True,exist_ok=False);remote='/experiment/results/full-'+token
  rxcmd=dex(names[1],'python3','/experiment/custom_observer.py','--out',remote)
  source=['python3','/experiment/endpoint.py','send','--out',remote,'--protocol','custom','--rate',str(rate),'--duration',str(duration),'--seed',str(42+rate),'--socket-mode','per-packet']
 rx=subprocess.Popen(rxcmd,stdout=rf,stderr=re)
 CHILDREN.append((rx,(lambda:signal_pidfile(names[1],rxpid,'INT')) if proto=='tcp' else (lambda:(local/'stop').touch())))
 for _ in range(200):
  if rx.poll() is not None:raise RuntimeError('Receiver stopped')
  if proto=='custom':ready=(local/'ready').exists()
  else:
   idx=subprocess.check_output(dex(names[1],'cat','/sys/class/net/host2-p1-sw2-p2/ifindex'),text=True).strip()
   packet=subprocess.check_output(dex(names[1],'cat','/proc/net/packet'),text=True)
   ready=any(len(line.split())>4 and line.split()[4]==idx for line in packet.splitlines()[1:])
  if ready:break
  time.sleep(.1)
 else:raise RuntimeError('Receiver not ready')
 sf=(a.out/'generator-original.txt').open('x');se=(a.out/'generator.err').open('x')
 txcmd=dex(names[0],'sh','-c','echo $$ > "$1"; shift; exec "$@"','sh',pidfile,*source)
 startmono=time.monotonic_ns();startwall=time.time_ns();meta.update(start_ns=startwall,end_ns=startwall+duration*10**9,start_monotonic_ns=startmono)
 tx=subprocess.Popen(txcmd,stdout=sf,stderr=se)
 CHILDREN.append((tx,lambda:signal_pidfile(names[0],pidfile,'TERM')))
 meta['completed_real_interval']=False
 target=startmono+duration*10**9
 try:
  while time.monotonic_ns()<target:
   if rx.poll() is not None or obs.poll() is not None:raise RuntimeError('A capture stopped before the real-time deadline')
   if tx.poll() is not None:raise RuntimeError('Generator exited before the real-time deadline')
   time.sleep(min(.1,max(0,(target-time.monotonic_ns())/1e9)))
  meta['completed_real_interval']=True
 finally:
  meta['termination_requested_monotonic_ns']=time.monotonic_ns();meta['termination_requested_wall_ns']=time.time_ns()
  if tx.poll() is None:
   pid=subprocess.check_output(dex(names[0],'cat',pidfile),text=True).strip();run(dex(names[0],'kill','-TERM',pid))
  try:meta['generator_exit']=tx.wait(timeout=15)
  except subprocess.TimeoutExpired:
   run(dex(names[0],'kill','-KILL',pid));meta['generator_exit']=tx.wait(timeout=10);meta['forced_kill']=True
  time.sleep(3)
  if proto=='tcp':
   pid=subprocess.check_output(dex(names[1],'cat',rxpid),text=True).strip();run(dex(names[1],'kill','-INT',pid))
  else:(local/'stop').touch()
  meta['receiver_exit']=rx.wait(timeout=15)
  run(dex(names[0],'touch',prefix+'.stop'));meta['observer_exit']=obs.wait(timeout=15)
  for file in (rf,re,sf,se,observerlog,observererr):file.close()
  run(['docker','cp',names[0]+':'+prefix+'.csv',str(a.out/'source-transmitted.csv')])
  if proto=='custom':
   import shutil
   shutil.copytree(local,a.out/'custom-shared-output')
  with (a.out/'after.txt').open('x') as f:
   for c in names:f.write(c+'\n');f.flush();run(dex(c,'cat','/proc/net/dev'),stdout=f)
  meta['clock_residual_ns']=(meta['termination_requested_wall_ns']-startwall)-(meta['termination_requested_monotonic_ns']-startmono)
  meta['collection_window_is_fixed_half_open']=True
  meta['quality_flags']=dict(clock_residual_within_5ms=abs(meta['clock_residual_ns'])<=5_000_000,receiver_clean=meta['receiver_exit']==0,source_capture_clean=meta['observer_exit']==0)
  (a.out/'window.json').write_text(json.dumps(meta,indent=2))
  files=sorted(x for x in a.out.rglob('*') if x.is_file())
  (a.out/'FILES.sha256').write_text(''.join(hashlib.sha256(x.read_bytes()).hexdigest()+'  '+str(x.relative_to(a.out))+'\n' for x in files))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--condition',required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--adapter',type=Path);p.add_argument('--tcp-receiver',type=Path);p.add_argument('--authorize-definitive',action='store_true');p.add_argument('--approved-plan-sha256');a=p.parse_args();main(a)
