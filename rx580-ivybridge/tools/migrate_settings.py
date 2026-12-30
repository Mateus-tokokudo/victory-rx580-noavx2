#!/usr/bin/env python3
"""Converte settings do PascalVODKA (overlay Ivy Bridge) para um perfil Victory.

Adaptado da ideia do `tools/migrate_settings.py` do
pascalvodka-ivybridge-avx1-rx580 (2mhx/DeepSeek, GPL-3.0): lá ele renomeava
chaves antigas do Elzu para os nomes do PascalVODKA 0.9.8; aqui ele traduz o
que tem equivalente real no victory-rx580 (variáveis `VICTORY_*`) e lista
explicitamente o que NÃO tem equivalente, em vez de fingir que converteu.

Uso:
    python migrate_settings.py settings.ini [--launcher run_pv.cmd] \
        [--ambient ambient-live.txt] [--include-skip-hashes] \
        --out perfil.json

O perfil gerado é consumido por `rx580-ivybridge/run_rx580_ivybridge.ps1`
(via -Profile) e por `tools/preflight.py`.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# Modos de saída que o título aceita (crates/victory-loader/src/resolution.rs).
VALID_OUTPUTS = [(1280, 720), (1664, 936), (1920, 1080), (2560, 1440), (3840, 2160)]

INI_RE = re.compile(r"^\s*([A-Za-z0-9_]+)\s*=\s*(.*?)\s*$")
CMD_RE = re.compile(r'^\s*set\s+"?([A-Za-z0-9_]+)=([^"\r\n]*)"?\s*$', re.IGNORECASE)
HASH_RE = re.compile(r"^[0-9a-fA-F]{16}$")

# Chaves do settings.ini do PascalVODKA sem equivalente no Victory: os cortes
# de qualidade equivalentes já são feitos no Victory pelos byte-patches do
# rx580/run_rx580.ps1 (LOD, volumetria, árvores/água/reflexos, sombras do sol)
# e pelas skip lists (RT, probes, nuvens...). Listadas para o relatório.
INI_COVERED_BY_PATCHES = {
    "lod_scale", "small_cull_threshold", "grass_lod", "tree_quality",
    "vehicle_lod_bias", "directional_shadow_quality", "local_shadow_quality",
    "rt_lod_light_shadows", "rt_dynamic_shadows", "rt_directional_shadows",
    "rt_local_shadows", "reflection_quality", "water_quality",
    "volumetrics_quality", "global_illumination_quality",
}


def parse_ini(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith((";", "#", "[")):
            continue
        m = INI_RE.match(line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def parse_cmd(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        m = CMD_RE.match(line)
        if m:
            out[m.group(1).upper()] = m.group(2)
    return out


def nearest_output(spec: str) -> tuple[str, str | None]:
    """Maior modo válido que não passa da resolução pedida."""
    m = re.match(r"^\s*(\d+)\s*x\s*(\d+)\s*$", spec or "")
    if not m:
        return "1280x720", f"LARP_RESOLUTION={spec!r} não reconhecida; usando 1280x720"
    w, h = int(m.group(1)), int(m.group(2))
    if (w, h) in VALID_OUTPUTS:
        return f"{w}x{h}", None
    fits = [(vw, vh) for vw, vh in VALID_OUTPUTS if vw <= w and vh <= h]
    chosen = fits[-1] if fits else VALID_OUTPUTS[0]
    return f"{chosen[0]}x{chosen[1]}", (
        f"LARP_RESOLUTION={w}x{h} não é um modo do título; "
        f"usando {chosen[0]}x{chosen[1]} (modos: "
        + ", ".join(f"{a}x{b}" for a, b in VALID_OUTPUTS) + ")"
    )


def convert(ini: dict[str, str], cmd: dict[str, str], ambient: dict[str, str],
            include_skip_hashes: bool = False) -> dict:
    env: dict[str, str] = {}
    notes: list[str] = []
    unmapped: dict[str, str] = {}

    # --- resolução / escala interna -------------------------------------
    # Pascal: saída 1080p com FSR 0.33 (~640x352 interno). Victory: a escala
    # interna mínima é 0.5 (VICTORY_RENDER_SCALE, 0.5..1.0) sobre a saída;
    # 1280x720 x 0.5 = 640x360, o equivalente mais próximo. Mas há relato de
    # interiores escuros com RENDER_SCALE < 1 (docs/IGPU.md), então o perfil
    # padrão NÃO liga a escala: 720p de saída já renderiza ~853x480 (2/3).
    output, warn = nearest_output(cmd.get("LARP_RESOLUTION", "1280x720"))
    if warn:
        notes.append(warn)
    scale_raw = cmd.get("LARP_UPSCALER_SCALE") or ini.get("upscaler_mode")
    try:
        scale = float(scale_raw) if scale_raw else None
    except ValueError:
        scale = None
    if scale is not None and scale <= 0.45:
        output = "1280x720"
        notes.append(
            f"escala interna do Pascal era {scale:g} (FSR); no Victory o mínimo "
            "é 0.5 e há relato de interiores escuros com VICTORY_RENDER_SCALE<1, "
            "então o perfil usa saída 1280x720 sem RENDER_SCALE (~853x480 "
            "interno). Para forçar ~640x360, adicione RENDER_SCALE=0.5 no perfil "
            "e compare."
        )
    env["OUTPUT"] = output
    env["UPSCALER"] = "6"  # upscaler do próprio título; 7 = FidelityFX

    # --- equivalentes diretos -------------------------------------------
    if cmd.get("LARP_SKIP_INTRO") == "1":
        env["SKIP_MOVIES"] = "1"
    if cmd.get("LARP_PERF_OVERLAY") == "1":
        env["PANEL"] = "1"
    workers = cmd.get("LARP_PIPELINE_WORKERS") or cmd.get("LARP_IN_WORLD_PIPELINE_WORKERS")
    if workers and workers.isdigit():
        env["PIPELINE_WORKERS"] = str(max(1, min(64, int(workers))))
        notes.append(
            "LARP_PIPELINE_WORKERS virou VICTORY_PIPELINE_WORKERS; sem isso o "
            "Victory já usa 2/3 dos processadores lógicos (2..16)."
        )
    # Ambient: o stand-in de luz indireta existe nos dois, com modelos
    # diferentes. LARP_AMBIENT/self são a fração da estimativa, como
    # VICTORY_AMBIENT (1 = estimativa inteira; testado na RX 580).
    amb = cmd.get("LARP_AMBIENT") or ambient.get("self")
    if amb:
        try:
            env["AMBIENT"] = str(max(0.0, min(1.0, float(amb))))
        except ValueError:
            unmapped["LARP_AMBIENT"] = amb
    for key in ("LARP_AMBIENT_ASIDE", "LARP_AMBIENT_SPECULAR", "LARP_AMBIENT_LIVE",
                "LARP_RT_MISS"):
        if key in cmd:
            unmapped[key] = cmd[key]
    if ambient:
        notes.append(
            "ambient-live.txt: só o 'self' tem equivalente aproximado "
            "(VICTORY_AMBIENT). O resto (preset_day/night, hue, chroma...) é do "
            "modelo do PascalVODKA; no Victory o ajuste ao vivo é @ambient=/"
            "@shade= no arquivo de skip (mod menu)."
        )

    # --- hashes de skip ---------------------------------------------------
    hashes: list[str] = []
    for key in ("LARP_SKIP_PIPELINES", "LARP_LEAVE_OUT"):
        for h in (cmd.get(key) or "").split(","):
            h = h.strip().lower()
            if HASH_RE.match(h) and h not in hashes:
                hashes.append(h)
    if hashes:
        if include_skip_hashes:
            env["SKIP_PIPELINES"] = ",".join(hashes)
            notes.append(
                f"{len(hashes)} hashes de LARP_SKIP_PIPELINES/LARP_LEAVE_OUT "
                "incluídos em VICTORY_SKIP_PIPELINES a pedido "
                "(--include-skip-hashes). NÃO verificado que o namespace de "
                "hash de shader do VODKA seja o mesmo do Victory; se algo "
                "sumir da tela, desligue isto primeiro."
            )
        else:
            notes.append(
                f"{len(hashes)} hashes em LARP_SKIP_PIPELINES/LARP_LEAVE_OUT "
                "NÃO incluídos: não é garantido que sejam os mesmos hashes de "
                "shader que o Victory usa (ele já tem as skip lists testadas "
                "em rx580/skip/). Use --include-skip-hashes para experimentar."
            )

    # --- sem equivalente --------------------------------------------------
    for key, value in sorted(ini.items()):
        if key == "upscaler_mode":
            continue
        if key in INI_COVERED_BY_PATCHES:
            unmapped[key] = value + "  (corte equivalente já feito pelos byte-patches/skip lists do rx580)"
        else:
            unmapped[key] = value + "  (sem equivalente no Victory)"
    for key, value in sorted(cmd.items()):
        if key.startswith("LARP_") and key not in {
            "LARP_RESOLUTION", "LARP_UPSCALER_SCALE", "LARP_SKIP_INTRO",
            "LARP_PERF_OVERLAY", "LARP_PIPELINE_WORKERS",
            "LARP_IN_WORLD_PIPELINE_WORKERS", "LARP_AMBIENT",
            "LARP_SKIP_PIPELINES", "LARP_LEAVE_OUT",
        } and key not in unmapped:
            unmapped[key] = value + "  (sem equivalente direto no Victory)"

    return {
        "name": "convertido-do-pascalvodka",
        "description": "Perfil Victory gerado a partir dos settings do PascalVODKA (overlay Ivy Bridge).",
        "victory_env": env,
        "launcher": {"output": env["OUTPUT"], "cpu_profile": True, "skip_cpu_check": True},
        "notes": notes,
        "unmapped_pascal_keys": unmapped,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("settings_ini", type=Path, help="settings.ini do PascalVODKA")
    ap.add_argument("--launcher", type=Path, help="run_pv.cmd do PascalVODKA (opcional)")
    ap.add_argument("--ambient", type=Path, help="ambient-live.txt (opcional)")
    ap.add_argument("--include-skip-hashes", action="store_true",
                    help="incluir hashes LARP_SKIP_PIPELINES/LARP_LEAVE_OUT (experimental)")
    ap.add_argument("--out", type=Path, required=True, help="perfil JSON de saída")
    args = ap.parse_args(argv)

    try:
        ini = parse_ini(args.settings_ini.read_text(encoding="utf-8-sig"))
        cmd = parse_cmd(args.launcher.read_text(encoding="utf-8-sig")) if args.launcher else {}
        ambient = parse_ini(args.ambient.read_text(encoding="utf-8-sig")) if args.ambient else {}
    except OSError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1

    profile = convert(ini, cmd, ambient, args.include_skip_hashes)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Perfil escrito em {args.out}")
    print("victory_env:", json.dumps(profile["victory_env"], ensure_ascii=False))
    for note in profile["notes"]:
        print("nota:", note)
    print(f"chaves do Pascal sem equivalente: {len(profile['unmapped_pascal_keys'])} (detalhe no JSON)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
