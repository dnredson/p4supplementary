"""Authorized Custom pilots, only after native TCP succeeds; no original source edits."""
import csv,json,os,subprocess,sys,time,traceback
from pathlib import Path
from collections import Counter
os.environ['DOCKER_API_VERSION']='1.43'
S=Path(os.environ['P4D_STAGE']);ROOT=S/'custom-adapter';OUT=ROOT/'results'/'authorized-pilot';A=S/'audit'
def command(args,**kw):return subprocess.run(args,check=True,**kw)
def processes(path):path.write_bytes(subprocess.check_output(['ps','-eo','pid,ppid,comm,args']))
def ensure_no_codex():
 if any('codex' in x.lower() for x in subprocess.check_output(['ps','-eo','comm='],text=True).splitlines()):raise RuntimeError('Codex active in VM')
def dex(container,*args):return ['docker','exec',container,*args]
def counters(path):
 with path.open('x') as f:
  for c in ['p4fh-h1','p4fh-s1','p4fh-s2','p4fh-h2']:
   f.write(c+'\n');f.flush();command(dex(c,'cat','/proc/net/dev'),stdout=f)
def ready(proc,path):
 for _ in range(200):
  if proc.poll() is not None:raise RuntimeError('Receiver exited before readiness')
  if path.exists():return
  time.sleep(.1)
 raise RuntimeError('Capture readiness timed out')
def probe():
 out=ROOT/'results'/'per-packet-probe';out.mkdir(parents=True,exist_ok=False);relative='/experiment/'+str(out.relative_to(ROOT))
 with (out/'receiver-original.txt').open('x') as rf,(out/'sender-original.txt').open('x') as sf:
  rx=subprocess.Popen(dex('p4fh-h2','python3','/experiment/endpoint.py','probe_rx','--out',relative),stdout=rf,stderr=subprocess.STDOUT)
  try:
   ready(rx,out/'ready');command(dex('p4fh-h1','python3','/experiment/probe_per_packet.py',relative),stdout=sf,stderr=subprocess.STDOUT,timeout=15)
   if rx.wait(timeout=20)!=0:raise RuntimeError('Forwarding/field probe failed')
  finally:
   if rx.poll() is None:rx.terminate();rx.wait()
 print('PER-PACKET PROBE PASS',json.dumps(json.loads((out/'probe.json').read_text())),flush=True)
def measure(rate):
 ensure_no_codex();out=OUT/('custom_'+str(rate));out.mkdir();relative='/experiment/'+str(out.relative_to(ROOT))
 counters(out/'before.txt');processes(out/'processes-before.txt')
 args=['--protocol','custom','--rate',str(rate),'--duration','64','--seed',str(42+rate),'--socket-mode','per-packet']
 with (out/'receiver-original.txt').open('x') as rf,(out/'receiver.err').open('x') as re,(out/'sender-original.txt').open('x') as sf,(out/'sender.err').open('x') as se:
  rx=subprocess.Popen(dex('p4fh-h2','python3','/experiment/custom_observer.py','--out',relative),stdout=rf,stderr=re)
  try:
   ready(rx,out/'ready');start=time.time_ns();mono=time.monotonic_ns()
   command(dex('p4fh-h1','python3','/experiment/endpoint.py','send','--out',relative,*args),stdout=sf,stderr=se,timeout=316)
   end=time.time_ns();endmono=time.monotonic_ns()
   (out/'driver-timing.json').write_text(json.dumps(dict(start_ns=start,end_ns=end,duration_docker_exec_s=(endmono-mono)/1e9,wall_clock_elapsed_s=(end-start)/1e9,nominal_duration_s=64,nominal_rate_msg_s=rate),indent=2));time.sleep(3)
  finally:
   (out/'stop').touch()
   try:code=rx.wait(timeout=15)
   except subprocess.TimeoutExpired:rx.terminate();rx.wait();raise RuntimeError('Receiver failed to stop')
  if code:raise RuntimeError('Receiver failed')
 counters(out/'after.txt');processes(out/'processes-after.txt');ensure_no_codex()
 tx=list(csv.DictReader((out/'tx.csv').open()));rx=list(csv.DictReader((out/'rx.csv').open()));integrity=list(csv.DictReader((out/'integrity.csv').open()))
 if len(rx)!=len(integrity) or any(r['integrity_ok']!='True' for r in integrity):raise RuntimeError('Custom fields corrupted or capture mismatch')
 for r,i in zip(rx,integrity):
  if ((int(r['tx_ns'])//1000)&0xffffffff)!=int(i['timestamp_u32']):raise RuntimeError('Timestamp identity mismatch')
 tc=Counter(int(r['tx_ns']) for r in tx);rc=Counter(int(r['tx_ns']) for r in rx)
 if rc-tc:raise RuntimeError('Unknown or excess timestamp copies')
 with (out/'latency-individual.csv').open('x',newline='') as f:
  w=csv.writer(f);w.writerow(['tx_ns','rx_ns','delay_ms'])
  for r in rx:
   t=int(r['tx_ns']);receive=int(r['rx_ns']);delay=(receive-t)/1e6
   if delay<0:raise RuntimeError('Negative delay')
   w.writerow([t,receive,delay])
 print('CUSTOM COMPLETE',rate,'sent',len(tx),'received',len(rx),'elapsed',json.loads((out/'driver-timing.json').read_text())['duration_docker_exec_s'],flush=True)
try:
 print('Waiting for native TCP; Custom remains inactive.',flush=True)
 while not (A/'tcp-controller.exit').exists():time.sleep(5)
 if (A/'tcp-controller.exit').read_text().strip()!='0':raise RuntimeError('TCP failed; Custom blocked')
 ensure_no_codex()
 for c in ['ntcp-sw1','ntcp-sw2']:command(['docker','cp',c+':/tmp/switch.log',str(A/(c+'-final-switch.log'))])
 command(['docker','stop','-t','5','ntcp-host1','ntcp-host2','ntcp-sw1','ntcp-sw2'])
 (A/'native-containers-stopped.txt').write_bytes(subprocess.check_output(['docker','inspect','ntcp-host1','ntcp-host2','ntcp-sw1','ntcp-sw2']))
 with (A/'custom-setup.log').open('x') as f:command(['bash','setup.sh','--accept-adapter'],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT)
 probe();OUT.mkdir(parents=True,exist_ok=False);(OUT/'plan.json').write_text((S/'plan.json').read_text())
 for rate in [100,200,300,400]:measure(rate)
 for c in ['p4fh-s1','p4fh-s2']:
  command(['docker','cp',c+':/tmp/p4fh-switch.log',str(A/(c+'-final-switch.log'))])
  (A/(c+'-rules-final.txt')).write_bytes(subprocess.check_output(['docker','exec','-i',c,'simple_switch_CLI','--thrift-port','9090'],input=b'table_dump MyIngress.meuProtocolo_table\ntable_dump MyIngress.ipv4_lpm\ntable_dump MyIngress.tcp_table\n'))
 (A/'custom-containers-final.json').write_bytes(subprocess.check_output(['docker','inspect','p4fh-h1','p4fh-h2','p4fh-s1','p4fh-s2']))
 processes(A/'processes-after-custom.txt');(A/'custom-controller.exit').write_text('0\n');print('ALL FOUR CUSTOM PILOTS COMPLETE',flush=True)
except BaseException:
 (A/'custom-controller.exit').write_text('1\n');(A/'custom-error.txt').write_text(traceback.format_exc());raise
