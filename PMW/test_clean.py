"""Run against a disposable copy, never the workstation database."""
import json
import os
from pathlib import Path
import runpy
import secrets
import shutil
import tempfile
import unittest


class StartupTest(unittest.TestCase):
    def test_empty_and_first_run(self):
        source = Path(__file__).resolve().with_name('server.py')
        previous = Path.cwd()
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / 'server.py'
            shutil.copyfile(source, script)
            try:
                app = runpy.run_path(str(script))
                db, api = app['db'], app['api']
                try:
                    self.assertEqual(json.loads(db.execute('SELECT content FROM state').fetchone()[0]),
                                     dict(projects={}, requests=[], events=[]))
                    for table in ('users', 'files'):
                        self.assertEqual(db.execute('SELECT count(*) FROM ' + table).fetchone()[0], 0)
                    user = dict(login=secrets.token_hex(6), pw=secrets.token_hex(16))
                    code = secrets.token_hex(3).upper()
                    setup = dict(action='setup', name=user['login'], pr=code, co=code, **user)
                    api(setup, None)
                    with self.assertRaises(ValueError):
                        api(setup, None)
                    session = api(dict(action='login', **user), None)['token']
                    records = api(dict(action='read'), session)
                    self.assertEqual(records['projects'], {code: dict(people={}, flows={}, rev={})})
                    self.assertEqual(len(records['users']), 1)
                finally:
                    db.close()
            finally:
                os.chdir(previous)


if __name__ == '__main__':
    unittest.main()
