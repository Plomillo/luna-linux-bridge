#!/usr/bin/env python3
"""Deterministic UNIACC Markdown to APA-oriented DOCX/PDF renderer."""
from __future__ import annotations
import hashlib, json, re, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from xml.sax.saxutils import escape

ROOT=Path(__file__).resolve().parents[1]
RUNS=ROOT/"factory-runs"
AUTHOR="Diego Ignacio Norabuena Miranda"
DATE="2 de diciembre de 2026"
REPORTS=[
 ("uniacc-epistemologia-u4-20261202","Trabajo4_Epistemologia_U4_CORREGIDO"),
 ("uniacc-psicologia-social-u2-20261202","Trabajo2_PsicologiaSocial_U2_CORREGIDO"),
]
def fmt(s):
 # Citation keys are internal source-trace markers, never reader-facing APA citations.
 s=re.sub(r"\[@[A-Za-z0-9_.-]+\]", "", s)
 s=escape(s)
 s=re.sub(r"\*\*(.+?)\*\*",r"<b>\1</b>",s)
 s=re.sub(r"\*(.+?)\*",r"<i>\1</i>",s)
 return s
def add_inline_runs(paragraph, text):
 # Preserve APA italics/bold in DOCX and suppress internal citation keys.
 text=re.sub(r"\[@[A-Za-z0-9_.-]+\]", "", text)
 for token in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", text):
  if not token: continue
  if token.startswith("**") and token.endswith("**"):
   run=paragraph.add_run(token[2:-2]); run.bold=True
  elif token.startswith("*") and token.endswith("*"):
   run=paragraph.add_run(token[1:-1]); run.italic=True
  else:
   paragraph.add_run(token)
def parse(path):
 raw=path.read_text(encoding="utf-8"); lines=raw.splitlines()
 title=next((x[2:].strip() for x in lines if x.startswith("# ")),path.stem)
 blocks=[]; buf=[]; refs=False
 for line in lines:
  s=line.strip()
  if not s or s in ("<!-- BODY_START -->","<!-- BODY_END -->","<!-- PAGEBREAK -->") or "PAGEBREAK" in s:
   if buf: blocks.append(("p"," ".join(buf))); buf=[]
   continue
  if s.startswith("# "): continue
  if s.startswith("## "):
   if buf: blocks.append(("p"," ".join(buf))); buf=[]
   h=s[3:].strip(); refs=h.casefold() in ("referencias","references","bibliografía","bibliografia"); blocks.append(("h2",h))
  elif s.startswith("### "):
   if buf: blocks.append(("p"," ".join(buf))); buf=[]
   blocks.append(("h3",s[4:].strip()))
  elif s.startswith(("- ","* ")):
   if buf: blocks.append(("p"," ".join(buf))); buf=[]
   blocks.append(("ref" if refs else "bullet",s[2:].strip()))
  else: buf.append(s)
 if buf: blocks.append(("p"," ".join(buf)))
 return title,blocks,raw
def page_number(p):
 p.alignment=WD_ALIGN_PARAGRAPH.CENTER
 fld=OxmlElement("w:fldSimple"); fld.set(qn("w:instr"),"PAGE")
 p._p.append(fld)
def make_docx(title,blocks,out):
 d=Document(); sec=d.sections[0]
 sec.top_margin=sec.bottom_margin=sec.left_margin=sec.right_margin=Cm(2.5)
 normal=d.styles["Normal"]; normal.font.name="Arial"; normal.font.size=Pt(12)
 normal._element.rPr.rFonts.set(qn("w:eastAsia"),"Arial"); normal.paragraph_format.line_spacing=1.5
 normal.paragraph_format.space_after=Pt(0)
 for n,z in (("Heading 2",14),("Heading 3",12)):
  st=d.styles[n]; st.font.name="Arial"; st.font.size=Pt(z); st.font.bold=True
  st._element.rPr.rFonts.set(qn("w:eastAsia"),"Arial"); st.paragraph_format.keep_with_next=True
 p=d.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_before=Pt(150)
 r=p.add_run(title); r.bold=True; r.font.name="Arial"; r.font.size=Pt(16)
 for v in (AUTHOR,"Universidad UNIACC",DATE):
  p=d.add_paragraph(v); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
 d.add_page_break(); refs=False
 for kind,s in blocks:
  if kind=="h2":
   refs=s.casefold() in ("referencias","references","bibliografía","bibliografia")
   d.add_paragraph(s,style="Heading 2"); continue
  if kind=="h3": d.add_paragraph(s,style="Heading 3"); continue
  p=d.add_paragraph(); p.paragraph_format.line_spacing=1.5
  if kind=="p":
   p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
   if refs:
    p.paragraph_format.left_indent=Cm(1.27); p.paragraph_format.first_line_indent=Cm(-1.27)
   else:
    p.paragraph_format.first_line_indent=Cm(1.27)
  elif kind=="ref":
   p.paragraph_format.left_indent=Cm(1.27); p.paragraph_format.first_line_indent=Cm(-1.27)
  else: p.paragraph_format.left_indent=Cm(.63)
  add_inline_runs(p,s)
 page_number(sec.footer.paragraphs[0])
 d.core_properties.title=title; d.core_properties.author=AUTHOR; d.core_properties.subject="APA 7 formatting"
 d.save(out)
def make_pdf(title,blocks,out):
 ss=getSampleStyleSheet()
 body=ParagraphStyle("APABody",parent=ss["BodyText"],fontName="Helvetica",fontSize=12,leading=18,alignment=TA_JUSTIFY,firstLineIndent=1.27*cm,spaceAfter=0)
 ref=ParagraphStyle("APARef",parent=body,alignment=TA_LEFT,leftIndent=1.27*cm,firstLineIndent=-1.27*cm)
 bullet=ParagraphStyle("APABullet",parent=body,leftIndent=.63*cm,firstLineIndent=0)
 h2=ParagraphStyle("APAH2",parent=ss["Heading2"],fontName="Helvetica-Bold",fontSize=14,leading=18,spaceBefore=12,spaceAfter=6,keepWithNext=True)
 h3=ParagraphStyle("APAH3",parent=ss["Heading3"],fontName="Helvetica-Bold",fontSize=12,leading=18,spaceBefore=9,spaceAfter=3,keepWithNext=True)
 cover=ParagraphStyle("Cover",parent=ss["Title"],fontName="Helvetica-Bold",fontSize=16,leading=21,alignment=TA_CENTER)
 line=ParagraphStyle("CoverLine",parent=ss["Normal"],fontName="Helvetica",fontSize=12,leading=18,alignment=TA_CENTER)
 story=[Spacer(1,5.2*cm),Paragraph(fmt(title),cover),Spacer(1,1.2*cm)]
 for v in (AUTHOR,"Universidad UNIACC",DATE): story += [Paragraph(escape(v),line),Spacer(1,.25*cm)]
 story.append(PageBreak()); refs=False
 for kind,s in blocks:
  if kind=="h2":
   refs=s.casefold() in ("referencias","references","bibliografía","bibliografia"); story.append(Paragraph(fmt(s),h2))
  elif kind=="h3": story.append(Paragraph(fmt(s),h3))
  elif kind=="p": story.append(Paragraph(fmt(s),ref if refs else body))
  else: story.append(Paragraph(("• " if kind=="bullet" else "")+fmt(s),ref if kind=="ref" else bullet))
 def footer(c,d):
  c.saveState(); c.setFont("Helvetica",10); c.drawCentredString(A4[0]/2,1.4*cm,str(d.page)); c.restoreState()
 SimpleDocTemplate(str(out),pagesize=A4,rightMargin=2.5*cm,leftMargin=2.5*cm,topMargin=2.5*cm,bottomMargin=2.5*cm,title=title,author=AUTHOR).build(story,onFirstPage=footer,onLaterPages=footer)
def main():
 manifest={"schema":"UNIACC_CORRECTED_DELIVERABLES/1.0","renderer":"UF_F10_APA_DOCX_PDF_ADAPTER","status":"BUILT_PENDING_REVIEW","documents":[]}
 for run,stem in REPORTS:
  src=RUNS/run/"workspace/source/report.md"
  if not src.is_file(): raise SystemExit("missing source "+str(src))
  title,blocks,raw=parse(src); dest=RUNS/run/"workspace/deliverables"; dest.mkdir(parents=True,exist_ok=True)
  dx=dest/(stem+".docx"); pf=dest/(stem+".pdf"); make_docx(title,blocks,dx); make_pdf(title,blocks,pf)
  with zipfile.ZipFile(dx) as z:
   if z.testzip(): raise SystemExit("DOCX ZIP integrity failure")
   root=ET.fromstring(z.read("word/document.xml")); content=" ".join(t.text or "" for t in root.iter() if t.tag.endswith("}t"))
  if title not in content or "Referencias" not in content: raise SystemExit("DOCX content check failed")
  if pf.stat().st_size<1000: raise SystemExit("PDF size check failed")
  manifest["documents"].append({"run":run,"source":str(src.relative_to(ROOT)),"source_sha256":hashlib.sha256(raw.encode()).hexdigest(),"docx":str(dx.relative_to(ROOT)),"docx_sha256":hashlib.sha256(dx.read_bytes()).hexdigest(),"pdf":str(pf.relative_to(ROOT)),"pdf_sha256":hashlib.sha256(pf.read_bytes()).hexdigest(),"checks":{"docx_zip":"PASS","docx_text":"PASS","pdf_size":"PASS","factual_accuracy":"NOT_ASSESSED","independent_validation":"PENDING"}})
 out=ROOT/"factory-runs/uniacc-deliverables-build-20261202.json"; out.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 print(json.dumps(manifest,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
