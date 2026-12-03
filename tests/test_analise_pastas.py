import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from analise_pastas import analisar, observacao, redirecionado


class AnalisePastasTests(unittest.TestCase):
    def test_exclui_windows_e_dependencias_sem_inflar_totais(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for relative in ["Windows/sistema", "projeto/node_modules/lib", "projeto/vendor/lib",
                             "projeto/.venv/lib", "projeto/src/codigo"]:
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"123")
            with patch.dict(os.environ, {"WINDIR": str(root / "Windows")}):
                report = analisar(temp)
            self.assertEqual(report["ignored"], 4)
            self.assertEqual(report["rows"][0]["size"], 3)
            self.assertEqual(report["rows"][0]["files"], 1)
            self.assertFalse(any(Path(r["path"]).name in {"Windows", "node_modules", "vendor", ".venv"}
                                 for r in report["rows"]))

    def test_totais_incluem_ocultos_git_caches_e_arquivos_diretos(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for relative, size in [("direto.bin", 7), (".git/objects/a", 11),
                                   ("npm-cache/item", 13), ("pasta/sub/item", 17)]:
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"a" * size)
            (root / "vazia").mkdir()
            report = analisar(temp)
            rows = {Path(r["path"]).relative_to(root).as_posix(): r for r in report["rows"]}
            self.assertEqual(rows["."]["size"], 48)
            self.assertEqual(rows["."]["files"], 4)
            self.assertEqual(rows["."]["direct_size"], 7)
            self.assertEqual(rows["pasta"]["size"], 17)
            self.assertEqual(rows["pasta/sub"]["size"], 17)
            self.assertEqual(rows["vazia"]["size"], 0)
            self.assertFalse(report["canceled"])
            self.assertEqual((root / "direto.bin").read_bytes(), b"a" * 7)

    def test_cancelamento_antes_de_comecar_mantem_raiz_parcial(self):
        with tempfile.TemporaryDirectory() as temp:
            cancel = threading.Event()
            cancel.set()
            report = analisar(temp, cancel)
            self.assertTrue(report["canceled"])
            self.assertEqual(len(report["rows"]), 1)
            self.assertEqual(report["rows"][0]["size"], 0)

    def test_falha_de_acesso_nao_derruba_total_e_marca_ancestrais(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "bloqueada").mkdir()
            (root / "ok").write_bytes(b"123")
            original = os.scandir

            def scandir(path):
                if Path(path).name == "bloqueada":
                    raise PermissionError("Teste")
                return original(path)

            with patch("analise_pastas.os.scandir", side_effect=scandir):
                report = analisar(temp)
            self.assertEqual(report["errors"], 1)
            self.assertEqual(report["rows"][0]["errors"], 1)
            self.assertEqual(report["rows"][0]["size"], 3)

    def test_link_nao_conta_destino_nem_cria_ciclo(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "arquivo").write_bytes(b"123")
            try:
                (root / "ciclo").symlink_to(root, target_is_directory=True)
            except OSError:
                if os.name != "nt":
                    self.skipTest("Criação de symlinks não permitida")
                import _winapi
                _winapi.CreateJunction(str(root), str(root / "ciclo"))
            report = analisar(temp)
            self.assertEqual(report["links"], 1)
            self.assertEqual(report["rows"][0]["size"], 3)
            self.assertEqual(len(report["rows"]), 1)

    def test_distingue_junction_de_placeholder_de_nuvem(self):
        from types import SimpleNamespace
        self.assertTrue(redirecionado(SimpleNamespace(st_reparse_tag=0xA0000003)))
        self.assertFalse(redirecionado(SimpleNamespace(st_reparse_tag=0x9000001A)))

    def test_observacoes_nao_tratam_git_e_temporarios_como_lixo(self):
        self.assertIn("não apagar", observacao(str(Path("projeto") / ".git")))
        self.assertIn("uso atual", observacao(str(Path("AppData") / "Local" / "Temp")))
        self.assertIn("bancos", observacao(str(Path("AppData") / "Local" / "Docker")))


if __name__ == "__main__":
    unittest.main()
