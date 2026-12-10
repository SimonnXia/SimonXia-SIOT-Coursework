"""Publication figures from the labelled synthetic dashboard, not hardware data."""
from pathlib import Path
import json,os,time
os.environ['TZ']='Asia/Shanghai';time.tzset()
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
ROOT=Path(__file__).resolve().parents[2];data=json.loads((ROOT/'output/demo/synthetic_dashboard.json').read_text());assets=ROOT/'output/report/assets'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.labelsize':10,'xtick.labelsize':10,'ytick.labelsize':10,'legend.fontsize':10,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#8193AB','axes.labelcolor':'#18334B','text.color':'#18334B','xtick.color':'#18334B','ytick.color':'#18334B'})
blue,orange,teal='#284C97','#C14B19','#176B60'
def canvas():
 f,ax=plt.subplots(figsize=(238/72,2.10));f.subplots_adjust(left=.20,right=.96,bottom=.24,top=.84);ax.set_title('Synthetic data',loc='left',fontsize=10,pad=9,color='#526578');ax.grid(axis='y',color='#E4E9F0',lw=.5);ax.set_axisbelow(True);return f,ax
start=data['provenance']['start'];weekly=data['analytics']['weekly'];by={int((r['t']-start)//3600):r for r in weekly};x=np.arange(168)/24+2
f,ax=canvas();ax.plot(x,[by.get(h,{}).get('dbfs',np.nan) for h in range(168)],color=blue,lw=1.3);ax.set(xlabel='December 2026 (UTC+8)',ylabel='Mean level (dBFS)',xticks=range(2,9),yticks=[-70,-55,-40],ylim=(-75,-30));f.savefig(assets/'demo_sound.png',dpi=300);plt.close(f)
f,ax=canvas();days=sorted(data['offline_days'])
for offset,k,label,col in [(-.25,'ir12','IR12',blue),(0,'ir13','IR13',orange),(.25,'touch','Touch',teal)]:
 vals=[]
 for day in days:
  rr=[r for r in weekly if time.strftime('%Y-%m-%d',time.localtime(r['t']))==day];vals.append(100*sum(r[k] for r in rr)/sum(r['n'] for r in rr))
 ax.bar(np.arange(7)+offset,vals,width=.23,label=label,color=col)
ax.set(xlabel='December 2026 (UTC+8)',ylabel='Active samples (%)',xticks=range(7),xticklabels=range(2,9),ylim=(0,.65),yticks=[0,.2,.4,.6]);ax.legend(loc='upper left',ncols=3,handlelength=.7,columnspacing=.7,borderpad=.1,frameon=False);f.savefig(assets/'demo_inputs.png',dpi=300);plt.close(f)
f,ax=canvas();rows=data['analytics']['voice'];total=sum(r['n'] for r in rows);idle=sum(r['n'] for r in rows if r['state']=='idle');rows=[r for r in rows if r['state']!='idle'];v=[100*r['n']/total for r in rows]
ax.barh([r['state'] for r in rows],v,color=[orange,blue,teal][:len(v)],height=.5);ax.invert_yaxis();ax.set(xlabel='All received samples (%)',xlim=(0,2.6),xticks=[0,1,2]);ax.grid(axis='x',color='#E4E9F0',lw=.5);f.subplots_adjust(left=.32,top=.69);ax.set_title('Synthetic data',loc='left',fontsize=10,pad=30,color='#526578');ax.text(0,1.08,f'Idle: {100*idle/total:.2f}% (not plotted)',transform=ax.transAxes,fontsize=10)
for i,value in enumerate(v):ax.text(value+.06,i,f'{value:.2f}',va='center',fontsize=10)
f.savefig(assets/'demo_voice.png',dpi=300);plt.close(f)
f,ax=canvas();selected=[r for r in data['offline_days']['2026-12-08']['analytics']['poses'] if time.localtime(r['t']).tm_hour==18 and time.localtime(r['t']).tm_min<=10];mins=[time.localtime(r['t']).tm_min for r in selected]
for k,label,col,ls in [('yaw','Yaw',blue,'-'),('pitch','Pitch',orange,'--')]:
 ax.plot(mins,[r[k] for r in selected],label=label,color=col,lw=1.3,linestyle=ls,marker='o',markersize=2.5)
 ax.vlines(mins,[r[k+'_min'] for r in selected],[r[k+'_max'] for r in selected],color=col,alpha=.45,lw=2)
ax.set(xlabel='Minutes after 18:00, 8 Dec',ylabel='Command (degrees)',ylim=(85,140),yticks=[90,105,120],xticks=[0,5,10]);ax.legend(loc='upper left',ncols=2,handlelength=1.3,columnspacing=.7,frameon=False,borderpad=.1);f.savefig(assets/'demo_motion.png',dpi=300);plt.close(f)
print('Four refined figures; minimum 10 pt at embedded width.')
