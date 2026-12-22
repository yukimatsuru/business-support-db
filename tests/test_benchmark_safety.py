"""Проверка запретов, защищающих рабочую базу от тестового запуска."""
import importlib.util,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
spec=importlib.util.spec_from_file_location('benchmark_restart',Path(__file__).resolve().parents[1]/'python/benchmark_restart.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.cluster=self.root/'benchmark-cluster-credit';self.cluster.mkdir()
        (self.cluster/'PG_VERSION').write_text('16')
        (self.cluster/module.MARKER).write_text('credit')
    def test_unmarked_cluster_rejected(self):
        (self.cluster/module.MARKER).unlink()
        with self.assertRaisesRegex(ValueError,'отметки'):module.validate_cluster(self.cluster,'credit')
    def test_wrong_project_rejected(self):
        with self.assertRaisesRegex(ValueError,'отметки'):module.validate_cluster(self.cluster,'support')
    def test_incompatible_version_rejected(self):
        (self.cluster/'PG_VERSION').write_text('15')
        with self.assertRaisesRegex(ValueError,'PostgreSQL 16'):module.validate_cluster(self.cluster,'credit')
    def test_running_cluster_never_stopped(self):
        binary=self.root/'bin';binary.mkdir();(binary/'pg_ctl.exe').touch()
        a=SimpleNamespace(pgdata=self.cluster,project='credit',pg_bin=binary,output=self.root/'out',port=55458,database='credit_lab')
        lab=module.Lab(a);(self.cluster/'postmaster.pid').write_text('12345')
        calls=[];lab.ctl_run=lambda *args:calls.append(args)
        with self.assertRaisesRegex(RuntimeError,'уже запущен'):lab.start()
        lab.stop();self.assertEqual(calls,[])

if __name__=='__main__':unittest.main()
