"""Regression test for V52 patching admin HTML independent of account handler text.
Run locally with: python3 test52_installer.py /path/to/installed/admin.py
"""
import ast, runpy, sys
from pathlib import Path
r=runpy.run_path(str(Path(__file__).with_name('dashboard52.py')))
original=Path(sys.argv[1]).read_text()
# Account handling has differed across installations. Simulate it being reformatted,
# and a second match appearing in an unrelated HTML3 transformation.
anchor=" if(action==='account'){"
variants=[original,original.replace(anchor," if (action === 'account') {",1),
          original+"\nextra_test="+repr(anchor)+"\n"]
for i,s in enumerate(variants):
    patched=r['build']('admin.py',s.encode()).decode()
    ast.parse(patched)
    assert "evn52show(d.evn52,extra.op)" in patched
    assert "spec_from_file_location('nvt_evn52_local'" in patched
    assert "if(action==='evn52')el('evn52pw').value='';" in patched
    nodes=[n for n in ast.parse(patched).body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='HTML' for x in n.targets)]
    html=nodes[0].value.value
    assert html.count('evn52show(d.evn52,extra.op)')==1
    assert html.index('evn52show(d.evn52,extra.op)')>html.index('var d=await r.json()')
    assert html.count('id="evn52user"')==1
    print('Admin variant', i+1, 'passed')
print('Regression tests passed')
