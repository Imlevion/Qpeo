"""Scalable local scope, empty project creation, no call-count quota, isolation."""
import contextlib,io,json,os,runpy,tempfile
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    os.environ['HOME']=tmp
    m=runpy.run_path('qpeo-universal.py');base=Path(tmp)
    root=base/'large';root.mkdir()
    for i in range(24):(root/f'part{i:02}.txt').write_text('piece\n'+'x'*100000)
    other=base/'other';other.mkdir();(other/'keep.txt').write_text('do not touch')
    share=m['chat_share'](root)
    assert len(share)==24 and sum((root/p).stat().st_size for p in share)>2*1024**2
    staging=base/'stage_large';staging.mkdir()
    project=m['RemoteProject'](m['Engine'](root,m['BASE']),share,staging,True)
    def call(p,name,**args):return p.run({'ops':[{'tool':name,'args':args}]})
    def deny(fn):
        try:fn()
        except m['Fail']:return
        raise AssertionError('Expected refusal')
    with contextlib.redirect_stdout(io.StringIO()):
        pages=[];offset=0
        while True:
            row=call(project,'tree',limit=5,offset=offset)['results'][0]['result'];pages.extend(row['paths'])
            if not row['more']:break
            offset=row['next_offset']
        assert len(set(pages))==24
        for i in range(25):assert call(project,'read',path='part00.txt',query='piece')['results'][0]['result']['text']
        assert project.session.calls>20
        row=call(project,'read',path='part00.txt',start=2)['results'][0]['result']
        assert row['next_column']>1
        following=call(project,'read',path='part00.txt',start=row['next_line'],column=row['next_column'])['results'][0]['result']
        assert following['text'] and following['next_column']>row['next_column']
        deny(lambda:call(project,'write',path='part00.txt',text='overwrite'))
        deny(lambda:call(project,'write',path='../other/keep.txt',text='bad'))
        deny(lambda:call(project,'write',path='.env',text='bad'))
        project.session.stop();deny(lambda:call(project,'write',path='new.txt',text='bad'))
        blank=base/'blank';blank.mkdir();stage=base/'stage_blank';stage.mkdir()
        assert m['chat_share'](blank)==[]
        fresh=m['RemoteProject'](m['Engine'](blank,m['BASE']),[],stage,True)
        result=call(fresh,'write',path='src/main.py',text='print("hello")\n')
        assert result['results'][0]['result']['verified'] and not (blank/'src').exists()
        assert fresh.apply(fresh.changed())['verified'] and (blank/'src/main.py').exists()
        assert (other/'keep.txt').read_text()=='do not touch'
        assert not (blank/'.git').exists()
    print(json.dumps({'large_project':'PASS','files':24,'source_mib':2.29,'calls':project.session.calls,'empty_folder_creation':True,'private_and_cross_project_blocked':True,'model_turns':0}))
