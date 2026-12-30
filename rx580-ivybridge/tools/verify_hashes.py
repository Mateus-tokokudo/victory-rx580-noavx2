#!/usr/bin/env python3
"""Verifica SHA-256 de arquivos contra um manifesto JSON.

Generalização do `tools/verify_hashes.py` do overlay PascalVODKA (que tinha
os hashes da release 0.9.8 embutidos): aqui o manifesto é externo, para
servir para qualquer release (victory.exe compilado para Ivy Bridge,
victory-rx580-noavx2, D3D12Core.dll...). Útil porque repos dessa cena caem
por DMCA e mirrors podem virar isca de malware: baixe, gere/confira o hash
da fonte oficial e compare antes de executar.

Uso:
    # gerar manifesto a partir de arquivos confiáveis
    python verify_hashes.py --create manifesto.json victory.exe D3D12\\D3D12Core.dll

    # conferir depois (exit 0 = tudo bate)
    python verify_hashes.py --manifest manifesto.json [--root C:\\pasta]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def create_manifest(paths: list[Path]) -> dict:
    files = {}
    for p in paths:
        if not p.is_file():
            raise FileNotFoundError(p)
        files[p.name] = {"sha256": sha256(p), "size": p.stat().st_size}
    return {"version": 1, "files": files}


def verify(manifest: dict, root: Path) -> bool:
    ok = True
    for name, info in sorted(manifest.get("files", {}).items()):
        path = root / name
        if not path.is_file():
            print(f"MISSING  {name}: {path}")
            ok = False
            continue
        digest, size = sha256(path), path.stat().st_size
        if digest == info["sha256"] and size == info["size"]:
            print(f"OK       {name} ({size} bytes)")
        else:
            print(f"MISMATCH {name}: sha256={digest} size={size}; "
                  f"esperado sha256={info['sha256']} size={info['size']}")
            ok = False
    return ok


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--create", type=Path, metavar="MANIFESTO",
                    help="criar manifesto a partir dos arquivos listados")
    ap.add_argument("--manifest", type=Path, help="manifesto JSON para conferir")
    ap.add_argument("--root", type=Path, default=Path("."),
                    help="pasta onde estão os arquivos (padrão: atual)")
    ap.add_argument("files", nargs="*", type=Path, help="arquivos para --create")
    args = ap.parse_args(argv)

    if args.create:
        if not args.files:
            print("erro: --create precisa de pelo menos um arquivo", file=sys.stderr)
            return 2
        try:
            manifest = create_manifest(args.files)
        except OSError as exc:
            print(f"erro: {exc}", file=sys.stderr)
            return 1
        args.create.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(f"Manifesto escrito em {args.create} ({len(manifest['files'])} arquivo(s))")
        return 0
    if args.manifest:
        try:
            manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"erro: {exc}", file=sys.stderr)
            return 1
        ok = verify(manifest, args.root)
        print("RESULTADO: TUDO BATE" if ok else "RESULTADO: UMA OU MAIS VERIFICAÇÕES FALHARAM")
        return 0 if ok else 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
