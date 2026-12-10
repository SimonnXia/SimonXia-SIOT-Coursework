from pathlib import Path
from copy import deepcopy
import shutil
from docx import Document
from docx.shared import Pt, Mm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION_START
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image
R=Path.cwd();OUT=R/'output/report';src=Path('/Users/summer/Desktop/SIOT_Report_Simon_Xia.docx')
backup=R/'backups/report_before_layout_html_update';backup.mkdir(exist_ok=True)
for name,p in [('User_Report.docx',src),('Previous_Report.docx',OUT/'SIOT_Report_Simon_Xia.docx'),('Previous_Report.pdf',R/'output/pdf/SIOT_Report_Simon_Xia.pdf')]:
 if not (backup/name).exists():shutil.copy2(p,backup/name)
d=Document(src);ps=list(d.paragraphs)
# Preserve the user's actual content and section/column breaks.
for p in d.paragraphs:
 if p.alignment==WD_ALIGN_PARAGRAPH.JUSTIFY:p.alignment=WD_ALIGN_PARAGRAPH.LEFT
 if p.text.strip() and p.style.name=='Normal':
  p.paragraph_format.space_after=Pt(5)
  p.paragraph_format.line_spacing=Pt(13.5)
  p.paragraph_format.widow_control=True
 for run in p.runs:
  if run.font.size and run.font.size.pt<10:run.font.size=Pt(10)
for name in ['Heading 1','Heading 2']:
 s=d.styles[name];s.paragraph_format.keep_with_next=True;s.paragraph_format.space_before=Pt(7);s.paragraph_format.space_after=Pt(5)
 s.font.size=Pt(12 if name=='Heading 1' else 11.5)
d.styles['Normal'].font.size=Pt(11)
d.styles['Title'].font.size=Pt(24);d.styles['Title'].paragraph_format.line_spacing=Pt(28)
d.styles['Caption'].font.size=Pt(10)
ps[3].text='A Voice-Interactive Desktop Robot:\nSensing and Response'
ps[9].text='Presentation video: RobotbySimonXia.mp4 (3 min 58 s)\nPublic video URL: pending upload'
ps[9].paragraph_format.space_after=Pt(10)
extra=ps[10].insert_paragraph_before('Interactive dashboard: SIOT Device_Seven_Day_Demo.html\nLatest interface reproduced in Appendix A; the HTML retains interactive controls.')
extra.paragraph_format.space_after=Pt(10)
extra=ps[10].insert_paragraph_before('Firmware source: Xiaozhi_SIOT Device_Firmware_Source.zip')
extra.paragraph_format.space_after=Pt(8)
extra=ps[10].insert_paragraph_before('9 December 2026')
# Remove a stray escaped punctuation artifact.
ps[77].text=ps[77].text.replace('week.\\\\.', 'week.').replace('week.\\.', 'week.')
ps[59].text=ps[59].text.rstrip()+' Appendix A shows the updated HTML interface.'
ps[82].text='The charts show that the display can distinguish levels, states and brief command changes without filling gaps. The updated HTML is labelled “Demo data”; Appendix A reproduces its sensor, voice, command and event views.'
ps[98].text=ps[98].text.replace('[1,11]', '[1,10,11]').replace('the public code, data and video links still need to be added.', 'the presentation video is now supplied, while public code, data and video links still need to be added.')
# Consistent table hierarchy and subtle row rules.
for t in d.tables:
 for i,row in enumerate(t.rows):
  for cell in row.cells:
   props=cell._tc.get_or_add_tcPr()
   borders=props.find(qn('w:tcBorders'))
   if borders is None:borders=OxmlElement('w:tcBorders');props.append(borders)
   border=OxmlElement('w:bottom');border.set(qn('w:val'),'single');border.set(qn('w:sz'),'4');border.set(qn('w:color'),'D9E0E6');borders.append(border)
   for p in cell.paragraphs:
    p.alignment=WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_after=Pt(3);p.paragraph_format.space_before=Pt(2)
    for r in p.runs:r.font.size=Pt(10);r.bold=(i==0)
# Balance the opening page without changing its content.
for item in [ps[18],ps[19]]:ps[15]._p.addprevious(item._p)
ps[2].paragraph_format.space_after=Mm(8)
# Simplify running headers, preserving the six fixed main-text sections.
for i,s in enumerate(d.sections):
 if i in range(1,7):s.header.paragraphs[0].text='Simon Xia, DESE71003, 9 December 2026'
 for p in s.header.paragraphs+s.footer.paragraphs:
  for r in p.runs:r.font.name='Times New Roman';r.font.size=Pt(10)
def section(number):
 s=d.add_section(WD_SECTION_START.NEW_PAGE)
 s._sectPr.find(qn('w:cols')).set(qn('w:num'),'1')
 s.header.is_linked_to_previous=False;s.footer.is_linked_to_previous=False
 s.header.paragraphs[0].text='Simon Xia, DESE71003, dashboard interface'
 s.footer.paragraphs[0].text=f'Appendix A - {number} of 2'
 s.footer.paragraphs[0].alignment=WD_ALIGN_PARAGRAPH.CENTER
 for p in s.header.paragraphs+s.footer.paragraphs:
  for r in p.runs:r.font.size=Pt(10)
def para(text,style=None):
 p=d.add_paragraph(text,style);p.alignment=WD_ALIGN_PARAGRAPH.LEFT;p.paragraph_format.space_after=Pt(6);return p
def fig(name,caption,width=178):
 p=d.add_paragraph();p.paragraph_format.space_after=Pt(3);p.paragraph_format.keep_with_next=True;p.paragraph_format.line_spacing=1
 p.add_run().add_picture(str(OUT/'assets'/f'{name}.png'),width=Mm(width))
 para(caption,'Caption')
section(1)
para('Appendix A. Updated interactive HTML','Heading 1')
para('The companion file SIOT Device_Seven_Day_Demo.html opens locally in a browser. These views use the same generated demonstration dataset discussed in Section V. Screenshots are enlarged for print; the PDF itself is not interactive.')
fig('html_overview','Fig. A1. Updated overview with the “Demo data” label, digital input states, microphone feature, voice state and commanded pose.')
para('Voice-state distribution','Heading 2')
fig('html_voice','Fig. A2. Non-idle states from the latest HTML. Idle accounts for 96.99% of the 591,000 samples. Every displayed percentage uses all received samples.',160)
section(2)
para('Appendix A. Commands and event records','Heading 1')
para('Input edges and action commands are counted separately. The hour selector provides a closer view of commanded movement; the event log retains source, event name and command ID.')
fig('html_actions','Fig. A3. Counts of input edges and started commands. These are different event types, not a physical-response success rate.',160)
fig('html_pose','Fig. A4. Commanded yaw and pitch on 8 December, 18:00–19:00. Blue: yaw; orange: pitch. Lines are minute means; vertical marks show minimum and maximum commands.')
fig('html_events','Fig. A5. The latest event rows in the HTML. Command IDs relate lifecycle events; “unverified” denotes the absence of position feedback.')
d.core_properties.title='A Voice-Interactive Desktop Robot: Sensing and Response'
d.core_properties.author='Simon Xia';d.core_properties.subject='DESE71003 coursework report with updated HTML interface and video metadata'
d.save(OUT/'SIOT_Report_Simon_Xia.docx')
shutil.copy2(R/'output/demo/SIOT Device_Seven_Day_Demo.html',OUT/'SIOT Device_Seven_Day_Demo.html')
print(OUT/'SIOT_Report_Simon_Xia.docx')
for p in sorted((OUT/'assets').glob('html_*.png')):
 im=Image.open(p);print(p.name,im.size)
