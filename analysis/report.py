#!/usr/bin/env python3
import csv,pathlib,statistics,sys,html,math,shutil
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
with (p/'statistics.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['backend','mode','test','ranks','bytes','samples','mean_us','median_us','min_us','max_us','stdev_us','mean_MBps','median_MBps','min_MBps','max_MBps','stdev_MBps'])
    for k,v in sorted(groups.items()):
        def stats(a):return [statistics.mean(a),statistics.median(a),min(a),max(a),statistics.stdev(a) if len(a)>1 else '']
        w.writerow([*k,len(v),*stats([x[0] for x in v]),*stats([x[1] for x in v])])
categorized=(p/'02_Analysis').is_dir()
graphs=p/('03_Graphs' if categorized else 'graphs');graphs.mkdir(exist_ok=True)
parts=['<!doctype html><html><meta charset="utf-8"><title>EMBS report</title><style>body{font:15px system-ui;max-width:1100px;margin:30px auto;padding:15px}table{border-collapse:collapse}td,th{padding:5px;border:1px solid #ccc}img{max-width:100%}</style><h1>EMBS campaign report</h1><p>Inspect summary.csv before interpreting results. Partial runs may contain incomplete samples. Aggregate bandwidth uses decimal MB/s; ping-pong and multi-pair time is half RTT; blocking bandwidth time is amortized per message; nonblocking and wait time is per concurrent two-way exchange (not one-way latency); broadcast time is amortized collective completion and bandwidth is logical delivered payload across non-root ranks, not network link bandwidth. Allgather and Alltoall time is amortized collective completion; logical throughput counts p*(p-1) remote delivered blocks per iteration, excluding self. Alltoallv bytes column is maximum per-destination plaintext count, not a uniform count; logical throughput uses actual summed non-self plaintext counts, and collective completion time is amortized. BLOCKED configurations are not executed; a partial campaign is not a full PASS.</p>']
if (p/'summary.csv').exists():
    parts.append('<h2>Configuration status</h2><pre>'+html.escape((p/'summary.csv').read_text())+'</pre>')
for test in sorted({k[2] for k in med}):
    for ranks in sorted({k[3] for k in med if k[2]==test},key=int):
        subset={k:v for k,v in med.items() if k[2]==test and k[3]==ranks}
        sizes=sorted({int(k[4]) for k in subset}); series=sorted({k[:2] for k in subset})
        for metric,idx,unit in [('bandwidth',1,'MB/s'),('collective_time' if test in ('broadcast','allgather','alltoall','alltoallv') else 'exchange_time' if test in ('nonblocking','wait') else 'message_time' if test=='bandwidth' else 'latency',0,'microseconds')]:
            ymax=max(v[idx] for v in subset.values()) or 1
            x=lambda n:65+650*math.log2(n/sizes[0])/max(1,math.log2(sizes[-1]/sizes[0]))
            y=lambda v:270-225*v/ymax
            colors=['#2563eb','#dc2626','#16a34a','#9333ea','#d97706','#0891b2','#475569','#be185d','#65a30d']
            svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 780 440" font-family="sans-serif" font-size="12">','<rect width="780" height="440" fill="white"/>',f'<text x="65" y="20">{test} / {ranks} ranks / {unit}</text>']
            for i in range(5):
                v=ymax*i/4;svg.append(f'<path d="M65 {y(v)}H715" stroke="#ddd"/><text x="60" y="{y(v)+4}" text-anchor="end">{v:.3g}</text>')
            for n in sizes[::max(1,len(sizes)//7)]:svg.append(f'<text x="{x(n)}" y="290" text-anchor="middle">{n}</text>')
            svg.append('<text x="390" y="310" text-anchor="middle">Message bytes (log2)</text>')
            for j,(backend,mode) in enumerate(series):
                pts=[(x(n),y(subset[(backend,mode,test,ranks,str(n))][idx])) for n in sizes if (backend,mode,test,ranks,str(n)) in subset]
                col=colors[j%len(colors)];points=' '.join(f'{a},{b}' for a,b in pts)
                svg.append(f'<polyline points="{points}" fill="none" stroke="{col}" stroke-width="2"/>')
                for a,b in pts:svg.append(f'<circle cx="{a}" cy="{b}" r="2" fill="{col}"/>')
                lx=65+(j%3)*240;ly=338+(j//3)*28
                svg.append(f'<rect x="{lx}" y="{ly-10}" width="12" height="12" fill="{col}"/><text x="{lx+18}" y="{ly}">{html.escape(backend+" "+mode)}</text>')
            svg.append('</svg>');name=f'{test}_{ranks}_{metric}.svg';(graphs/name).write_text(''.join(svg))
            parts.append('<h2>'+html.escape(test+' / '+ranks+' ranks / '+metric)+'</h2><img src="'+graphs.name+'/'+name+'">')
parts.append('<h2>Detailed data</h2><p><a href="comparison.csv">Medians and overhead</a> | <a href="statistics.csv">Descriptive statistics</a> | <a href="measurements.csv">Raw measurements</a></p></html>')
(p/'final_report.html').write_text('\n'.join(parts))
if categorized:
    for name in ['comparison.csv','statistics.csv']:
        shutil.copyfile(p/name,p/'02_Analysis'/name)
    shutil.copyfile(p/'final_report.html',p/'Final_Report.html')
print(p/'comparison.csv')
print(p/'final_report.html')
