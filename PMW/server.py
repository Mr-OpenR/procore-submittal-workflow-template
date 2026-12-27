import threading
lock=threading.Lock()
import os,time,json,secrets,sqlite3,hashlib,hmac,webbrowser,subprocess,traceback
from pathlib import Path
from http.server import ThreadingHTTPServer as HTTPServer,BaseHTTPRequestHandler
from datetime import datetime,timezone,timedelta
os.chdir(Path(__file__).resolve().parent)
Path('Data').mkdir(exist_ok=True)
db=sqlite3.connect('Data/PMW.sqlite',check_same_thread=False)
db.executescript("""CREATE TABLE IF NOT EXISTS state(content TEXT);
CREATE TABLE IF NOT EXISTS users(login TEXT PRIMARY KEY,secret TEXT,role TEXT,project TEXT,company TEXT,fullname TEXT);
CREATE TABLE IF NOT EXISTS files(ref TEXT PRIMARY KEY,pdf BLOB);""")
if not db.execute('select 1 from state').fetchone():

 db.execute('insert into state values(?)',(json.dumps(dict(projects={},requests=[],events=[])),));db.commit()
sessions={};fails={}
def check(v,msg='Invalid or unauthorized action'):
 if not v:raise ValueError(msg)
def now():return datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M:%S +03')
def secret(p,s=None):
 s=s or secrets.token_hex(16)
 return s+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(s),600000).hex()
def auth(login,p):
 t=time.monotonic()
 attempts=fails[login]=[a for a in fails.get(login,[]) if t-a<60]
 check(len(attempts)<8,'Too many attempts. Wait one minute.')
 row=db.execute('select secret from users where login=?',(login,)).fetchone()
 if not row or not hmac.compare_digest(secret(p,row[0].split(':')[0]),row[0]):
  attempts.append(t);raise ValueError('Check username and password')
 fails.pop(login,None)
def allrows(flow):
 return [r for step in flow['steps'] for r in step['rows']]
def lookup(d,k):return d.get(k,'').strip()
def valid(flow,people):
 check(flow['steps'],'Add a step')
 for j,a in enumerate(flow['steps']):
  check(a['role']==('Submitter' if j==0 else 'Approver') and type(a['days'])==int and 0<=a['days']<=365,'Check role and response days')
  ids=set()
  check(a['rows'],'Empty step')
  for r in a['rows']:
   person=people.get(r['id'])
   check(person and person['co']!='UNCONFIRMED' and person['active'] and person['co']==r['co'] and type(r['m'])==bool,'Fill each slot with an active nominee from the correct company')
   check(r['id'] not in ids,'Duplicate nominee within step '+str(j+1));ids.add(r['id'])
  n=sum(r['m'] for r in a['rows']);a['rule']=f'All {n} marked must act' if n else 'Any one member may act'
 flow['flags']=[]
def current(p,q):
 if q['kind']=='Workflow':return p['flows'].get(q['key'])
 return p['people'].get(q['key'])
def impact(p,k):
 return {name:[j for j,s in enumerate(f['steps'],1) if any(r['id']==k for r in s['rows'])] for name,f in p['flows'].items() if any(r['id']==k for r in allrows(f))}
def api(x,token):
 s=json.loads(db.execute('select content from state').fetchone()[0])
 users={l:dict(login=l,role=r,project=p,co=c,name=n) for l,r,p,c,n in db.execute('select login,role,project,company,fullname from users')}
 a=x['action'];pw=x.get('pw','');l=lookup(x,'login').lower()
 def create(role,pr,co):
  check(l and l not in users and len(pw)>=12 and lookup(x,'name'),'Unique username, full name and 12+ character password required')
  db.execute('insert into users values(?,?,?,?,?,?)',(l,secret(pw),role,pr,co,lookup(x,'name')))
 if a=='hello':return dict(setup=not users)
 if a=='setup':
  check(not users)
  pr=lookup(x,'pr').upper()
  co=lookup(x,'co').upper()
  check(pr.isalnum() and co and co!='UNCONFIRMED','Enter an alphanumeric project code and a company name')
  create('Admin','*',co)
  s['projects'][pr]=dict(people={},flows={},rev={})
  db.execute('update state set content=?',(json.dumps(s),))
  db.commit();return {}
 if a=='login':
  auth(l,pw);k=secrets.token_urlsafe(32);sessions[k]=(l,time.time());return dict(token=k)
 check(token in sessions,'Sign in again')
 login,t=sessions[token];check(login in users and time.time()-t<1800,'Sign in again')
 sessions[token]=(login,time.time());u=users[login];role=u['role'];admin=role=='Admin'
 if a=='logout':sessions.pop(token);return {}
 if a=='read':
  if not admin:
   pr=u['project'];co=u['co'];p=s['projects'][pr];s['projects']={pr:p}
   p['flows']={k:v for k,v in p['flows'].items() if any(r['co']==co for r in allrows(v))}
   visible={r['id'] for f in p['flows'].values() for r in allrows(f)}
   p['people']={k:(v if v['co']==co else dict(v,email='',job='')) for k,v in p['people'].items() if v['co']==co or k in visible}
   s['requests']=[q for q in s['requests'] if q['pr']==pr and q['co']==co];s['events']=[]
  return dict(**s,user=u,users=list(users.values()) if admin else [])
 def save(msg):
  s['events'].append([now(),login,msg]);db.execute('update state set content=?',(json.dumps(s),));db.commit();return {}
 if a=='backup':
  check(admin);path='Data/Backup-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.sqlite'
  dest=sqlite3.connect(path);db.backup(dest);dest.close();save('Backup '+path);return dict(path=path)
 if a=='project':
  check(admin);pr=lookup(x,'pr').upper();check(pr and pr not in s['projects'] and pr.isalnum())
  s['projects'][pr]=dict(people={},flows={},rev={});return save('Added '+pr)
 if a=='password':
  auth(login,pw);check(len(x['new'])>=12,'Use at least 12 characters')
  db.execute('update users set secret=? where login=?',(secret(x['new']),login));sessions.clear();return save('Password changed')
 if a=='remove':
  check(admin and l in users and users[l]['role']!='Admin');db.execute('delete from users where login=?',(l,));sessions.clear();return save('Removed '+l)
 pr=x['pr'];check(admin or u['project']==pr);p=s['projects'][pr];people=p['people'];flows=p['flows']
 if a=='user':
  check(admin and x['role'] in ['DC','QC','PM'] and x['co']);create(x['role'],pr,x['co']);return save('Added '+l+' '+pr+' '+x['co']+' '+x['role'])
 def sign(label):return [now(),login,u['name'],role,label]
 if a=='submit':
  check(admin or role=='DC');auth(login,pw)
  key=lookup(x,'key');kind=x['kind'];after=x['after'];co=x['co']
  check(co and (admin or co==u['co']) and key and kind in ['Manpower','Workflow'] and lookup(x,'reason'),'Specify company, record and reason')
  q=dict(pr=pr,co=co,kind=kind,key=key,reason=lookup(x,'reason'),after=after)
  old=current(p,q);check(old==x['before'],'Record changed. Reload and retry.')
  if kind=='Manpower':
   check((not old or admin or old['co']==co) and (admin or after['co']==co))
   check(after['name'].strip() and after['co'] and type(after['active'])==bool,'Enter name and company')
   check(old or key==after['name'].strip().upper(),'Use a unique staff name')
   check(not any(k!=key and (v['name'].casefold()==after['name'].casefold() or after['email'] and v['email'].lower()==after['email'].lower()) for k,v in people.items()),'Duplicate name or email')
   q['impact']=impact(p,key)
   check(not q['impact'] or (after['active'] and (after['co']==old['co'] or admin and old['co']=='UNCONFIRMED')),'Reassign all workflow positions first')
  else:
   if not admin:
    check(old and any(r['co']==co for r in allrows(old)) and len(old['steps'])==len(after['steps']))
    for b,d in zip(old['steps'],after['steps']):
     check([r for r in b['rows'] if r['co']!=co]==[r for r in d['rows'] if r['co']!=co] and b['days']==d['days'],'Only your own company assignments can change')
   if old and not old['flags']:
    check([(a['days'],a['rows']) for a in old['steps']]!=[(a['days'],a['rows']) for a in after['steps']],'No workflow changes')
   valid(after,people)
  check(old!=after,'No changes')
  check(not any(z['pr']==pr and z['kind']==kind and z['key']==key and z['status'] not in ['Closed','Returned'] for z in s['requests']),'Open request already exists for this record')
  ref=pr+'-'+('WF' if kind=='Workflow' else 'MP')+'-'+str(len(s['requests'])+1).zfill(4)
  q.update(ref=ref,before=old,status='QC',signs=[sign('Prepared')],labels={k:v['name'] for k,v in people.items() if kind=='Workflow' and k in {r['id'] for r in allrows(after)+ (allrows(old) if old else [])}})
  s['requests'].append(q);return save(ref+' prepared')
 q=next((z for z in s['requests'] if z['ref']==x['ref']),None)
 check(q and q['pr']==pr and (admin or q['co']==u['co']))
 if a=='pdf':
  row=db.execute('select pdf from files where ref=?',(q['ref'],)).fetchone();check(row,'Missing attachment');return row[0]
 status=q['status'];check(status in ['QC','PM','Authorization','Implementation'])
 check(role==status or admin);auth(login,pw)
 note=lookup(x,'note')
 if a=='return':
  check(note,'Give a reason');q['status']='Returned';label='Returned'
 else:
  check(a=='approve')
  if status in ['QC','PM']:
   check(role==status and login not in [v[1] for v in q['signs']],'Use a separate '+status+' account')
  if status=='QC':label='Reviewed';q['status']='PM'
  if status=='PM':
   import base64
   pdf=base64.b64decode(x.get('file',''));check(pdf.startswith(b'%PDF-') and len(pdf)<=8000000,'Attach signed company PDF up to 8 MB')
   db.execute('insert into files values(?,?)',(q['ref'],pdf));q['status']='Authorization';label='Approved and submitted'
  if status in ['Authorization','Implementation']:
   check(current(p,q)==q['before'],'Stale baseline. Return and resubmit.')
   k=q['key'];v=q['after']
   if q['kind']=='Workflow':
    valid(v,people)
    check(all(people[i]['name']==n for i,n in q['labels'].items()),'Staff names changed. Return and resubmit.')
   else:
    check(impact(p,k)==q['impact'],'Affected workflows changed. Return and resubmit.')
    check(not any(i!=k and (z['name'].casefold()==v['name'].casefold() or v['email'] and z['email'].lower()==v['email'].lower()) for i,z in people.items()),'Duplicate staff. Return request.')
   if status=='Authorization':label='Verified and authorized';q['status']='Implementation'
   else:
    check(note,'Enter Procore confirmation reference')
    (flows if q['kind']=='Workflow' else people)[k]=v
    q['status']='Closed';label='Implemented and verified'
    c=q['co'];p['rev'][c]=p['rev'].get(c,0)+1;q['revision']=p['rev'][c]
 q['signs'].append(sign(label+' '+note));return save(q['ref']+' '+label+' '+note)
class App(BaseHTTPRequestHandler):
 def send(self,data,typ='application/json',code=200):
  self.send_response(code);self.send_header('Content-Type',typ);self.send_header('Cache-Control','no-store');self.send_header('X-Frame-Options','DENY');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
 def do_GET(self):
  if self.path!='/':return self.send_error(404)
  self.send(Path('index.html').read_bytes(),'text/html; charset=utf-8')
 def do_POST(self):
  with lock:self.handle_api()
 def handle_api(self):
  try:
   check(self.headers.get('Origin')==url and self.headers.get('Host')==url[7:] and self.headers.get('Content-Type')=='application/json')
   n=int(self.headers['Content-Length']);check(n<=12000000)
   result=api(json.loads(self.rfile.read(n)),self.headers.get('Authorization'))
   if isinstance(result,bytes):return self.send(result,'application/pdf')
   self.send(json.dumps(result).encode())
  except Exception as err:
   db.rollback()
   if not isinstance(err,ValueError):traceback.print_exc()
   self.send(json.dumps(dict(error=str(err) if isinstance(err,ValueError) else 'Check input and retry')).encode(),code=400)
if __name__=='__main__':
 server=HTTPServer(('127.0.0.1',18764),App);url='http://127.0.0.1:18764'
 print('PMW running at',url,'  Keep this window open. Press Ctrl+C to stop.',flush=True)
 if os.name=='nt':os.startfile(url)
 try:server.serve_forever()
 except KeyboardInterrupt:pass
