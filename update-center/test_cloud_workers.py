import base64
import contextlib
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
import center as c
cf=c.cf

OLD='10000000-0000-4000-8000-000000000001'
NEW='10000000-0000-4000-8000-000000000002'
OTHER='10000000-0000-4000-8000-000000000003'
D1='20000000-0000-4000-8000-000000000001'
D2='20000000-0000-4000-8000-000000000002'
D3='20000000-0000-4000-8000-000000000003'
SRC=b'export default {fetch(){return new Response("new")}}'
PREV=b'export default {fetch(){return new Response("old")}}'
CFG={'schema':1,'account':'a'*32,'token':'fixture-token-never-real-00001','targets':{'bms':'bms.example.workers.dev'}}
REL={'version':'0.5.20','commit':'b'*40,'installer':'update_tx3.sh','notes':'test','worker':'bms_app_worker.js'}

def obj(vid=OLD,raw=PREV):
    return {'id':vid,'main_module':'worker.js','compatibility_date':'2026-01-01','compatibility_flags':[],
            'bindings':[{'name':'APP','type':'vpc_service','service_id':'vpc-fixture'},
                        {'name':'EDGE','type':'secret_text'},{'name':'EXTRA','type':'plain_text','text':'fixture-private-value'}],
            'modules':[{'name':'worker.js','content_type':'application/javascript+module',
                        'content_base64':base64.b64encode(raw).decode()}]}
def dep(vid=OLD,did=D1):
    return {'deployments':[{'id':did,'versions':[{'percentage':100,'version_id':vid}]}]}

class SimCloud(cf.Cloud):
    def __init__(self):
        super().__init__(CFG,'bms');self.versions_db={OLD:obj()};self.active=dep();self.posts=[]
    def request(self,method,path,data=None):
        if method=='GET':
            if path==self.deployments:return copy.deepcopy(self.active)
            if path.startswith(self.versions+'/'):
                return copy.deepcopy(self.versions_db[path.split('/')[-1].split('?')[0]])
        if method=='POST':
            self.posts.append((path,copy.deepcopy(data)))
            if path==self.versions+'?deploy=false':
                v=copy.deepcopy(self.versions_db[OLD]);v['id']=NEW;v['modules']=data['modules']
                self.versions_db[NEW]=v;return {'id':NEW}
            if path==self.deployments:
                did=D2 if self.active['deployments'][0]['id']==D1 else D3
                self.active=dep(data['versions'][0]['version_id'],did);return {'id':did}
        raise AssertionError((method,path))

class CloudTests(unittest.TestCase):
    def test_exact_release_filename(self):
        self.assertEqual(c.validate_release('bms',REL)['worker'],'bms_app_worker.js')
        with self.assertRaises(c.Error):c.validate_release('bms',dict(REL,worker='nvt_worker.js'))
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/REL['worker'];f.write_bytes(SRC)
            self.assertEqual(cf.read_source('bms',Path(td)),SRC)
            with self.assertRaises(cf.CloudError):cf.read_source('remote',Path(td))

    def test_plan_only_reads_and_prepare_preserves_all_bindings(self):
        a=SimCloud();p=a.plan(SRC)
        self.assertTrue(p['needs']);self.assertFalse(a.posts)
        vid=a.prepare(p,SRC,REL)
        self.assertEqual(vid,NEW)
        self.assertEqual(a.current()['version'],OLD)
        path,body=a.posts[0]
        self.assertTrue(path.endswith('?deploy=false'))
        self.assertEqual(body['bindings'],[{'name':n,'type':'inherit','version_id':OLD} for n in ('APP','EDGE','EXTRA')])
        wire=json.dumps(body)
        self.assertNotIn(CFG['token'],wire);self.assertNotIn('fixture-private-value',wire)
        self.assertEqual(body['compatibility_date'],'2026-01-01')
        out=a.deploy(p['before'],vid,p['desired'],p['before']['config'])
        self.assertEqual(out['deployment'],D2);self.assertEqual(out['sha256'],cf.sha(SRC))
        restored=a.recover(p['before'],True,NEW,p['desired'])
        self.assertEqual(restored['version'],OLD);self.assertEqual(restored['deployment'],D3)

    def test_same_code_never_uploads(self):
        a=SimCloud();p=a.plan(PREV)
        self.assertFalse(p['needs']);self.assertEqual(a.prepare(p,PREV,REL),OLD);self.assertFalse(a.posts)

    def test_no_deployment_when_binding_missing_or_changed(self):
        a=SimCloud();p=a.plan(SRC)
        request=a.request
        def wrong(method,path,data=None):
            result=request(method,path,data)
            if method=='POST' and path.endswith('?deploy=false'):a.versions_db[NEW]['bindings'][0]['service_id']='other'
            return result
        with patch.object(a,'request',side_effect=wrong),self.assertRaises(cf.CloudError):a.prepare(p,SRC,REL)
        self.assertEqual(a.current()['version'],OLD);self.assertEqual(len(a.posts),1)
        a.versions_db[OLD]['bindings'].pop(1)
        with self.assertRaises(cf.CloudError):a.plan(SRC)

    def test_live_drift_and_split_deployment_fail_closed(self):
        a=SimCloud();p=a.plan(SRC);a.active=dep(OLD,D2)
        with self.assertRaises(cf.CloudError):a.prepare(p,SRC,REL)
        self.assertFalse(a.posts)
        a.active={'deployments':[{'id':D2,'versions':[{'percentage':50,'version_id':OLD},{'percentage':50,'version_id':NEW}]}]}
        with self.assertRaises(cf.CloudError):a.plan(SRC)

    def test_no_rollback_over_unrelated_version(self):
        a=SimCloud();p=a.plan(SRC);a.versions_db[OTHER]=obj(OTHER,SRC);a.active=dep(OTHER,D2)
        with self.assertRaises(cf.CloudError):a.recover(p['before'],True,NEW,p['desired'])
        self.assertFalse(a.posts)

    def test_wrong_host_or_duplicate_mapping(self):
        for url in ('http://bms.example.workers.dev','https://bms.example.org','https://u:p@bms.example.workers.dev','https://bms.example.workers.dev/?token=x'):
            with self.subTest(url=url),self.assertRaises(cf.CloudError):cf.config_from_hub(CFG['account'],CFG['token'],{'bms':url})
        with self.assertRaises(cf.CloudError):cf.config_from_hub(CFG['account'],CFG['token'],{'bms':'https://bms.example.workers.dev','admin':'https://bms.example.workers.dev'})

    def test_reject_assets_and_multiple_modules(self):
        v=obj();v['assets']={'config':{}}
        with self.assertRaises(cf.CloudError):cf.inspect_version('bms',v)
        v=obj();v['modules'].append(dict(v['modules'][0],name='other.js'))
        with self.assertRaises(cf.CloudError):cf.inspect_version('bms',v)

    def test_config_required_for_existing_cloud_component(self):
        with patch.object(c,'cloud_config',return_value=None),patch.object(c,'cloud_expected',return_value=True):
            with self.assertRaises(c.Error):c.cloud_client('bms')
        with patch.object(c,'cloud_config',return_value=None),patch.object(c,'cloud_expected',return_value=False):
            self.assertIsNone(c.cloud_client('home'))

class CombinedTests(unittest.TestCase):
    @contextlib.contextmanager
    def case(self,local_same=False,cloud_probe_error=False,local_error=False):
        with tempfile.TemporaryDirectory() as td,contextlib.ExitStack() as st:
            folder=Path(td);st.enter_context(patch.object(c,'DATA',folder));w=c.Worker()
            a=SimCloud();p=a.plan(SRC);events=[];w.state['job']={'events':[]}
            w.state['candidates']['bms']=dict(REL,baseline={'x':'old'},cloud=p,local_current=local_same,result='available')
            src=folder/'src';src.mkdir();(src/REL['worker']).write_bytes(SRC)
            st.enter_context(patch.object(c,'stage',side_effect=lambda *args:contextlib.nullcontext(src)))
            st.enter_context(patch.object(c,'preflight'));st.enter_context(patch.object(c,'fingerprint',return_value={'x':'old'}))
            st.enter_context(patch.object(c,'code_equal',side_effect=[local_same,True] if not local_same else [True]))
            install=st.enter_context(patch.object(c,'install_release',side_effect=RuntimeError('fixture failure') if local_error else lambda *args:events.append('local')))
            st.enter_context(patch.object(c,'health'));st.enter_context(patch.object(c,'identity',return_value=('0.5.20','identity')))
            st.enter_context(patch.object(c,'snapshot',side_effect=lambda key,folder:folder.mkdir(parents=True)))
            restore=st.enter_context(patch.object(c,'restore_local',side_effect=lambda *args:events.append('restore')))
            st.enter_context(patch.object(c,'cloud_client',return_value=a))
            st.enter_context(patch.object(a,'probe',side_effect=cf.CloudError('fixture probe failed') if cloud_probe_error else None))
            orig=a.deploy
            st.enter_context(patch.object(a,'deploy',side_effect=lambda *args:(events.append('deploy'),orig(*args))[1]))
            yield w,a,install,restore,events

    def test_combined_order_and_worker_only(self):
        for same in (False,True):
            with self.subTest(local_same=same),self.case(local_same=same) as (w,a,install,restore,events):
                w.apply('bms','test',None)
                self.assertEqual(events,['deploy'] if same else ['local','deploy'])
                self.assertEqual(install.call_count,0 if same else 1)
                self.assertEqual(w.state['rollback']['bms']['cloud']['after']['version'],NEW)
                self.assertEqual(w.state['candidates']['bms']['result'],'current')
                self.assertFalse(w.state['candidates']['bms']['cloud']['needs'])

    def test_local_failure_does_not_deploy(self):
        with self.case(local_error=True) as (w,a,install,restore,events):
            with self.assertRaises(c.Error):w.apply('bms','test',None)
            self.assertEqual(a.current()['version'],OLD)
            self.assertNotIn('deploy',events);restore.assert_called_once()

    def test_probe_failure_restores_both(self):
        with self.case(cloud_probe_error=True) as (w,a,install,restore,events):
            with self.assertRaises(c.Error):w.apply('bms','test',None)
            self.assertEqual(a.current()['version'],OLD);restore.assert_called_once()
            self.assertEqual(events,['local','deploy','deploy','restore'])
            self.assertFalse(w.state['blocked'])

if __name__=='__main__':unittest.main()
