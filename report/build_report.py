from pathlib import Path
import sys
import textwrap
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.shared import Mm, Pt, Inches, RGBColor
from docx.enum.section import WD_SECTION_START
from docx.enum.text import WD_BREAK, WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
import report_content as c

HERE=Path(__file__).resolve().parent
ASSETS=HERE/'assets'
ASSETS.mkdir(exist_ok=True)
FONT=Path('/System/Library/Fonts/Supplemental')
S=4
W=238

def figure(name, boxes, height):
    im=Image.new('RGB',(W*S,height*S),'white');d=ImageDraw.Draw(im)
    regular=ImageFont.truetype(str(FONT/'Arial.ttf'),int(10*S))
    bold=ImageFont.truetype(str(FONT/'Arial Bold.ttf'),int(10*S))
    for x,y,w,h,title,lines,dashed in boxes:
        rect=(x*S,y*S,(x+w)*S,(y+h)*S)
        d.rectangle(rect,fill='#F3F5F7',outline=None)
        if dashed:
            for xx in range(x,x+w,8):
                d.line((xx*S,y*S,min(xx+4,x+w)*S,y*S),fill='#506070',width=3)
                d.line((xx*S,(y+h)*S,min(xx+4,x+w)*S,(y+h)*S),fill='#506070',width=3)
            for yy in range(y,y+h,8):
                d.line((x*S,yy*S,x*S,min(yy+4,y+h)*S),fill='#506070',width=3)
                d.line(((x+w)*S,yy*S,(x+w)*S,min(yy+4,y+h)*S),fill='#506070',width=3)
        else:d.rectangle(rect,outline='#233847',width=4)
        d.text(((x+8)*S,(y+6)*S),title,font=bold,fill='#152938')
        for j,line in enumerate(lines):d.text(((x+8)*S,(y+21+j*12)*S),line,font=regular,fill='#222222')
    for idx,(a,b) in enumerate(zip(boxes,boxes[1:])):
        x=W//2;y1=a[1]+a[3]+2;y2=b[1]-3
        # Dashed arrows deliberately indicate a physically unverified link.
        for yy in range(y1,y2-2,5):d.line((x*S,yy*S,x*S,min(yy+2,y2)*S),fill='#506070',width=4)
        d.polygon([(x*S,y2*S),((x-3)*S,(y2-4)*S),((x+3)*S,(y2-4)*S)],fill='#506070')
        if name=='architecture' and idx==0:
            d.polygon([(x*S,y1*S),((x-3)*S,(y1+4)*S),((x+3)*S,(y1+4)*S)],fill='#506070')
    im.save(ASSETS/(name+'.png'),dpi=(288,288))

figure('architecture',[
 (2,2,234,60,'Physical input modules', ['IR12 / IR13 + touch11','INMP441 microphone over I2S'],False),
 (2,84,234,72,'One ESP32-S3 controller', ['Xiaozhi dialogue + MCP tools','Debounce + acoustic features','Bounded yaw / pitch queue'],False),
 (2,178,234,72,'Outputs and communications', ['SH1106 screen + two MG90S','WiFi dialogue / USB telemetry','Local HTTP -> SQLite / exports'],False),
],254)

doc=Document()
normal=doc.styles['Normal']
normal.font.name='Times New Roman';normal.font.size=Pt(11)
normal.paragraph_format.line_spacing=Pt(13)
normal.paragraph_format.space_after=Pt(5)
normal.paragraph_format.widow_control=True
for name in ['Title','Subtitle','Heading 1','Heading 2','Caption','Header','Footer']:
    st=doc.styles[name];st.font.name='Times New Roman';st.font.color.rgb=RGBColor(0,0,0)
    st.font.size=Pt(11)
    st.paragraph_format.space_after=Pt(5)
for name in ['Heading 1','Heading 2']:
    st=doc.styles[name];st.font.bold=True;st.font.size=Pt(11.5)
    st.paragraph_format.space_before=Pt(7);st.paragraph_format.keep_with_next=True
doc.styles['Caption'].font.size=Pt(10)
doc.styles['Caption'].font.bold=False
doc.styles['Caption'].font.italic=False
doc.styles['Caption'].paragraph_format.line_spacing=Pt(11.5)
doc.styles['Title'].font.size=Pt(25)
doc.styles['Title'].paragraph_format.line_spacing=Pt(28)
doc.styles['Subtitle'].font.size=Pt(15)
for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):
    border.set(qn('w:val'),'nil')
for style in doc.styles:
    if style.name in ['Normal','Title','Subtitle','Heading 1','Heading 2','Caption','Header','Footer']:
        rp=style.element.get_or_add_rPr()
        rf=rp.find(qn('w:rFonts'))
        if rf is None:
            rf=OxmlElement('w:rFonts');rp.append(rf)
        for key in list(rf.attrib):
            if 'Theme' in key or 'theme' in key:del rf.attrib[key]
        for key in ['ascii','hAnsi','eastAsia','cs']:rf.set(qn('w:'+key),'Times New Roman')

def setup(section,cols=1,footer=''):
    section.page_width=Mm(210);section.page_height=Mm(297)
    section.top_margin=Mm(17);section.bottom_margin=Mm(17)
    section.left_margin=Mm(16);section.right_margin=Mm(16)
    section.header_distance=Mm(7);section.footer_distance=Mm(8)
    col=section._sectPr.find(qn('w:cols'))
    col.set(qn('w:num'),str(cols));col.set(qn('w:space'),'400')
    section.header.is_linked_to_previous=False
    section.footer.is_linked_to_previous=False
    hp=section.header.paragraphs[0];hp.text='';hp.style='Header'
    if cols==2:
        hp.text='Simon Xia, DESE71003, evidence snapshot: '+c.DATE
        for r in hp.runs:r.font.size=Pt(10)
    fp=section.footer.paragraphs[0];fp.text=footer;fp.alignment=WD_ALIGN_PARAGRAPH.CENTER
    for r in fp.runs:r.font.size=Pt(10)

def para(text,style=None):
    p=doc.add_paragraph(text,style)
    if style is None:p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
    return p

def table(block):
    _,caption,headers,rows,widths=block
    cap=para(caption,'Caption');cap.paragraph_format.keep_with_next=True
    t=doc.add_table(rows=1,cols=len(headers));t.autofit=False
    width_mm=(178-7.05)/2
    ratios=widths or [1/len(headers)]*len(headers)
    tw=t._tbl.tblPr.find(qn('w:tblW'))
    tw.set(qn('w:type'),'dxa');tw.set(qn('w:w'),str(Mm(width_mm).twips))
    for column,ratio in zip(t.columns,ratios):column.width=Mm(width_mm*ratio)
    for cell,ratio,txt in zip(t.rows[0].cells,ratios,headers):
        cell.width=Mm(width_mm*ratio);cell.text=txt
        shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'E9EEF2');cell._tc.get_or_add_tcPr().append(shade)
    repeat=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for row in rows:
        cells=t.add_row().cells
        for cell,ratio,txt in zip(cells,ratios,row):cell.width=Mm(width_mm*ratio);cell.text=txt
    for i,row in enumerate(t.rows):
        no=OxmlElement('w:cantSplit');row._tr.get_or_add_trPr().append(no)
        for cell in row.cells:
            pr=cell._tc.get_or_add_tcPr();m=OxmlElement('w:tcMar')
            for edge in ['top','left','bottom','right']:
                e=OxmlElement('w:'+edge);e.set(qn('w:w'),'65');e.set(qn('w:type'),'dxa');m.append(e)
            pr.append(m)
            for p in cell.paragraphs:
                p.paragraph_format.space_after=Pt(2);p.paragraph_format.space_before=Pt(1)
                p.paragraph_format.line_spacing=Pt(11.5)
                for run in p.runs:
                    run.font.name='Times New Roman';run.font.size=Pt(10)
                    if i==0:run.bold=True
    para('').paragraph_format.space_after=Pt(0)

def add_block(b):
    if b[0]=='p':para(b[1])
    elif b[0]=='h':para(b[1],'Heading 1' if b[1].startswith(('I.','II.','III.','IV.','V.','VI.','VII.')) else 'Heading 2')
    elif b[0]=='eq':
        p=para(b[1]);p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        for r in p.runs:r.italic=True;r.font.size=Pt(10.5)
    elif b[0]=='fig':
        p=doc.add_paragraph();p.paragraph_format.keep_with_next=True
        p.paragraph_format.line_spacing=1.0
        p.add_run().add_picture(str(ASSETS/(b[1]+'.png')),width=Pt(W))
        para(b[2],'Caption')
    elif b[0]=='table':table(b)

def hyperlink(p,label,url):
    link=OxmlElement('w:hyperlink');link.set(qn('r:id'),p.part.relate_to(url,RT.HYPERLINK,is_external=True))
    r=OxmlElement('w:r');rp=OxmlElement('w:rPr')
    fonts=OxmlElement('w:rFonts');fonts.set(qn('w:ascii'),'Times New Roman');fonts.set(qn('w:hAnsi'),'Times New Roman');rp.append(fonts)
    size=OxmlElement('w:sz');size.set(qn('w:val'),'22');rp.append(size)
    color=OxmlElement('w:color');color.set(qn('w:val'),'174A6B');rp.append(color)
    r.append(rp);tx=OxmlElement('w:t');tx.text=label;r.append(tx);link.append(r);p._p.append(link)

setup(doc.sections[0],1,'Cover page')
p=para('IMPERIAL COLLEGE LONDON');p.paragraph_format.space_before=Mm(13)
para('Dyson School of Design Engineering')
p=para('DESE71003 - Sensing and Internet of Things');p.paragraph_format.space_after=Mm(20)
para(c.TITLE,'Title')
para(c.SUBTITLE,'Subtitle')
p=para('Coursework: Sensing and Internet of Things term project');p.paragraph_format.space_before=Mm(10)
para('Author: '+c.AUTHOR)
para('CID: '+c.CID)
para('Date: '+c.DATE)
p=para('Code and data URL: not yet published');p.paragraph_format.space_before=Mm(10)
para('Presentation video URL: not yet produced or published')
p=para('Report status');p.paragraph_format.space_before=Mm(13);p.runs[0].bold=True
para('Draft for author review. The software has passed host tests and ESP32-S3 builds, but the instrumented build still needs testing on the robot. Figures 2–5 demonstrate the dashboard with synthetic data. Genuine recordings and the public code, data and video links are still required.')
para('Prepared against Coursework Outline v1.2 (November 2026). Main text: six pages. References follow separately. This draft does not claim full completion of the assessed prototype or sensing-data requirements.')

for i,page in enumerate(c.PAGES,1):
    setup(doc.add_section(WD_SECTION_START.NEW_PAGE),2,f'Main text - {i} of 6')
    for j,col in enumerate(page):
        if j:
            p=doc.add_paragraph();p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=Pt(1)
            p.add_run().add_break(WD_BREAK.COLUMN)
        for b in col:add_block(b)

setup(doc.add_section(WD_SECTION_START.NEW_PAGE),1,'References - outside the six-page main text')
para('References','Heading 1')
for n,txt,url in c.REFERENCES:
    p=para('['+n+'] '+txt)
    p.paragraph_format.space_after=Pt(7)
    if url:
        p.add_run(' ');hyperlink(p,'Source link',url)

doc.core_properties.title=c.TITLE
doc.core_properties.subject='DESE71003 evidence-based report draft'
doc.core_properties.author=c.AUTHOR
doc.core_properties.keywords='SIOT; SIOT Device; single-board; multimodal sensing; software validation'
out=HERE/'SIOT_Report_Simon_Xia.docx'
doc.save(out)
print(out)
