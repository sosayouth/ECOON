"""Synthetic backup/restore regression without including live institution data."""
import json,tempfile,unittest,zipfile
from pathlib import Path
from auth_local import open_db,create_account,verify
from backup_local import backup,restore,verify_db

class BackupTest(unittest.TestCase):
    def test_restore_integrity_and_existing_target(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/'source';source.mkdir()
            for name in ('data.json','analytics_v05.json','weather_reanalysis.json'):
                (source/name).write_text(json.dumps({'synthetic':True,'name':name}))
            db=source/'test.sqlite';c=open_db(db)
            create_account(c,'testbackup','synthetic backup password','Test','viewer')
            c.close()
            archive=backup(db,root/'archives',source_dir=source)
            dst=restore(archive,root/'restore');verify_db(dst/'ecoon.sqlite')
            c=open_db(dst/'ecoon.sqlite');self.assertIsNotNone(verify(c,'testbackup','synthetic backup password'));c.close()
            for name in ('data.json','analytics_v05.json','weather_reanalysis.json'):
                self.assertEqual((source/name).read_bytes(),(dst/name).read_bytes())
            with self.assertRaises(ValueError):restore(archive,dst)
            corrupted=root/'corrupted.zip'
            with zipfile.ZipFile(archive) as a,zipfile.ZipFile(corrupted,'w') as b:
                for name in a.namelist():b.writestr(name,a.read(name)+(b'corrupt' if name=='data.json' else b''))
            with self.assertRaises(ValueError):restore(corrupted,root/'bad')
            self.assertFalse((root/'bad').exists())
if __name__=='__main__':unittest.main(verbosity=2)
