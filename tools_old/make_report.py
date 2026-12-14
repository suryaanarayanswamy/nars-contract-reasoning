import json,collections,re,sys,openpyxl
sys.path.insert(0,'/mnt/attach/outputs/repo_push')
import a3_backtrans as B
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
b={(r['id'],r['stmt']):r for r in json.load(open('/tmp/ev/before.json'))}
a={(r['id'],r['stmt']):r for r in json.load(open('/tmp/ev/after.json'))}
res={r['id']:r for r in json.load(open('/mnt/user-data/uploads/a8b920d6-fresh30_a3_results.json'))}
# old pipeline gate = "no flags" in the sheet column 4
ws=openpyxl.load_workbook('/mnt/user-data/uploads/a7334d52-fresh30_checked.xlsx')['Statements']
gate={}
for r in ws.iter_rows(min_row=2,values_only=True):
    m=re.match(r"\[(\w+) · S(\d+)\]",str(r[0] or ""))
    if m: gate[(m.group(1),int(m.group(2)))]=str(r[3] or '').startswith('no flags')
keys=sorted(b)
changed={k for k in keys if a[k]['narsese']!=b[k]['narsese']}
valid_after=[k for k in keys if k not in changed]      # the old human mark still describes this translation
def rates(rowsd,keys_,verd):
    yes=[k for k in keys_ if rowsd[k]['human']=='yes']; no=[k for k in keys_ if rowsd[k]['human']=='no']
    acc=[k for k in keys_ if verd(k)]
    fa=[k for k in no if verd(k)]; fr=[k for k in yes if not verd(k)]
    return dict(n=len(keys_),yes=len(yes),no=len(no),accepted=len(acc),FA=len(fa),FR=len(fr),
                FAR=len(fa)/max(len(no),1),FRR=len(fr)/max(len(yes),1),acc_wrong=len(fa)/max(len(acc),1))
def cover(r):
    toks=[w for w in B._toks(r['quote']) if w not in B.FN and w not in B.MODAL_WORDS and w not in B.ROLE_WORDS and w not in B.WEAK and w not in B.QUANT and len(w)>=3]
    if not toks: return 1.0
    ctx=B._ctx(r['recon'])
    return sum(B._matches(w,ctx) for w in toks)/len(toks)
def read(text): 
    return B.readability(text)['readable'] if text.strip() else False
M={}
M['n']=len(keys)
M['syntax']={'with_narsese_before':sum(bool(b[k]['narsese']) for k in keys),'ona_ok_before':sum(bool(b[k]['ona_ok']) for k in keys if b[k]['narsese']),
             'with_narsese_after':sum(bool(a[k]['narsese']) for k in keys),'ona_ok_after':sum(bool(a[k]['ona_ok']) for k in keys if a[k]['narsese'])}
oldread={(rid,i):res[rid]['english'][i] for rid in res for i in range(len(res[rid]['statements']))}
M['readable_before']=sum(read(oldread[k]) for k in keys if k in oldread); M['readable_after']=sum(read(a[k]['recon']) for k in keys if a[k]['narsese'])
M['readable_after_n']=sum(bool(a[k]['narsese']) for k in keys)
M['coverage_stmt']=(M['syntax']['with_narsese_before'],M['syntax']['with_narsese_after'])
cb=[cover(b[k]) for k in keys if b[k]['narsese']]; ca=[cover(a[k]) for k in keys if a[k]['narsese']]
M['wordcov']=(sum(cb)/len(cb),sum(ca)/len(ca))
M['faith']={'human_before_yes':sum(b[k]['human']=='yes' for k in keys),'verifier_pass_before':sum(b[k]['verdict']=='PASS' for k in keys),'verifier_pass_after':sum(a[k]['verdict']=='PASS' for k in keys),
            'after_pass_human_yes_unchanged':sum(a[k]['verdict']=='PASS' and b[k]['human']=='yes' and k not in changed for k in keys),
            'after_pass_changed_need_remark':sum(a[k]['verdict']=='PASS' and k in changed for k in keys),
            'after_pass_human_no_unchanged':sum(a[k]['verdict']=='PASS' and b[k]['human']=='no' and k not in changed for k in keys)}
M['rates_before_all']=rates(b,keys,lambda k:b[k]['verdict']=='PASS')
M['rates_before_valid']=rates(b,valid_after,lambda k:b[k]['verdict']=='PASS')
M['rates_after_valid']=rates(b,valid_after,lambda k:a[k]['verdict']=='PASS')
M['rates_oldgate_all']=rates(b,keys,lambda k:gate.get(k,False))
json.dump(M,open('/tmp/ev/metrics.json','w'),indent=1)
print(json.dumps(M,indent=1))
# ---------------- remaining errors after steps 1-2
step={'time_anchor_lost':'3 (time anchor)','number_time_lost':'3 (time anchor)','assumed_fact':'4 (label assumptions)','added_condition':'5 (condition leakage)','not_translated':'6 (fact statements)'}
rem=collections.defaultdict(list); only36=0; failing=[k for k in keys if a[k]['verdict']!='PASS']
for k in failing:
    kinds={i[0] for i in a[k]['issues']}
    for t in kinds: rem[t].append(k)
    if kinds and all(t in step for t in kinds): only36+=1
print('failing after',len(failing),'rows whose ONLY issues are steps 3-6:',only36)
for t,v in sorted(rem.items(),key=lambda x:-len(x[1])): print(t,len(v),step.get(t,'(not in steps 3-6)'))
json.dump({'only36':only36,'failing':len(failing),'rem':{t:[f'{x[0]} S{x[1]}' for x in v] for t,v in rem.items()}},open('/tmp/ev/remaining.json','w'),indent=1)
# ---------------- workbook
F=Font(name='Arial',size=10); H=Font(name='Arial',size=10,bold=True,color='FFFFFF'); HD=PatternFill('solid',fgColor='305496'); Y=PatternFill('solid',fgColor='FFF2CC')
wrap=Alignment(wrap_text=True,vertical='top')
ILL=re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')
cl=lambda v: ILL.sub('',v) if isinstance(v,str) else v
class _W:
    pass
wb=Workbook(); w1=wb.active; w1.title='Modified translations'
w1.append(['Statement','1. Original contract text','2. OLD Narsese','3. NEW Narsese','4. OLD English (rebuilt from old Narsese only)','5. NEW English (rebuilt from new Narsese only)','6. Validation of NEW (both directions)','7. Your OLD mark (unchanged)','8. YOUR CHECK of the NEW translation: meaning kept? Yes / No','9. YOUR CHECK: is the NEW English readable? Yes / No'])
for k in sorted(changed):
    x,y=b[k],a[k]
    iss='; '.join(f"{t}: {d}" for t,d in y['issues']) or 'no issues found'
    w1.append([cl(v) for v in [f"{k[0]} S{k[1]}",x['quote'],'\n'.join(x['narsese']),'\n'.join(y['narsese']),x['recon'],y['recon'],f"{y['verdict']} (old: {x['verdict']}). {iss}",x['human'].capitalize(),None,None]])
w2=wb.create_sheet('All 90 rows')
w2.append(['Statement','Contract text','Narsese (current code)','English rebuilt from that Narsese only','Verdict before','Verdict after','Issues after','Your mark (applies to OLD translation)','Changed by steps 1-2?'])
for k in keys:
    y=a[k]; w2.append([cl(v) for v in [f"{k[0]} S{k[1]}",y['quote'],'\n'.join(y['narsese']),y['recon'],b[k]['verdict'],y['verdict'],'; '.join(f"{t}: {d}" for t,d in y['issues']),y['human'].capitalize(),'yes' if k in changed else 'no']])
w3=wb.create_sheet('Remaining errors')
w3.append(['Issue','Rows','Belongs to','Rows (statement ids)'])
for t,v in sorted(rem.items(),key=lambda x:-len(x[1])): w3.append([t,len(v),step.get(t,'not covered by steps 3-6: needs its own fix'),', '.join(f'{x[0]} S{x[1]}' for x in v)])
for w in (w1,w2,w3):
    for c in w[1]: c.font=H; c.fill=HD; c.alignment=wrap
    for row in w.iter_rows(min_row=2):
        for c in row: c.font=F; c.alignment=wrap
    w.freeze_panes='A2'
for col,wd in zip('ABCDEFGHIJ',(14,52,52,52,46,46,50,14,22,22)): w1.column_dimensions[col].width=wd
for col,wd in zip('ABCDEFGHI',(14,52,52,52,13,13,52,16,14)): w2.column_dimensions[col].width=wd
for col,wd in zip('ABCD',(24,8,40,90)): w3.column_dimensions[col].width=wd
for row in w1.iter_rows(min_row=2):
    for c in row[8:10]: c.fill=Y
wb.save('/mnt/attach/outputs/translation_before_after.xlsx'); print('saved')
