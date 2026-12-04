#!/usr/bin/env python3
import csv,pathlib,statistics,sys
from collections import defaultdict
p=pathlib.Path(sys.argv[1]);groups=defaultdict(list)
with (p/'measurements.csv').open() as f:
    for row in csv.DictReader(f):
        key=tuple(row[k] for k in ('backend','mode','test','ranks','bytes'))
        groups[key].append((float(row['us_per_message']),float(row['MBps'])))
med={k:(statistics.median(x[0] for x in v),statistics.median(x[1] for x in v)) for k,v in groups.items()}
with (p/'comparison.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['backend','mode','test','ranks','bytes','samples','median_us','median_MBps','latency_overhead_pct_vs_same_normal','bandwidth_loss_pct_vs_same_normal'])
    for k,(lat,bw) in sorted(med.items()):
        normal=med.get((k[0],'normal',*k[2:]))
        w.writerow([*k,len(groups[k]),lat,bw,100*(lat/normal[0]-1) if normal and normal[0] else '',100*(1-bw/normal[1]) if normal and normal[1] else ''])
print(p/'comparison.csv')
