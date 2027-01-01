"""Redraw Figs. 3 and 4 from the three reconstructed result tables."""
from pathlib import Path
import sys
import csv
import numpy as np
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt,font_manager
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
ROOT=Path(sys.argv[1])
KINDS=('rhs','coefficient','reverse')
NAMES=('Threshold','Coefficient','Direction')
def records(file):
    with (ROOT/file).open(encoding="utf8") as f:
        return list(csv.DictReader(f))
def to_tuple(row,*names):
    return tuple(float(row[k]) for k in names)
models={}
for r in records("fig3_estimates.csv"):
    i=r["intervention"]
    models[i,r["metric"]]=to_tuple(r,"estimate","lo95","hi95")
    if r["metric"]=="gain":models[i,"count"]=int(r["improved_models"]),int(r["models"])
rates={(int(r["budget"]),r["outcome"],int(r["branch"]=="continue")):
   (to_tuple(r,"rate_pct","lo95_pct","hi95_pct"),int(r["successes"])) for r in records("fig4ab_rates.csv")}
effects={(int(r["budget"]),r["contrast"]):to_tuple(r,"difference_pp","lo95_pp","hi95_pp")
   for r in records("fig4c_paired_effects.csv")}

# Canvas measures in PostScript points. The manuscript has 372 TeX points per line.
W=372*72/72.27
INK='#19232D'
BLACK='#14191E'
SLATE='#475D70'
GRID='#D8E0E6'
RULE='#AEBCC5'
BLUE='#165B8D'
TEAL='#007A72'
RUST='#B44C18'
GOLD='#E8AE58'
LIGHT='#DFECEF'
fonts={f.name for f in font_manager.fontManager.ttflist}
sans=next(f for f in ('Arial','Liberation Sans','DejaVu Sans') if f in fonts)
serif=next(f for f in ('Times New Roman','Liberation Serif','DejaVu Serif') if f in fonts)
mpl.rcParams.update({
 'font.family':sans, 'font.size':8, 'axes.labelsize':8.1, 'axes.labelpad':3.4,
 'axes.linewidth':.64, 'axes.edgecolor':BLACK, 'axes.labelcolor':INK,
 'text.color':INK, 'xtick.color':INK, 'ytick.color':INK,
 'xtick.labelsize':7.5,'ytick.labelsize':7.5,
 'xtick.major.pad':2.6,'ytick.major.pad':2.6,
 'xtick.major.size':2.8, 'ytick.major.size':2.8,
 'xtick.major.width':.62,'ytick.major.width':.62,
 'xtick.direction':'out', 'ytick.direction':'out',
 'axes.axisbelow':True, 'grid.color':GRID,'grid.linewidth':.44,
 'pdf.fonttype':42, 'ps.fonttype':42, 'svg.fonttype':'none',
 'hatch.linewidth':.4,'svg.hashsalt':'lp-milp-artwork-v1',
 'figure.facecolor':'white','savefig.facecolor':'white',
 'axes.unicode_minus':True,'lines.solid_capstyle':'round',
})
class Page:
    def __init__(self, height, figure, review):
        self.pad=0
        self.w=W+2*self.pad
        self.h=height
        self.f=plt.figure(figsize=(self.w/72,self.h/72),dpi=144)
    def X(self,x):
        return (x+self.pad)/self.w
    def Y(self,y):
        return 1-(y+self.pad)/self.h
    def ax(self,x,y,w,h):
        return self.f.add_axes([self.X(x),self.Y(y+h),w/self.w,h/self.h])
    def text(self,x,y,s,size=8,bold=False,ha='left',color=INK,**kw):
        self.f.text(self.X(x),self.Y(y),s,ha=ha,va='center',fontsize=size,
                    fontweight='bold' if bold else 'normal',color=color,**kw)
    def heading(self,x,y,letter,s):
        self.text(x,y,'('+letter+')',9.35,True)
        self.text(x+16,y,s,9.1,True)
    def line(self,x0,y0,x1,y1,co=RULE,lw=.55,**kw):
        self.f.add_artist(Line2D([self.X(x0),self.X(x1)],[self.Y(y0),self.Y(y1)],
                                transform=self.f.transFigure,color=co,lw=lw,**kw))
    def symbol(self,x,y,co,mk,fill=True,ms=4.5):
        self.line(x,y,x,y,co,0,marker=mk,mfc=co if fill else 'white',mec=co,mew=.9,ms=ms)
    def patch(self,x,y,co,hatch):
        self.f.add_artist(Rectangle((self.X(x),self.Y(y+3.3)),12/self.w,6.6/self.h,
                        transform=self.f.transFigure,facecolor=co,
                        hatch=hatch,edgecolor=INK,lw=.4))
    def check_edges(self):
        self.f.canvas.draw()
        rr=self.f.canvas.get_renderer()
        for t in self.f.findobj(mpl.text.Text):
            if t.get_visible() and t.get_text() and t.get_window_extent(rr).width>0:
                bb=t.get_window_extent(rr)
                assert (bb.xmin>-.5 and bb.ymin>-.5 and bb.xmax<self.f.bbox.width+.5
                        and bb.ymax<self.f.bbox.height+.5), (t.get_text(),bb,self.f.bbox)


def vert(ax,x,stat,co,mk,fill=True):
    mid,lo,hi=stat
    ax.errorbar(x,mid,yerr=[[mid-lo],[hi-mid]],fmt=mk,markersize=4.45,
                mfc=co if fill else 'white',mec=co,mew=.95,color=co,
                elinewidth=1,capsize=2.25,zorder=4)


def horizontal(ax,y,stat,co,mk,fill=True):
    mid,lo,hi=stat
    ax.errorbar(mid,y,xerr=[[mid-lo],[hi-mid]],color=co,fmt=mk,
        markersize=4.55,mfc=co if fill else 'white',mec=co,mew=.95,
        elinewidth=1.2,capsize=2.25,zorder=4)


def scale(ax,limits,ticks,height):
    ax.set_xlim(*limits)
    ax.set_ylim(height,0)
    ax.set_yticks([])
    ax.set_xticks(ticks)
    for s in ['left','top','right']:
        ax.spines[s].set_visible(False)
    ax.grid(axis='x')
    ax.axvline(0, color=SLATE,ls=(0,(3,2.2)),lw=.85,zorder=2)


def fig3(review):
    p=Page(300,3,review)
    p.heading(2,7,'a','Sources of loss under L')
    p.heading(193,7,'b','Hit share on mixed updates')
    a=p.ax(29,60,147,107)
    b=p.ax(220,60,147,107)
    barstyles=[('A','No active target',GOLD,'///'),
               ('B','Target outside the conflict','#A5D6CD','...'),
               ('C','Split within the conflict','#39749F','')]
    rules=[('U','Uniform over active writers (U)',SLATE,'o',False),
           ('mm','Conflict-only minimax',TEAL,'^',True),
           ('L','Local conflict rule (L)',BLUE,'s',True)]
    for j,(key,name,co,hatch) in enumerate(barstyles):
        y=23+11*j
        p.patch(30,y,co,hatch)
        p.text(47,y,key,7.65,style='italic')
        if key!='A':
            p.text(52.4,y+1.9,'out' if key=='B' else 'in',5.7)
        p.text(64,y,name,7.6)
    for j,(key,name,co,mk,fill) in enumerate(rules):
        y=23+11*j
        p.symbol(225,y,co,mk,fill)
        p.text(234,y,name,7.6)
    for i,kind in enumerate(KINDS):
        bottom=0
        for key,name,co,hatch in barstyles:
            h=models[kind,key][0]
            if h>1e-9:
                a.bar(i,h,bottom=bottom,width=.52,facecolor=co,edgecolor=INK,
                      lw=.46,hatch=hatch,zorder=3)
            bottom+=h
        assert np.isclose(bottom,models[kind,'total_loss'][0])
        a.annotate(f'{bottom:.2f}%',(i,bottom),xytext=(0,4.1),textcoords='offset points',
                   ha='center',va='bottom',fontsize=7.55,weight='bold')
        for offset,(key,name,co,mk,fill) in zip([-.23,0,.23],rules):
            vert(b,i+offset,models[kind,key],co,mk,fill)
    a.set_ylim(0,6.0)
    a.set_yticks(range(7))
    b.set_ylim(45,105)
    b.set_yticks(range(50,101,10))
    a.set_ylabel('Mean loss per trigger (%)')
    b.set_ylabel('Mean hit share (%)')
    for ax in (a,b):
        ax.set_xlim(-.52,2.52)
        ax.set_xticks([0,1,2],NAMES,fontsize=7.45)
        ax.tick_params(axis='x',length=0,pad=5)
        ax.grid(axis='y')
    for x in (.5,1.5):
        b.axvline(x,color=GRID,ls=(0,(2,2)),lw=.57,zorder=0)
    p.heading(2,200,'c','Selective spending vs. uniform scaling at equal cost')
    p.text(3,217,'Intervention',7.65,True)
    p.text(132,217,'Gain per trigger (pp)',7.65,True,ha='center')
    p.text(257,217,'Gain [95% CI]',7.65,True,ha='center')
    p.text(342,217,'Improved',7.65,True,ha='center')
    p.line(2,225,W-3,225,SLATE,.58)
    c=p.ax(63,225,138,57)
    scale(c,(-.055,.805),[0,.2,.4,.6,.8],57)
    c.set_xticklabels(['0','0.2','0.4','0.6','0.8'])
    for i,(kind,name) in enumerate(zip(KINDS,NAMES)):
        y=9.5+i*19
        s=models[kind,'gain']
        pos,total=models[kind,'count']
        horizontal(c,y,s,BLUE,'D')
        p.text(3,225+y,name,7.85)
        p.text(257,225+y,f'{s[0]:.3f}  [{s[1]:.3f}, {s[2]:.3f}]',7.8,ha='center')
        p.text(342,225+y,f'{pos}/{total}',7.85,ha='center')
    p.line(2,282,63,282,BLACK,.64)
    p.line(201,282,W-3,282,BLACK,.64)
    return p


def fmt_effect(s):
    return (f'{s[0]:+.1f}  [{s[1]:.1f}, {s[2]:.1f}]').replace('-','−')


def fig4(review):
    p=Page(360,4,review)
    p.heading(2,7,'a','6 attempts')
    p.heading(193,7,'b','12 attempts')
    for x,key,co,mk,pattern,fill in [(88,'First return',SLATE,'o',(0,(4,2.3)),False),
                                   (190,'Text selection',BLUE,'s','-',True)]:
        p.line(x,24,x+23,24,co,1.28,ls=pattern)
        p.symbol(x+11.5,24,co,mk,fill)
        p.text(x+29,24,key,8)
    for budget,left,maximum,tick in [(6,31,23.3,5),(12,221,68,15)]:
        ax=p.ax(left,39,145,117)
        ax.set(xlim=(-.31,1.31),ylim=(0,maximum))
        ax.set_xticks([0,1],['Close','Continue'],fontsize=7.8)
        ax.set_yticks(np.arange(0,maximum,tick))
        ax.set_ylabel('Accepted returns (%)')
        ax.grid(axis='y')
        for key,co,mk,fill,ls in [('first',SLATE,'o',False,(0,(4,2.3))),
                                   ('text',BLUE,'s',True,'-')]:
            a,b=[rates[budget,key,k] for k in [0,1]]
            ax.plot([0,1],[a[0][0],b[0][0]],color=co,ls=ls,lw=1.35)
            for j,(stat,count) in enumerate([a,b]):
                vert(ax,j,stat,co,mk,fill)
                top=(key=='text')
                ax.annotate(f'{stat[0]:.1f}% ({count})',
                         xy=(j,stat[2] if top else stat[1]),xytext=(0,3.0 if top else -3.0),
                         textcoords='offset points',ha='center',va='bottom' if top else 'top',
                         color=co,fontsize=7.35,weight='bold' if top else 'normal',
                         bbox=dict(facecolor='white',edgecolor='none',pad=.5))
    p.heading(2,187,'c','Paired effects on return and discovery')
    p.text(3,203,'Contrast',7.7,True)
    p.text(107,203,'Attempts',7.55,True,ha='center')
    p.text(198,203,'Difference (pp)',7.7,True,ha='center')
    p.text(318,203,'Effect [95% CI]',7.7,True,ha='center')
    p.line(2,211,W-3,211,SLATE,.58)
    c=p.ax(130,211,136,132)
    scale(c,(-8,50),[0,10,20,30,40,50],132)
    labels=[('combined','Combined effect'),('selection_close','Text selection\nunder closure'),
            ('continuation_text','Continuation with\ntext selection'),('discovery','Discovery under\ncontinuation')]
    for group,(key,label) in enumerate(labels):
        center=16.5+group*33
        p.text(3,211+center,label,7.82,linespacing=1.15)
        for offset,budget,co,marker,fill in [(-6.7,6,RUST,'o',False),(6.7,12,BLUE,'s',True)]:
            y=center+offset
            s=effects[budget,key]
            horizontal(c,y,s,co,marker,fill)
            p.text(107,211+y,str(budget),7.8,True,ha='center',color=co)
            p.text(318,211+y,fmt_effect(s),7.9,ha='center')
        if group<3:
            ys=211+33*(group+1)
            p.line(2,ys,W-3,ys,GRID,.55)
    p.line(2,343,130,343,BLACK,.64)
    p.line(266,343,W-3,343,BLACK,.64)
    return p



if __name__=='__main__':
    for file,plot in [('fig3.pdf',fig3),('fig4.pdf',fig4)]:
        p=plot(False)
        p.check_edges()
        p.f.savefig(ROOT.parent/file,dpi=600,metadata={'CreationDate':None})
        plt.close(p.f)
