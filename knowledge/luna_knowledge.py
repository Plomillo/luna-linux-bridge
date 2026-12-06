#!/usr/bin/env python3
"""Luna persistent memory and local document retrieval (SQLite FTS5)."""
from __future__ import annotations
import argparse, hashlib, html, json, os, re, shutil, sqlite3, subprocess, sys, tempfile, time, zipfile
from html.parser import HTMLParser
from pathlib import Path

HOME = Path.home().resolve()
ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DB = DATA / "luna_knowledge.sqlite3"
MAX_SOURCE = 64 * 1024 * 1024
MAX_TEXT = 24 * 1024 * 1024
CHUNK = 1800
OVERLAP = 240
ALLOWED = {'.pdf','.docx','.epub','.txt','.md','.rst','.html','.htm','.csv','.json','.xml','.odt','.pptx','.xlsx','.png','.jpg','.jpeg','.tif','.tiff','.bmp','.webp','.mp4','.mkv','.mov','.webm'}
BLOCKED_NAMES = {'Louksna.md','LEEME.txt','.env','.env.local','.env.production','.env.development','.netrc','.npmrc','.pypirc','credentials.json','token.json','id_rsa','id_ed25519'}
BLOCKED_PARTS = {'CUSTOSZ','custosz','.git','.ssh','.gnupg','.aws','secrets','.secrets'}
SECRET_PATTERNS = [re.compile(x,re.I) for x in (r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',r'\b(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)\s*[:=]\s*[^\s,;]{8,}',r'\bsk-[A-Za-z0-9_-]{20,}')]

class TextExtractor(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self, tag, attrs):
        if tag in ('script','style','noscript'): self.skip+=1
        if tag in ('p','div','br','li','tr','h1','h2','h3','h4','section'): self.parts.append('\n')
    def handle_endtag(self, tag):
        if tag in ('script','style','noscript') and self.skip: self.skip-=1
        if tag in ('p','div','li','tr','h1','h2','h3','h4','section'): self.parts.append('\n')
    def handle_data(self, data):
        if not self.skip: self.parts.append(data)

def sha(data: bytes) -> str: return hashlib.sha256(data).hexdigest()
def norm(text: str) -> str:
    text=text.replace('\x00',' ').replace('\r\n','\n').replace('\r','\n')
    text='\n'.join(re.sub(r'[\t\f\v ]+',' ',line).strip() for line in text.splitlines())
    return re.sub(r'\n{3,}','\n\n',text).strip()
def safe_source(value: str) -> Path:
    p=Path(value).expanduser()
    if not p.is_absolute(): raise ValueError('source path must be absolute')
    if p.name in BLOCKED_NAMES or any(x in BLOCKED_PARTS for x in p.parts): raise ValueError('protected path excluded')
    cur=Path(p.anchor)
    for part in p.parts[1:]:
        cur=cur/part
        if cur.is_symlink(): raise ValueError('symlink source rejected')
    p=p.resolve(strict=True)
    if not p.is_file() or p.suffix.lower() not in ALLOWED: raise ValueError('unsupported source type or not a regular file')
    if p.stat().st_size>MAX_SOURCE: raise ValueError('source exceeds 64 MiB')
    return p

def db_connect():
    DATA.mkdir(parents=True,exist_ok=True,mode=0o700)
    if DATA.is_symlink() or DB.is_symlink(): raise RuntimeError('unsafe knowledge database path')
    os.chmod(DATA,0o700)
    c=sqlite3.connect(DB,timeout=20)
    os.chmod(DB,0o600)
    c.execute('PRAGMA foreign_keys=ON'); c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA busy_timeout=20000')
    c.executescript('''
    CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, sha256 TEXT NOT NULL, title TEXT NOT NULL, kind TEXT NOT NULL, bytes INTEGER NOT NULL, indexed_at REAL NOT NULL, metadata TEXT NOT NULL DEFAULT '{}');
    CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE, ordinal INTEGER NOT NULL, locator TEXT NOT NULL, content TEXT NOT NULL, UNIQUE(document_id,ordinal));
    CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(content, title, path, locator);
    CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY, category TEXT NOT NULL, content TEXT NOT NULL, source TEXT NOT NULL, confidence REAL NOT NULL CHECK(confidence>=0 AND confidence<=1), created_at REAL NOT NULL, updated_at REAL NOT NULL, active INTEGER NOT NULL DEFAULT 1);
    CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(category, content, source);
    CREATE TABLE IF NOT EXISTS entities(id INTEGER PRIMARY KEY, name TEXT NOT NULL, canonical TEXT NOT NULL UNIQUE, kind TEXT NOT NULL DEFAULT 'concept', created_at REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS relations(id INTEGER PRIMARY KEY, subject_id INTEGER NOT NULL REFERENCES entities(id), predicate TEXT NOT NULL, object_id INTEGER NOT NULL REFERENCES entities(id), source TEXT NOT NULL, confidence REAL NOT NULL CHECK(confidence>=0 AND confidence<=1), created_at REAL NOT NULL, UNIQUE(subject_id,predicate,object_id,source));
    CREATE INDEX IF NOT EXISTS relations_subject_idx ON relations(subject_id,predicate);
    CREATE INDEX IF NOT EXISTS relations_object_idx ON relations(object_id,predicate);
    CREATE TABLE IF NOT EXISTS schema_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
    INSERT INTO schema_meta(key,value) VALUES('schema_version','2') ON CONFLICT(key) DO UPDATE SET value='2';
    ''')
    return c

def extract_docx(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        names=[n for n in z.namelist() if re.fullmatch(r'word/(document|footnotes|endnotes)\.xml',n)]
        out=[]
        for name in names:
            from xml.etree import ElementTree as ET
            root=ET.fromstring(z.read(name))
            for para in root.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p'):
                out.append(''.join((el.text or '') for el in para.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t')))
        return '\n'.join(out)

def extract_odt(path: Path) -> str:
    from xml.etree import ElementTree as ET
    with zipfile.ZipFile(path) as z:
        root=ET.fromstring(z.read('content.xml'))
    ns='{urn:oasis:names:tc:opendocument:xmlns:text:1.0}'
    return '\n'.join(''.join(el.itertext()) for el in root.iter() if el.tag in (ns+'p',ns+'h'))

def extract_xlsx(path: Path) -> str:
    from xml.etree import ElementTree as ET
    main='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    rel='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
    with zipfile.ZipFile(path) as z:
        shared=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            root=ET.fromstring(z.read('xl/sharedStrings.xml'))
            shared=[''.join(t.text or '' for t in si.iter(main+'t')) for si in root.iter(main+'si')]
        out=[]
        for name in sorted(n for n in z.namelist() if re.fullmatch(r'xl/worksheets/sheet\d+\.xml',n)):
            root=ET.fromstring(z.read(name)); out.append('['+name+']')
            for row in root.iter(main+'row'):
                cells=[]
                for cell in row.findall(main+'c'):
                    value=cell.find(main+'v'); inline=cell.find(main+'is')
                    text=''.join(t.text or '' for t in inline.iter(main+'t')) if inline is not None else (value.text if value is not None else '')
                    if cell.get('t')=='s' and text.isdigit() and int(text)<len(shared): text=shared[int(text)]
                    cells.append(text)
                out.append(' | '.join(cells))
        return '\n'.join(out)

def extract_pptx(path: Path) -> str:
    from xml.etree import ElementTree as ET
    out=[]
    with zipfile.ZipFile(path) as z:
        for name in sorted(n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',n)):
            root=ET.fromstring(z.read(name)); out.append(f'[{name}] '+' '.join((e.text or '') for e in root.iter('{http://schemas.openxmlformats.org/drawingml/2006/main}t')))
    return '\n'.join(out)

def extract_epub(path: Path) -> str:
    out=[]
    with zipfile.ZipFile(path) as z:
        for name in sorted(n for n in z.namelist() if name.lower().endswith(('.xhtml','.html','.htm'))):
            parser=TextExtractor(); parser.feed(z.read(name).decode('utf-8','replace')); out.append('\n'.join(parser.parts))
    return '\n'.join(out)

def ocr_image(path: Path) -> str:
    binary=shutil.which('tesseract')
    if not binary: raise RuntimeError('OCR unavailable: install tesseract-ocr; no image content was indexed')
    p=subprocess.run([binary,str(path),'stdout','-l','spa+eng'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=120)
    if p.returncode: raise RuntimeError('tesseract failed: '+p.stderr[-1000:])
    return p.stdout

def extract_video(path: Path) -> str:
    ffmpeg=shutil.which('ffmpeg')
    if not ffmpeg: raise RuntimeError('video frame extraction requires ffmpeg')
    if not shutil.which('tesseract'): raise RuntimeError('video OCR requires tesseract-ocr; no frames were indexed')
    with tempfile.TemporaryDirectory(prefix='luna-video-') as tmp:
        pattern=str(Path(tmp)/'frame-%06d.jpg')
        duration=30.0
        ffprobe=shutil.which('ffprobe')
        if ffprobe:
            probe=subprocess.run([ffprobe,'-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',str(path)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=20)
            if probe.returncode==0:
                try: duration=float(probe.stdout.strip())
                except ValueError: pass
        interval=1 if duration<60 else 30
        vf=f'fps=1/{interval},scale=1280:-2'
        cmd=[ffmpeg,'-nostdin','-v','error','-i',str(path),'-vf',vf,'-frames:v','120','-pix_fmt','yuvj420p',pattern]
        p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=300)
        if p.returncode: raise RuntimeError('ffmpeg failed: '+p.stderr[-1000:])
        out=[]
        for frame in sorted(Path(tmp).glob('*.jpg')):
            stamp=(int(frame.stem.split('-')[-1])-1)*interval
            out.append(f'[video timestamp {stamp//60:02d}:{stamp%60:02d}]\n'+ocr_image(frame))
        return '\n'.join(out)

def extract(path: Path) -> tuple[str,str]:
    ext=path.suffix.lower()
    if ext=='.pdf':
        binary=shutil.which('pdftotext')
        if not binary: raise RuntimeError('PDF extraction requires poppler-utils (pdftotext)')
        p=subprocess.run([binary,'-layout',str(path),'-'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180)
        text=p.stdout.decode('utf-8','replace')
        if '\f' in text:
            pages=text.split('\f'); text='\n'.join(f'[page {i}]\\n{page}' for i,page in enumerate(pages,1) if page.strip())
        if p.returncode: raise RuntimeError('pdftotext failed: '+p.stderr.decode('utf-8','replace')[-1000:])
        if not norm(text):
            pdftoppm=shutil.which('pdftoppm')
            if not pdftoppm or not shutil.which('tesseract'): raise RuntimeError('scanned PDF detected; OCR requires poppler-utils and tesseract-ocr')
            with tempfile.TemporaryDirectory(prefix='luna-pdf-') as tmp:
                subprocess.run([pdftoppm,'-jpeg','-r','160',str(path),str(Path(tmp)/'page')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=300,check=True)
                pages=[]
                for i,img in enumerate(sorted(Path(tmp).glob('page-*.jpg')),1): pages.append(f'[page {i}]\n'+ocr_image(img))
                text='\n'.join(pages)
        return text,'pdf'
    if ext=='.docx': return extract_docx(path),'docx'
    if ext=='.odt': return extract_odt(path),'odt'
    if ext=='.xlsx': return extract_xlsx(path),'xlsx'
    if ext=='.pptx': return extract_pptx(path),'pptx'
    if ext=='.epub': return extract_epub(path),'epub'
    if ext in ('.png','.jpg','.jpeg','.tif','.tiff','.bmp','.webp'): return ocr_image(path),'image-ocr'
    if ext in ('.mp4','.mkv','.mov','.webm'): return extract_video(path),'video-ocr'
    raw=path.read_text(encoding='utf-8',errors='replace')
    if ext in ('.html','.htm'):
        parser=TextExtractor(); parser.feed(raw); raw='\n'.join(parser.parts)
    return raw,ext[1:]

def split_chunks(text: str):
    text=norm(text)
    if not text: return []
    out=[]; start=0
    while start<len(text):
        end=min(start+CHUNK,len(text))
        if end<len(text):
            pivot=max(text.rfind('\n',start,end),text.rfind('. ',start,end),text.rfind(' ',start,end))
            if pivot>start+CHUNK//2: end=pivot+1
        out.append(text[start:end].strip())
        if end>=len(text): break
        start=max(start+1,end-OVERLAP)
    return [x for x in out if x]

def ingest(value: str):
    path=safe_source(value); raw,kind=extract(path)
    text=norm(raw)
    if not text: raise ValueError('no text extracted; document was not indexed')
    if len(text.encode())>MAX_TEXT: raise ValueError('extracted text exceeds 24 MiB')
    digest=sha(path.read_bytes()); chunks=split_chunks(text); c=db_connect()
    try:
        c.execute('BEGIN IMMEDIATE')
        old=c.execute('SELECT id,sha256 FROM documents WHERE path=?',(str(path),)).fetchone()
        if old and old[1]==digest:
            c.rollback(); return {'status':'unchanged','path':str(path),'chunks':c.execute('SELECT count(*) FROM chunks WHERE document_id=?',(old[0],)).fetchone()[0]}
        if old:
            doc_id=old[0]; c.execute('DELETE FROM chunks_fts WHERE rowid IN (SELECT id FROM chunks WHERE document_id=?)',(doc_id,)); c.execute('DELETE FROM chunks WHERE document_id=?',(doc_id,))
            c.execute('UPDATE documents SET sha256=?,title=?,kind=?,bytes=?,indexed_at=?,metadata=? WHERE id=?',(digest,path.stem,kind,path.stat().st_size,time.time(),json.dumps({'extraction':'native-or-ocr'}),doc_id))
        else:
            cur=c.execute('INSERT INTO documents(path,sha256,title,kind,bytes,indexed_at,metadata) VALUES(?,?,?,?,?,?,?)',(str(path),digest,path.stem,kind,path.stat().st_size,time.time(),json.dumps({'extraction':'native-or-ocr'}))); doc_id=cur.lastrowid
        for i,chunk in enumerate(chunks):
            page=re.search(r'\[page\s+(\d+)\]',chunk)
            video=re.search(r'\[video timestamp (\d+:\d+)\]',chunk)
            locator=f'page:{page.group(1)}' if page else (f'time:{video.group(1)}' if video else f'chunk:{i+1}')
            cur=c.execute('INSERT INTO chunks(document_id,ordinal,locator,content) VALUES(?,?,?,?)',(doc_id,i,locator,chunk)); rowid=cur.lastrowid
            c.execute('INSERT INTO chunks_fts(rowid,content,title,path,locator) VALUES(?,?,?,?,?)',(rowid,chunk,path.stem,str(path),locator))
        c.commit(); return {'status':'indexed','document_id':doc_id,'path':str(path),'kind':kind,'chunks':len(chunks),'sha256':digest}
    except: c.rollback(); raise
    finally: c.close()

def fts_query(query: str) -> str:
    tokens=[x for x in re.split('[^a-zA-ZÀ-ÿ0-9]+',query) if x]
    if not tokens: raise ValueError('query contains no searchable terms')
    return ' AND '.join('"'+token.replace('"','""')+'"' for token in tokens[:32])

def search(query: str, limit: int=8):
    if not isinstance(query,str) or not query.strip(): raise ValueError('query required')
    query=fts_query(query)
    limit=max(1,min(int(limit),30)); c=db_connect()
    try:
        rows=c.execute('SELECT rowid,bm25(chunks_fts) score,snippet(chunks_fts,0,"[", "]"," … ",18),title,path,locator FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY score LIMIT ?',(query,limit)).fetchall()
        memories=c.execute('SELECT rowid,bm25(memories_fts) score,snippet(memories_fts,1,"[", "]"," … ",18),category,source FROM memories_fts WHERE memories_fts MATCH ? ORDER BY score LIMIT ?',(query,limit)).fetchall()
        docs=[{'type':'document','chunk_id':r[0],'score':r[1],'snippet':r[2],'title':r[3],'source':r[4],'locator':r[5]} for r in rows]
        mem=[{'type':'memory','memory_id':r[0],'score':r[1],'snippet':r[2],'category':r[3],'source':r[4]} for r in memories]
        return sorted(docs+mem,key=lambda x:x['score'])[:limit]
    finally: c.close()

def remember(content: str, category='general', source='explicit-user', confidence=1.0):
    if not isinstance(content,str) or not content.strip() or len(content)>8000: raise ValueError('memory must contain 1..8000 characters')
    if not isinstance(category,str) or not re.fullmatch(r'[a-zA-Z0-9_.-]{1,64}',category): raise ValueError('invalid memory category')
    if any(p.search(content) for p in SECRET_PATTERNS): raise ValueError('possible credential/secret rejected from memory')
    confidence=float(confidence)
    if not 0<=confidence<=1: raise ValueError('confidence must be between 0 and 1')
    c=db_connect(); now=time.time()
    try:
        cur=c.execute('INSERT INTO memories(category,content,source,confidence,created_at,updated_at) VALUES(?,?,?,?,?,?)',(category,content.strip(),source[:500],confidence,now,now)); mid=cur.lastrowid
        c.execute('INSERT INTO memories_fts(rowid,category,content,source) VALUES(?,?,?,?)',(mid,category,content.strip(),source[:500])); c.commit()
        return {'memory_id':mid,'category':category,'confidence':confidence,'status':'stored'}
    finally: c.close()

def recall(query: str, limit=8):
    if not query.strip(): raise ValueError('query required')
    query=fts_query(query)
    c=db_connect()
    try:
        return [{'memory_id':r[0],'category':r[1],'content':r[2],'source':r[3],'confidence':r[4],'created_at':r[5]} for r in c.execute('SELECT m.id,m.category,m.content,m.source,m.confidence,m.created_at FROM memories_fts f JOIN memories m ON m.id=f.rowid WHERE memories_fts MATCH ? AND m.active=1 ORDER BY bm25(memories_fts) LIMIT ?',(query,max(1,min(int(limit),30))))]
    finally: c.close()

def forget(memory_id: int):
    c=db_connect()
    try:
        c.execute('BEGIN IMMEDIATE'); c.execute('UPDATE memories SET active=0,updated_at=? WHERE id=?',(time.time(),int(memory_id))); c.execute('DELETE FROM memories_fts WHERE rowid=?',(int(memory_id),)); changed=c.execute('SELECT changes()').fetchone()[0]; c.commit(); return {'memory_id':int(memory_id),'forgotten':bool(changed)}
    finally: c.close()

def link_entities(subject: str, predicate: str, object_: str, source='qwen4-explicit', confidence=0.8, subject_kind='concept', object_kind='concept'):
    for label,value in (('subject',subject),('predicate',predicate),('object',object_)):
        if not isinstance(value,str) or not value.strip() or len(value)>300: raise ValueError(f'invalid {label}')
    if any(p.search(subject+' '+object_) for p in SECRET_PATTERNS): raise ValueError('possible secret rejected from graph')
    predicate=re.sub(r'[^a-zA-Z0-9_.-]+','_',predicate.strip().lower()).strip('_')
    if not predicate: raise ValueError('invalid predicate')
    confidence=float(confidence)
    if not 0<=confidence<=1: raise ValueError('confidence must be between 0 and 1')
    c=db_connect(); now=time.time()
    try:
        c.execute('BEGIN IMMEDIATE')
        ids=[]
        for name,kind in ((subject.strip(),subject_kind),(object_.strip(),object_kind)):
            canonical=re.sub(r'\\s+',' ',name.casefold()).strip()
            c.execute('INSERT OR IGNORE INTO entities(name,canonical,kind,created_at) VALUES(?,?,?,?)',(name,canonical,kind,now))
            ids.append(c.execute('SELECT id FROM entities WHERE canonical=?',(canonical,)).fetchone()[0])
        c.execute('INSERT OR IGNORE INTO relations(subject_id,predicate,object_id,source,confidence,created_at) VALUES(?,?,?,?,?,?)',(ids[0],predicate,ids[1],source[:500],confidence,now))
        relation=c.execute('SELECT id FROM relations WHERE subject_id=? AND predicate=? AND object_id=? AND source=?',(ids[0],predicate,ids[1],source[:500])).fetchone()[0]
        c.commit(); return {'relation_id':relation,'subject':subject.strip(),'predicate':predicate,'object':object_.strip(),'status':'linked'}
    finally: c.close()

def query_graph(entity: str, direction='both', limit=20):
    if not isinstance(entity,str) or not entity.strip(): raise ValueError('entity required')
    if direction not in ('out','in','both'): raise ValueError('direction must be out, in, or both')
    limit=max(1,min(int(limit),100)); canonical=re.sub(r'\\s+',' ',entity.casefold()).strip(); c=db_connect()
    try:
        sql='''SELECT s.name,r.predicate,o.name,r.source,r.confidence,r.id
               FROM relations r JOIN entities s ON s.id=r.subject_id JOIN entities o ON o.id=r.object_id
               WHERE (s.canonical=? OR o.canonical=?)'''
        rows=c.execute(sql,(canonical,canonical)).fetchall()
        if direction=='out': rows=[r for r in rows if r[0].casefold()==canonical]
        elif direction=='in': rows=[r for r in rows if r[2].casefold()==canonical]
        return [{'subject':r[0],'predicate':r[1],'object':r[2],'source':r[3],'confidence':r[4],'relation_id':r[5]} for r in rows[:limit]]
    finally: c.close()

def main():
    p=argparse.ArgumentParser(description='Luna persistent memory and document search'); s=p.add_subparsers(dest='cmd',required=True)
    a=s.add_parser('ingest'); a.add_argument('path')
    a=s.add_parser('search'); a.add_argument('query'); a.add_argument('--limit',type=int,default=8)
    a=s.add_parser('remember'); a.add_argument('content'); a.add_argument('--category',default='general'); a.add_argument('--source',default='explicit-user')
    a=s.add_parser('recall'); a.add_argument('query'); a.add_argument('--limit',type=int,default=8)
    a=s.add_parser('forget'); a.add_argument('memory_id',type=int)
    a=s.add_parser('link'); a.add_argument('subject'); a.add_argument('predicate'); a.add_argument('object'); a.add_argument('--source',default='explicit-user')
    a=s.add_parser('graph'); a.add_argument('entity'); a.add_argument('--direction',default='both'); a.add_argument('--limit',type=int,default=20)
    a=s.add_parser('stats')
    x=p.parse_args()
    if x.cmd=='ingest': result=ingest(x.path)
    elif x.cmd=='search': result=search(x.query,x.limit)
    elif x.cmd=='remember': result=remember(x.content,x.category,x.source)
    elif x.cmd=='recall': result=recall(x.query,x.limit)
    elif x.cmd=='forget': result=forget(x.memory_id)
    elif x.cmd=='link': result=link_entities(x.subject,x.predicate,x.object,x.source)
    elif x.cmd=='graph': result=query_graph(x.entity,x.direction,x.limit)
    else:
        c=db_connect(); result={'documents':c.execute('SELECT count(*) FROM documents').fetchone()[0],'chunks':c.execute('SELECT count(*) FROM chunks').fetchone()[0],'active_memories':c.execute('SELECT count(*) FROM memories WHERE active=1').fetchone()[0],'entities':c.execute('SELECT count(*) FROM entities').fetchone()[0],'relations':c.execute('SELECT count(*) FROM relations').fetchone()[0],'database':str(DB)}; c.close()
    print(json.dumps(result,ensure_ascii=False,indent=2)); return 0
if __name__=='__main__': raise SystemExit(main())

[executed on device: LOUKSNA (98c2b7f6-ee30-4f31-9444-06f7ba58f353)]