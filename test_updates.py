import sqlite3
import tempfile
import tarfile
import unittest
from pathlib import Path
import os
import update_tx3
import storage_check

class UpdateTests(unittest.TestCase):
    def test_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            app=root/'app'
            state=root/'data'
            units=root/'units'
            for p in (app,state,units):
                p.mkdir()
            for name in ['nvt.json','lan.py','admin.py','admin.auth','scenes.json']:
                (app/name).write_text(name)
            (state/'login-demo.json').write_text('session')
            (state/'members.json').write_text('users')
            (units/'nvt.service').write_text('nvt')
            db=sqlite3.connect(state/'history.db')
            db.execute('create table solar(t,w)')
            db.execute('insert into solar values(1,2)')
            db.commit()
            try:
                archive=update_tx3.snapshot(root/'backup',app,state,units)
            finally:
                db.close()
            self.assertEqual(archive.stat().st_mode & 0o777,0o600)
            with tarfile.open(archive) as tar:
                self.assertNotIn('var/lib/private/nvt/login-demo.json',tar.getnames())
                self.assertIn('etc/systemd/system/nvt.service',tar.getnames())
                self.assertEqual(tar.extractfile('var/lib/private/nvt/members.json').read(),b'users')
                restored=root/'restored'
                restored.write_bytes(tar.extractfile('var/lib/private/nvt/history.db').read())
            db=sqlite3.connect(restored)
            self.assertEqual(db.execute('select * from solar').fetchall(),[(1,2)])
            db.close()

    def test_read_only(self):
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/'fixture'
            with file.open('wb') as f:
                f.truncate(128<<20)
            with file.open('rb') as f:
                for b in [4096,1<<20]:
                    rate,_,_=storage_check.measure(f.fileno(),128<<20,b,10,b==4096)
                    self.assertGreater(rate,0)
