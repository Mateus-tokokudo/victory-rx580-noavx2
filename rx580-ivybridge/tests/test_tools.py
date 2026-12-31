#!/usr/bin/env python3
"""Testes das ferramentas rx580-ivybridge (rodar: python3 -m unittest discover -s rx580-ivybridge/tests)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import migrate_settings as mig  # noqa: E402
import preflight  # noqa: E402
import verify_hashes as vh  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class TestMigrate(unittest.TestCase):
    def test_parse_ini_ignora_comentarios(self):
        ini = mig.parse_ini("; comentario\nlod_scale = 0.25\n# outro\nupscaler_mode = 0.4\n")
        self.assertEqual(ini, {"lod_scale": "0.25", "upscaler_mode": "0.4"})

    def test_parse_cmd(self):
        cmd = mig.parse_cmd('set "LARP_RESOLUTION=1920x1080"\nset LARP_SKIP_INTRO=1\n')
        self.assertEqual(cmd["LARP_RESOLUTION"], "1920x1080")
        self.assertEqual(cmd["LARP_SKIP_INTRO"], "1")

    def test_nearest_output(self):
        self.assertEqual(mig.nearest_output("1920x1080"), ("1920x1080", None))
        out, warn = mig.nearest_output("1600x900")
        self.assertEqual(out, "1280x720")
        self.assertIsNotNone(warn)

    def test_convert_escala_agressiva_vira_720p_sem_render_scale(self):
        profile = mig.convert(
            {"upscaler_mode": "0.4", "lod_scale": "0.25"},
            {"LARP_RESOLUTION": "1920x1080", "LARP_UPSCALER_SCALE": "0.33",
             "LARP_SKIP_INTRO": "1", "LARP_AMBIENT": "0.8",
             "LARP_PIPELINE_WORKERS": "10",
             "LARP_LEAVE_OUT": "731a39171b568298,0689ff63c4110813"},
            {"self": "0.8"},
        )
        env = profile["victory_env"]
        self.assertEqual(env["OUTPUT"], "1280x720")
        self.assertNotIn("RENDER_SCALE", env)
        self.assertEqual(env["SKIP_MOVIES"], "1")
        self.assertEqual(env["AMBIENT"], "0.8")
        self.assertEqual(env["PIPELINE_WORKERS"], "10")
        self.assertNotIn("SKIP_PIPELINES", env)  # hashes só com flag explícita
        self.assertIn("lod_scale", profile["unmapped_pascal_keys"])

    def test_convert_com_hashes_a_pedido(self):
        profile = mig.convert({}, {"LARP_LEAVE_OUT": "731a39171b568298,lixo"}, {},
                              include_skip_hashes=True)
        self.assertEqual(profile["victory_env"]["SKIP_PIPELINES"], "731a39171b568298")

    def test_arquivos_reais_do_pascal(self):
        cfg = ROOT / "config"
        ini = mig.parse_ini((cfg / "pascalvodka-settings.ini.example").read_text())
        cmd = mig.parse_cmd((cfg / "pascalvodka-run_pv.cmd.example").read_text())
        amb = mig.parse_ini((cfg / "pascalvodka-ambient-live.txt.example").read_text())
        profile = mig.convert(ini, cmd, amb)
        self.assertEqual(profile["victory_env"]["OUTPUT"], "1280x720")
        self.assertGreater(len(profile["unmapped_pascal_keys"]), 50)


class TestVerifyHashes(unittest.TestCase):
    def test_roundtrip_e_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "victory.exe").write_bytes(b"fake-exe")
            manifest = vh.create_manifest([root / "victory.exe"])
            self.assertTrue(vh.verify(manifest, root))
            (root / "victory.exe").write_bytes(b"outro")
            self.assertFalse(vh.verify(manifest, root))
            (root / "victory.exe").unlink()
            self.assertFalse(vh.verify(manifest, root))


class TestPreflightProfile(unittest.TestCase):
    def test_perfil_padrao_valido(self):
        profile = json.loads((ROOT / "profiles" / "rx580-2048sp-ivybridge.json").read_text())
        self.assertEqual(preflight.check_profile(profile), [])
        for group in profile["skip_groups"]:
            self.assertTrue((ROOT.parent / "rx580" / "skip" / f"skip_{group}.txt").is_file(),
                            f"grupo de skip inexistente: {group}")

    def test_perfis_acontese_sem_water_e_fg(self):
        for nome, fg in [("rx580-2048sp-ivybridge.json", 2),
                         ("rx580-2048sp-ivybridge-seco.json", 0)]:
            profile = json.loads((ROOT / "profiles" / nome).read_text())
            self.assertEqual(preflight.check_profile(profile), [], nome)
            self.assertNotIn("water", profile["skip_groups"], nome)
            self.assertEqual(profile["launcher"]["fg"], fg, nome)
            self.assertEqual(profile["launcher"]["output"], "1280x720", nome)

    def test_perfil_convertido_valido(self):
        profile = json.loads((ROOT / "profiles" / "convertido-do-pascalvodka.json").read_text())
        self.assertEqual(preflight.check_profile(profile), [])

    def test_perfil_invalido(self):
        problems = preflight.check_profile(
            {"victory_env": {"OUTPUT": "800x600", "RENDER_SCALE": "0.33", "UPSCALER": "9"}})
        self.assertEqual(len(problems), 3)


class TestPreflightD3D12Core(unittest.TestCase):
    def test_detecta_exe_no_layout_do_pacote(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "victory.exe").write_bytes(b"fake")
            script_dir = root / "rx580-ivybridge" / "tools"
            script_dir.mkdir(parents=True)
            found = preflight.find_victory_exe(script_dir=script_dir, cwd=root / "vazio")
            self.assertEqual(found, root / "victory.exe")

    def test_dll_ausente_e_falha_com_mensagem_clara(self):
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td) / "victory.exe"
            exe.write_bytes(b"fake")
            level, msg = preflight.check_d3d12core(exe)
            self.assertEqual(level, "FALHA")
            self.assertIn("D3D12Core.dll NÃO encontrada", msg)
            self.assertIn("0x887E0003", msg)

    def test_dll_presente_ok_e_override(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "victory.exe"
            exe.write_bytes(b"fake")
            dll = root / "D3D12" / "D3D12Core.dll"
            dll.parent.mkdir()
            dll.write_bytes(b"fake-dll")
            self.assertEqual(preflight.check_d3d12core(exe)[0], "OK")
            solta = root / "solta.dll"
            solta.write_bytes(b"x")
            self.assertEqual(preflight.check_d3d12core(None, explicit=solta)[0], "OK")

    def test_sem_exe_avisa_sem_falhar(self):
        level, msg = preflight.check_d3d12core(None)
        self.assertEqual(level, "AVISO")
        self.assertIn("--exe", msg)

if __name__ == "__main__":
    unittest.main()
