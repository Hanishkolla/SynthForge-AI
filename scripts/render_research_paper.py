"""Optional ReportLab rendering of the editable research paper Markdown."""
from __future__ import annotations
import argparse,re,html
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,KeepTogether
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
def main():
    ap=argparse.ArgumentParser();ap.add_argument("source",type=Path);ap.add_argument("output",type=Path);args=ap.parse_args()
    text=args.source.read_text(encoding="utf-8").replace("→"," to ").replace("–","-").replace("—","-").replace("’","'").replace("≥",">=")
    navy=colors.HexColor("#12334C");teal=colors.HexColor("#167C80");gray=colors.HexColor("#536574");line=colors.HexColor("#DCE5EB")
    styles={
        "title":ParagraphStyle("title",fontName="Helvetica-Bold",fontSize=22,leading=26,textColor=navy,spaceAfter=12,keepWithNext=True),
        "meta":ParagraphStyle("meta",fontName="Helvetica-Bold",fontSize=10,leading=14,textColor=teal,spaceAfter=5,keepWithNext=True),
        "h2":ParagraphStyle("h2",fontName="Helvetica-Bold",fontSize=14,leading=18,textColor=navy,spaceBefore=14,spaceAfter=6,keepWithNext=True),
        "h3":ParagraphStyle("h3",fontName="Helvetica-Bold",fontSize=11,leading=14,textColor=teal,spaceBefore=9,spaceAfter=6,keepWithNext=True),
        "body":ParagraphStyle("body",fontName="Helvetica",fontSize=10.25,leading=14.6,textColor=colors.HexColor("#243645"),spaceAfter=7,allowWidows=0,allowOrphans=0),
        "cell":ParagraphStyle("cell",fontName="Helvetica",fontSize=9.4,leading=12.2,textColor=navy),
        "head":ParagraphStyle("head",fontName="Helvetica-Bold",fontSize=9.4,leading=12.2,textColor=colors.white),
    }
    def rich(s):
        s=html.escape(s)
        s=re.sub(r"\*\*(.*?)\*\*",r"<b>\1</b>",s)
        s=re.sub(r"`([^`]+)`",r"<font name='Courier'>\1</font>",s)
        return s
    flow=[];lines=text.splitlines();i=0
    while i<len(lines):
        s=lines[i].strip()
        if not s:i+=1;continue
        if s.startswith("|"):
            rows=[]
            while i<len(lines) and lines[i].strip().startswith("|"):
                vals=[x.strip() for x in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r"[:\- ]+",x) for x in vals):rows.append(vals)
                i+=1
            cells=[[Paragraph(rich(x),styles["head" if j==0 else "cell"]) for x in row] for j,row in enumerate(rows)]
            widths=[330,145] if len(rows[0])==2 else [160,175,140]
            t=Table(cells,colWidths=widths,repeatRows=1,hAlign="LEFT")
            t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),navy),("VALIGN",(0,0),(-1,-1),"TOP"),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#F2F6F8")]),("LINEBELOW",(0,0),(-1,-1),.3,line),("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),7),("LEFTPADDING",(0,0),(-1,-1),9),("RIGHTPADDING",(0,0),(-1,-1),9)]))
            flow.extend([t,Spacer(1,9)]);continue
        if s.startswith("# "):sty="title";s=s[2:]
        elif s.startswith("## "):sty="h2";s=s[3:]
        elif s.startswith("### "):sty="h3";s=s[4:]
        elif s.startswith("**Technical"):sty="meta";s=s.strip("*")
        else:sty="body"
        flow.append(Paragraph(rich(s),styles[sty]));i+=1
    def page(c,d):
        w,h=A4;c.setFillColor(teal);c.rect(54,h-38,25,3,fill=1,stroke=0)
        c.setFillColor(gray);c.setFont("Helvetica",8);c.drawString(86,h-39,"SYNTHFORGE AI  |  TECHNICAL RESEARCH REPORT")
        c.setStrokeColor(line);c.line(54,39,w-54,39);c.drawString(54,25,"v0.35.0  |  Local research release  |  24 December 2026")
        c.drawRightString(w-54,25,str(d.page))
    doc=SimpleDocTemplate(str(args.output),pagesize=A4,leftMargin=54,rightMargin=54,topMargin=56,bottomMargin=53,title="SynthForge AI: A Reproducible Framework for Synthetic Professional Task Generation, Validation and Agent Evaluation",author="SynthForge AI research portfolio")
    doc.build(flow,onFirstPage=page,onLaterPages=page)
if __name__=="__main__":main()
