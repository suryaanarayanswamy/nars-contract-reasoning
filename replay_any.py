import json, sys, os, copy
sys.path[:0] = [sys.argv[2] if len(sys.argv) > 2 else '/mnt/attach/outputs/repo_push']
os.environ['ONA_PATH'] = '/home/claude/w/ONA_big'
import a3_core as K, a3_pieces as PC
import glob
EVID={}
for f in glob.glob('/mnt/attach/outputs/repo_push/*.json'):
    try:
        for x in json.load(open(f)):
            if isinstance(x,dict) and 'evidence' in x and 'id' in x: EVID.setdefault(x['id'],x['evidence'])
    except Exception: pass
if os.environ.get('A3_STRICT'): _strict=True
else: _strict=False
d = json.load(open(sys.argv[1])); ch = []; ok = 0; old = 0
for r in d:
    hyp = r['hypothesis_logic']; new = []
    for s in r['statements']:
        v = K.validate_statement(copy.deepcopy(s)); new.append(v[0] if v and v[0] else s)
    new, _ = K.drop_carveout_echo(new)
    if hasattr(K,'condition_context_check') and r['id'] in EVID: new,_cf = K.condition_context_check(new, EVID[r['id']])
    rel = {a['text']: (a['relation'], a['why']) for a in r['alignment']}
    un = K.flatten(new)
    for u in un: u['relation'], u['why'] = rel.get(u['desc'], ('unrelated', ''))
    un, links = K.link_carveouts(un); base, extra = K.compile_units(un, hyp)
    try: lab = PC.run_pieces(new, un, links, base, [] if _strict else extra, r['query'], hyp, K.AX_LINES + [(l, None) for l in hyp.get('defs', [])], claim_text=r['hypothesis'])['label']
    except Exception as e: lab = 'ERR ' + str(e)[:40]
    if os.environ.get('A3_SCOPE') == '1' and lab == 'NotMentioned':
        import a3_scope as SC
        sc = SC.marking_label([s.get('quote') for s in new], r['hypothesis'])
        if sc: lab = sc[0]
    o = r.get('pieces_label') or r['predicted_label']
    old += o == r['correct_label']; ok += lab == r['correct_label']
    if lab != o: ch.append((r['id'], o, lab, r['correct_label']))
print(os.path.basename(sys.argv[1]), 'old', old, 'new', ok, '/', len(d)); 
for c in ch: print('  ', c)
