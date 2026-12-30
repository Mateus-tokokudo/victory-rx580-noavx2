#!/usr/bin/env python3
"""Pré-voo para RX 580 (2048SP) + Xeon Ivy Bridge sem AVX2.

Confere, antes de tentar abrir o jogo: perfil válido, RAM, threads, AVX2
presente ou não (e o que isso implica), e existência do executável/pasta do
jogo quando informados. Não executa nenhum binário do jogo nem da camada.

Uso:
    python preflight.py [--profile ../profiles/rx580-2048sp-ivybridge.json]
                        [--exe C:\\...\\victory.exe] [--game-dir D:\\...\\game]
                        [--d3d12core C:\\...\\D3D12\\D3D12Core.dll]

Sem --exe, procura o victory.exe no layout do pacote extraído (raiz, dois
níveis acima deste script), no checkout do fonte (target/release) e na pasta
atual/do jogo. Ao lado dele exige D3D12/D3D12Core.dll (Agility SDK): sem ela
o host não cria device D3D12 e o runtime morre com 0x887E0003.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from pathlib import Path

VALID_OUTPUTS = {"960x540", "1280x720", "1664x936", "1920x1080", "2560x1440", "3840x2160"}


def total_ram_gb() -> float | None:
    try:  # Linux
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) / 1024 / 1024
    except OSError:
        pass
    try:  # Windows
        import ctypes

        class MemoryStatusEx(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        status = MemoryStatusEx()
        status.dwLength = ctypes.sizeof(MemoryStatusEx)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):  # type: ignore[attr-defined]
            return status.ullTotalPhys / 1024**3
    except Exception:
        pass
    return None


def cpu_has_avx2() -> bool | None:
    """True/False quando dá para saber; None = não verificado nesta plataforma."""
    try:  # Linux
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("flags"):
                return " avx2 " in f" {line.split(':', 1)[1]} "
    except OSError:
        pass
    if platform.system() == "Windows":
        try:
            import ctypes

            # PF_AVX2_INSTRUCTIONS_AVAILABLE = 40 (processthreadsapi.h)
            return bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(40))  # type: ignore[attr-defined]
        except Exception:
            return None
    return None


def check_profile(profile: dict) -> list[str]:
    problems = []
    env = profile.get("victory_env", {})
    if env.get("OUTPUT") not in VALID_OUTPUTS:
        problems.append(f"OUTPUT={env.get('OUTPUT')!r} não é um modo válido {sorted(VALID_OUTPUTS)}")
    scale = env.get("RENDER_SCALE")
    if scale is not None:
        try:
            if not 0.5 <= float(scale) <= 1.0:
                problems.append(f"RENDER_SCALE={scale} fora de 0.5..1.0 (o runtime ignora)")
        except ValueError:
            problems.append(f"RENDER_SCALE={scale!r} não é número")
    if env.get("UPSCALER") not in (None, "6", "7"):
        problems.append(f"UPSCALER={env.get('UPSCALER')!r}: esperado 6 (título) ou 7 (FidelityFX)")
    return problems


def find_victory_exe(explicit: Path | None = None, game_dir: Path | None = None,
                     script_dir: Path | None = None, cwd: Path | None = None) -> Path | None:
    """Localiza o victory.exe: argumento, layout do pacote, fonte ou cwd."""
    if explicit is not None:
        return explicit
    script_dir = script_dir or Path(__file__).resolve().parent
    package_root = script_dir.parent.parent  # rx580-ivybridge/tools -> raiz do pacote
    candidates = [
        package_root / "victory.exe",
        package_root / "target" / "x86_64-pc-windows-msvc" / "release" / "victory.exe",
        package_root / "target" / "release" / "victory.exe",
    ]
    if game_dir is not None:
        candidates.append(game_dir / "victory.exe")
    candidates.append((cwd or Path.cwd()) / "victory.exe")
    return next((c for c in candidates if c.is_file()), None)


def check_d3d12core(exe: Path | None, explicit: Path | None = None) -> tuple[str, str]:
    """Confere D3D12/D3D12Core.dll ao lado do victory.exe. Retorna (nível, msg)."""
    dll = explicit or (exe.parent / "D3D12" / "D3D12Core.dll" if exe else None)
    if dll is None:
        return ("AVISO", "D3D12Core.dll não verificada: victory.exe não localizado; "
                          "passe --exe C:\\...\\victory.exe para conferir")
    if dll.is_file():
        return "OK", f"D3D12Core.dll (Agility SDK) encontrada em {dll}"
    return ("FALHA", f"D3D12Core.dll NÃO encontrada em {dll}: ela não vem no pacote; "
                      "coloque a DLL do Agility SDK nessa pasta D3D12 ao lado do "
                      "victory.exe, senão o host não cria device D3D12 e o runtime "
                      "crasha com 0x887E0003 (versão de SDK inválida)")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", type=Path,
                    default=Path(__file__).resolve().parent.parent / "profiles" / "rx580-2048sp-ivybridge.json")
    ap.add_argument("--exe", type=Path, help="victory.exe (build noavx2/Ivy Bridge)")
    ap.add_argument("--game-dir", type=Path, help="pasta com game_scarlett_master.exe")
    ap.add_argument("--d3d12core", type=Path,
                    help="caminho da D3D12Core.dll (padrão: D3D12/ ao lado do victory.exe)")
    args = ap.parse_args(argv)

    failures = 0

    def report(level: str, msg: str) -> None:
        nonlocal failures
        if level == "FALHA":
            failures += 1
        print(f"[{level}] {msg}")

    try:
        profile = json.loads(args.profile.read_text(encoding="utf-8"))
        problems = check_profile(profile)
        if problems:
            for p in problems:
                report("FALHA", f"perfil {args.profile.name}: {p}")
        else:
            report("OK", f"perfil {profile.get('name', args.profile.name)} válido: "
                         f"{json.dumps(profile.get('victory_env', {}), ensure_ascii=False)}")
    except (OSError, json.JSONDecodeError) as exc:
        report("FALHA", f"não consegui ler o perfil {args.profile}: {exc}")

    ram = total_ram_gb()
    if ram is None:
        report("AVISO", "RAM não detectada; o requisito prático é 32 GB (jogo usa 20-23 GB, commit ~32 GB)")
    elif ram >= 31:
        report("OK", f"RAM {ram:.0f} GB (>= 32 GB nominais)")
    elif ram >= 15:
        report("FALHA", f"RAM {ram:.0f} GB: 16 GB não basta segundo o README do victory-rx580; "
                        "pagefile grande em SSD mitiga, não resolve")
    else:
        report("FALHA", f"RAM {ram:.0f} GB: abaixo do mínimo prático (32 GB)")

    threads = os.cpu_count() or 0
    report("OK" if threads >= 8 else "AVISO",
           f"{threads} threads lógicas; o perfil usa VICTORY_CPU_PROFILE=1 para escalar os pools")

    avx2 = cpu_has_avx2()
    if avx2 is True:
        report("OK", "CPU tem AVX2: o victory.exe comum roda; SkipCpuCheck é desnecessário")
    elif avx2 is False:
        report("AVISO", "CPU SEM AVX2 (Ivy Bridge): precisa do build com tradução "
                        "(victory-rx580-noavx2 / unlarp-ivybridge) + SkipCpuCheck. "
                        "Só pular a checagem, sem tradutor, crasha com instrução ilegal")
    else:
        report("AVISO", "AVX2 não verificado nesta plataforma; confirme o modelo do Xeon")

    exe = find_victory_exe(args.exe, game_dir=args.game_dir)
    if exe is not None and exe.is_file():
        report("OK", f"executável encontrado: {exe}")
    elif args.exe:
        report("FALHA", f"executável não encontrado: {args.exe}")
        exe = None
    else:
        report("AVISO", "victory.exe não localizado automaticamente; "
                         "passe --exe C:\\...\\victory.exe para conferir o pacote")
    report(*check_d3d12core(exe, explicit=args.d3d12core))
    if args.game_dir:
        game = args.game_dir / "game_scarlett_master.exe"
        report("OK" if game.is_file() else "FALHA", f"jogo {'encontrado' if game.is_file() else 'NÃO encontrado'}: {game}")

    print("RESULTADO:", "pronto para testar" if failures == 0 else f"{failures} falha(s) para resolver antes")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
