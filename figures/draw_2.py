"""Render Fig. 2 using only the newly reconstructed table directory."""
from pathlib import Path
import sys
import numpy as np
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt, font_manager

ROOT = Path(sys.argv[1])
def read(name):
    return np.genfromtxt(ROOT/name,delimiter=',',names=True,dtype=None,encoding='utf8')


ecdf = read('ecdf.csv')
x, F = ecdf['gain_pp'], ecdf['cumulative_pct']
mean_gain = np.average(x, weights=ecdf['graphs'])
a = read('paired_intervals.csv')
assert a['setting'].tolist()==['adaptive','threshold']
stats = np.c_[a['estimate_pp'],a['lower95_pp'],a['upper95_pp']]

# Match the manuscript's 372 TeX point width and the styles of Figs. 3 and 4.
W=372*72/72.27
H=177
INK='#19232D'
BLACK='#14191E'
SLATE='#475D70'
GRID='#D8E0E6'
BLUE='#165B8D'
fonts={f.name for f in font_manager.fontManager.ttflist}
sans=next(f for f in ('Arial','Liberation Sans','DejaVu Sans') if f in fonts)
mpl.rcParams.update({
 'font.family':sans,'font.size':8,'axes.labelsize':8.1,'axes.labelpad':3.4,
 'axes.linewidth':.64,'axes.edgecolor':BLACK,'axes.labelcolor':INK,
 'text.color':INK,'xtick.color':INK,'ytick.color':INK,
 'xtick.labelsize':7.5,'ytick.labelsize':7.5,'xtick.major.pad':2.6,'ytick.major.pad':2.6,
 'xtick.major.size':2.8,'ytick.major.size':2.8,'xtick.major.width':.62,'ytick.major.width':.62,
 'axes.axisbelow':True,'grid.color':GRID,'grid.linewidth':.44,
 'pdf.fonttype':42,'ps.fonttype':42,'svg.fonttype':'none','svg.hashsalt':'Fig2-Attribution',
 'figure.facecolor':'white','savefig.facecolor':'white','axes.unicode_minus':True})
fig=plt.figure(figsize=(W/72,H/72),dpi=144)
for x0,letter,title in [(2,'a','Worst-case hit share'),(193,'b','Observed hit share')]:
    fig.text(x0/W,1-7/H,f'({letter})',va='center',fontsize=9.35,weight='bold')
    fig.text((x0+16)/W,1-7/H,title,va='center',fontsize=9.1,weight='bold')
a=fig.add_axes([32/W,33/H,144/W,121/H])
a.set(xlim=(0,10.25),ylim=(0,105))
a.set_xticks([0,2,4,6,8,10])
a.set_yticks(np.arange(0,101,20))
a.grid(axis='y')
a.step(np.r_[x,10.25],np.r_[F,100],where='post',color=BLUE,lw=1.42)
a.plot(x[1:],F[1:],'o',ms=3.3,mfc=BLUE,mec=BLUE,mew=.5,zorder=4)
a.plot(0,F[0],'o',ms=4.3,mfc=BLUE,mec='white',mew=.55,zorder=5,clip_on=False)
a.set_ylabel('Cumulative share of graphs (%)')
a.set_xlabel('Minimax − two-level split (pp)')
a.text(.055,.875,'1,023 graphs',transform=a.transAxes,weight='bold',fontsize=8.1)
a.text(.055,.78,'Mean gain +%.2f pp'%mean_gain,transform=a.transAxes,fontsize=7.6)
a.annotate(f'{F[0]:.1f}% tied',xy=(0,F[0]),xytext=(4,-6),textcoords='offset points',
           ha='left',va='top',color=BLUE,fontsize=7.8)
b=fig.add_axes([195/W,33/H,166/W,121/H])
b.set(xlim=(-5,25),ylim=(0,2))
b.set_xticks(np.arange(-5,26,5))
b.set_yticks([])
b.set_xlabel('Minimax − local rule L (pp)')
b.axhline(1,lw=.6,color=GRID)
b.axvline(0,ls=(0,(3,2.3)),lw=.8,color=SLATE)
def number(v,sign=False):
    return (f'{v:+.2f}' if sign else f'{v:.2f}').replace('-','−')
for r,title,size,vals,mk,col in zip((1,0),('Adaptive search','Threshold test'),
        ('216 updates','40 public models'),stats,('s','o'),(BLUE,SLATE)):
    est,lo,hi=vals
    b.text(-4,r+.80,title,ha='left',va='center',fontsize=8.05,weight='bold',
           bbox=dict(fc='white',ec='none',pad=.55))
    b.text(24,r+.80,size,ha='right',va='center',fontsize=7.7,color=SLATE)
    b.errorbar(est,r+.49,xerr=[[est-lo],[hi-est]],color=col,fmt=mk,markersize=4.9,
               mfc=col if mk=='s' else 'white',mec=col,mew=.98,elinewidth=1.1,capsize=2.7,zorder=4)
    b.text(10,r+.19,f'{number(est,True)}  [{number(lo)}, {number(hi)}]',
           ha='center',va='center',fontsize=8.1,color=INK)
fig.canvas.draw()
renderer=fig.canvas.get_renderer()
for t in fig.findobj(mpl.text.Text):
    if t.get_visible() and t.get_text() and t.get_window_extent(renderer).width:
        bb=t.get_window_extent(renderer)
        assert bb.xmin>-.5 and bb.ymin>-.5 and bb.xmax<fig.bbox.width+.5 and bb.ymax<fig.bbox.height+.5,t.get_text()
fig.savefig(ROOT.parent/'fig2.pdf',dpi=600,metadata={
    'Title':'Worst-case and observed hit shares under conflict-only minimax',
    'CreationDate':None})
plt.close(fig)
