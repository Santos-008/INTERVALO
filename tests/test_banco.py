import unittest,tempfile,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import banco_radius as b
class Banco(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=b.BANCO
        b.BANCO=Path(self.tmp.name)/'teste.db'; b.inicializar()
    def tearDown(self):
        b.BANCO=self.old; self.tmp.cleanup()
    def test_saldo(self):
        self.assertEqual(b.saldo_disponivel('pessoa.a'),5400)
    def test_inativo(self):
        with b.conectar() as c: c.execute('INSERT INTO funcionarios VALUES (?,?,?,?,?,?)',('1','Exemplo','TI','pessoa.a',0,0))
        self.assertEqual(b.autorizar_conexao('pessoa.a','02:00:00:00:00:01')[0],0)
    def test_reserva(self):
        self.assertGreater(b.autorizar_conexao('pessoa.a','02:00:00:00:00:01')[0],0)
        self.assertEqual(b.autorizar_conexao('pessoa.a','02:00:00:00:00:02')[0],0)
if __name__=='__main__': unittest.main()
