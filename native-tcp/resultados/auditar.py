from pathlib import Path
import csv
from math import isclose, sqrt
from statistics import mean, stdev


def ports(path):
    for line in path.read_text().splitlines():
        if '-p' in line:
            name, fields = line.split(':')
            v = list(map(int, fields.split()))
            assert not any(v[i] for i in (2, 3, 10, 11)), (path, name)
            yield name, (v[1], v[9])


def check(folder):
    d = Path(folder)
    for name in ['generator.err', 'receiver.err']:
        assert not (d/name).stat().st_size
    sent = (d/'generator.log').read_text().splitlines()[:-1]
    data = list(csv.reader((d/'raw.csv').read_text().splitlines()))[1:]
    assert sorted(sent) == sorted('Sending '+r[0] for r in data)
    before, after = (dict(ports(d/f)) for f in ('before','after'))
    assert len(before) == len(after) == 6
    for p in before:
        assert all(a-b >= len(data) for a,b in zip(after[p],before[p])), p
    start,end = map(float,(d/'time.txt').read_text().split())
    print(folder, len(data), end-start, len(data)/(end-start))
    return sorted((float(r), (float(r)-float(t))*1000) for t,r,_ in data)


if __name__ == '__main__':
    check('functional')
    summary = list(csv.reader(Path('summary.csv').read_text().splitlines()))[1:]
    assert [r[0] for r in summary] == ['100','200','300','400']
    for rate,*stats in summary:
        rows = check(rate)
        n,k = divmod(len(rows),32)
        times = [r for r,_ in rows]
        edges = [i*n+min(i,k) for i in range(33)]
        for j in range(2):
            means = []
            for i in range(1,31):
                if j:
                    group = [v for r,v in rows if i <= (r-times[0])*32/(times[-1]-times[0]) < i+1]
                else:
                    group = [v for _,v in rows[edges[i]:edges[i+1]]]
                means.append(mean(group))
            sd = stdev(means)
            for value,ref in zip([mean(means),sd,1.96*sd/sqrt(30)],stats[4+3*j:]):
                assert isclose(value,float(ref))
