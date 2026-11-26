"""Real CP8 measurements. Run from production/: python scripts/measure_cp8.py scale 3
or python scripts/measure_cp8.py chaos. Requires Docker, Chrome, playwright-core.
"""
import argparse,json,os,subprocess,time,urllib.parse,urllib.request
from datetime import datetime,timezone
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
REPO=BASE.parents[2]
PROOF=REPO/'reports/cp8'
COMPOSE=['docker','compose','-p','k5-day14-observability']
os.chdir(BASE)
PROOF.mkdir(parents=True,exist_ok=True)

def now():return datetime.now(timezone.utc).isoformat()
def save(path,data):
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
    temp.replace(path)
def get(url):
    with urllib.request.urlopen(url,timeout=20) as r:return json.load(r)
def api(path):return get('http://localhost:9090/api/v1/'+path)
def command(args,**kw):return subprocess.run(COMPOSE+args,check=True,**kw)
def capture(url,name,mode):
    p=subprocess.run(['node',str(BASE/'scripts/capture.cjs'),url,str(REPO/'screenshots'/name),mode],capture_output=True,text=True)
    (PROOF/(name+'.browser.txt')).write_text(p.stdout+p.stderr)
    if p.returncode:raise RuntimeError('Screenshot failed: '+p.stderr[-1500:])
def snapshot(name):
    exprs={'traffic_rps':'sum(rate(http_requests_total{job="agent",route="/ask"}[1m]))','error_rate':'sum(rate(http_requests_total{job="agent",route="/ask",status=~"5.."}[1m]))/sum(rate(http_requests_total{job="agent",route="/ask"}[1m]))','p95_seconds':'histogram_quantile(0.95,sum by(le)(rate(http_request_duration_seconds_bucket{job="agent",route="/ask"}[1m])))','avg_seconds':'sum(rate(http_request_duration_seconds_sum{job="agent",route="/ask"}[1m]))/sum(rate(http_request_duration_seconds_count{job="agent",route="/ask"}[1m]))','rps_by_instance':'sum by(instance)(rate(http_requests_total{job="agent",route="/ask"}[1m]))','tokens_by_type':'sum by(type)(rate(llm_tokens_total{job="agent"}[1m]))','instances_up':'sum(up{job="agent"})','cost_usd_hour':'sum(rate(llm_cost_usd_total{job="agent"}[5m]))*3600'}
    data={'captured_at':now(),'queries':{k:{'promql':v,'response':api('query?'+urllib.parse.urlencode({'query':v}))} for k,v in exprs.items()}}
    save(PROOF/(name+'.json'),data)

def locust(prefix,users,duration,env=None):
    log=open(BASE/f'benchmark-results/{prefix}.log','w')
    args=COMPOSE+['run','--rm','--no-deps','locust','-f','/mnt/locust/locustfile.py','--host','http://nginx','--headless','-u',str(users),'-r','10' if users==100 else '5','-t',duration,'--csv',f'/mnt/results/{prefix}']
    return subprocess.Popen(args,env=env,stdout=log,stderr=subprocess.STDOUT),log,args

def traces():
    from datetime import timedelta
    logs=subprocess.check_output(COMPOSE+['logs','--no-color','agent'],text=True)
    entries=[]
    for line in logs.splitlines():
        try: entry=json.loads(line[line.index('{'):])
        except (ValueError,json.JSONDecodeError):continue
        if entry.get('trace_id') and datetime.fromisoformat(entry['ts'])>datetime.now(timezone.utc)-timedelta(minutes=30):entries.append(entry)
    slow=sorted((x for x in entries if x.get('event')=='llm_call'),key=lambda x:x.get('llm_ms',0),reverse=True)
    errors=[x for x in reversed(entries) if x.get('event')=='llm_error']
    for kind,candidates in [('slow',slow),('error',errors)]:
        for entry in candidates:
            trace_id=entry['trace_id']
            try:response=get('http://localhost:16686/api/v3/traces/'+trace_id)
            except OSError:continue
            break
        else:raise RuntimeError('No retained trace for '+kind)
        save(PROOF/f'jaeger-{kind}-trace.json',response)
        matching=[x for x in entries if x.get('trace_id')==trace_id]
        (PROOF/f'{kind}-trace-logs.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in matching))
        capture('http://localhost:16686/trace/'+trace_id,f'jaeger-{kind}-trace.png','trace-'+kind)
        print(kind+' trace '+trace_id,flush=True)

def scale(count):
    command(['up','-d','--scale',f'agent={count}'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            targets=[t for t in api('targets')['data']['activeTargets'] if t['labels'].get('job')=='agent']
            if len(targets)==count and all(t['health']=='up' for t in targets):break
        except (OSError, ValueError):
            pass
        time.sleep(1)
    else:raise RuntimeError('Targets not ready')
    ids=subprocess.check_output(COMPOSE+['ps','-q','agent'],text=True).split();assert len(ids)==count
    time.sleep(15)
    start=now();t=time.monotonic();p,log,args=locust('scale_'+str(count),100,'2m')
    time.sleep(75);snapshot('scale_'+str(count)+'_metrics')
    if count==3:
        capture('http://localhost:3000/d/day14-agent-overview?orgId=1&from=now-5m&to=now&refresh=5s&kiosk','grafana-dashboard.png','grafana')
    code=p.wait(timeout=160);log.close()
    after=subprocess.check_output(COMPOSE+['ps','-q','agent'],text=True).split();assert len(after)==count
    meta=json.loads((PROOF/'scale-metadata.json').read_text()) if (PROOF/'scale-metadata.json').exists() else {'runs':[]}
    meta['runs']=[r for r in meta['runs'] if r['instances']!=count]+[{'instances':count,'started_at':start,'finished_at':now(),'wall_seconds':round(time.monotonic()-t,2),'exit_code':code,'container_ids_before':ids,'container_ids_after':after,'command':args}]
    meta['finished_at']=now();save(PROOF/'scale-metadata.json',meta)
    print('scale '+str(count)+' finished exit='+str(code),flush=True)
    assert code in (0,1)
    if count==3:
        traces()

def chaos():
    meta={'started_at':now(),'poll_interval_seconds':5,'experiments':[]}
    for name,slow,seconds in [('A_errors',.03,110),('B_errors_and_slow',.3,190)]:
        env={**os.environ,'MOCK_ERROR_RATE':'0.2','MOCK_SLOW_RATE':str(slow),'AGENT_VERSION':'v2','LLM_MODEL':'mock-llm-small'}
        env.pop('AGENT_API_KEY',None)
        before=api('alerts');start=now();t=time.monotonic()
        command(['up','-d','--no-deps','--scale','agent=3','agent'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        stage={'name':name,'injection_started_at':start,'configuration':{'MOCK_ERROR_RATE':.2,'MOCK_SLOW_RATE':slow,'AGENT_VERSION':'v2','LLM_MODEL':'mock-llm-small'},'alerts_before':before,'first_observed_firing_seconds':{},'samples':[]}
        print('Injected '+name,flush=True)
        p,log,args=locust(name,30,str(seconds)+'s',env);captured=False
        while p.poll() is None:
            response=api('alerts');elapsed=round(time.monotonic()-t,2)
            stage['samples'].append({'captured_at':now(),'seconds_since_injection':elapsed,'response':response})
            firing={x['labels']['alertname'] for x in response['data']['alerts'] if x['state']=='firing'}
            for alert in firing:
                if alert not in stage['first_observed_firing_seconds']:
                    stage['first_observed_firing_seconds'][alert]=elapsed
                    print(name+' '+alert+' firing after '+str(elapsed)+'s',flush=True)
            if name.startswith('B') and {'AgentHighErrorRate','AgentHighLatencyP95'} <= firing and not captured:
                save(PROOF/'alerts-both-firing.json',{'captured_at':now(),'seconds_since_injection':elapsed,'response':response})
                capture('http://localhost:9090/alerts','prometheus-alert-firing.png','alerts')
                save(PROOF/'alerts-after-screenshot.json',{'captured_at':now(),'response':api('alerts')})
                captured=True
            save(PROOF/(name+'.json'),stage)
            time.sleep(5)
        stage['locust_exit_code']=p.wait();log.close();stage['finished_at']=now();stage['command']=args
        meta['experiments'].append(stage);save(PROOF/(name+'.json'),stage);save(PROOF/'chaos-metadata.json',meta)
        if name.startswith('A'):
            traces()
        if name.startswith('B') and not captured:raise RuntimeError('Two simultaneous alerts not observed')
    meta['finished_at']=now();save(PROOF/'chaos-metadata.json',meta)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=('scale','chaos','traces'));parser.add_argument('count',type=int,nargs='?',default=3);args=parser.parse_args()
    if args.phase=='scale':scale(args.count)
    elif args.phase=='chaos':chaos()
    else:traces()
