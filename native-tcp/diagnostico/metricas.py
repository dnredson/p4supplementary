from pathlib import Path
import csv
import sys
from tempfile import TemporaryDirectory
from shutil import copyfile

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root.parent))
from processar import validate, partition, summarize, save

def resumo(label, rate, seconds, folder, pilot=False):
    with TemporaryDirectory() as tmp:
        work = Path(tmp) if pilot else folder
        if pilot:
            for name in ('generator.log','receiver.log','time.txt'):
                copyfile(folder/name, work/name)
        stats = validate(work)
        with (work/'raw.csv').open() as f:
            rows = [tuple(map(float,r)) for r in list(csv.reader(f))[1:]]
    result = [label,rate,seconds,*stats,1000/stats[0]]
    for mode,groups in zip(('count','time'),partition(rows)):
        means,values = summarize(groups)
        result.extend(values)
        slices.extend((label,rate,seconds,mode,i,i in (1,32),len(g),m)
                      for i,(g,m) in enumerate(zip(groups,means),1))
    return result

if __name__ == '__main__':
    slices = []
    pilot = Path(sys.argv[1])
    rows = [resumo('original',100,10,pilot/'functional',True)]
    rows += [resumo('original',r,64,pilot/str(r),True) for r in (100,400)]
    rows += [resumo('restored',r,10,Path('tcp')/str(r)) for r in (100,400)]
    save('comparacao.csv','condition,nominal,seconds,effective,elapsed_s,sent,received,wall_ms_per_message,mean_ms,sd_ms,ic95_half_ms,time_mean_ms,time_sd_ms,time_ic95_half_ms',rows)
    save('fatias.csv','condition,nominal,seconds,mode,slice,discarded,n,mean_ms',slices)
