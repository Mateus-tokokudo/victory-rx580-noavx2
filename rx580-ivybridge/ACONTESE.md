# Aprimoramentos do Acontese AMD Legacy neste fork

Valores de perfil traduzidos do **Acontese AMD Legacy v1.20.0, Equipe
Acontese** (https://git.gtahub.st/baianoleek2/acontese-amd-legacy),
GPL-3.0-or-later, sobre o Victory/Old Wolf. Esta é uma versão modificada,
não original do Acontese. O tradutor Ivy Bridge (sem AVX2) continua o
deste fork; nada aqui exige AVX2.

## O que entrou

- **Framegen pelo perfil** (`launcher.fg`): o wrapper agora repassa o FG
  ao launcher e liga `VICTORY_IGPU_FG_DEVICE=same` (FG na própria RX 580).
  Antes o perfil pedia FG e nada acontecia. `-Fg 0` desliga, `-Fg 2` liga.
- **Saída válida**: 1280x720 + `RENDER_SCALE=0.67` (~853x480 interno,
  entre o Seco 976x544 e o Balanceado 1120x624 do Acontese, que são
  internos sobre saída 1080p). 960x540 não é modo do runtime e seria
  ignorado em silêncio.
- **Perfil Seco** (`profiles/rx580-2048sp-ivybridge-seco.json`):
  render scale 0.5, FG desligado por padrão. Critério do Acontese: FG no
  Windows/driver AMD só compensa acima de ~25 fps de base.
- **Mip bias auto-soft equivalente**: `MIP_BIAS=-0.5` (principal) /
  `-1` (Seco), `ANISO=4`. A/B removendo os dois.
- **LOD/cull**: `@lod_scale=0.5` (object_detail_distance dos modos do
  Acontese), `@small_cull=2.5`, `@veh_cut=1`, `@texmax=2048`.
- **Skip groups seguros, sem `water`**: cortar water fez a água sumir e
  a missão falhar (teste de 30/12/2026). Não reintroduzir.
- **ReBAR/8 GB opcional**: `tools/rebar_rx580.ps1` liga/desfaz as três
  chaves do driver AMD que o Acontese usa
  (`KMD_EnableReBarForLegacyASIC`, `KMD_RebarControlMode`,
  `KMD_RebarControlSupport`), com aceite explícito e desfazer. Exige
  Above 4G Decoding + Resizable BAR na BIOS e reboot; placa-mãe X79
  frequentemente não tem. Sem isso, não rode.

## O que não coube e por quê

- **RADV/vkd3d-proton** (Windows experimental e Linux ajustado): é outra
  stack gráfica (Vulkan). Aqui o caminho é D3D12 nativo; trocar de stack
  é troca de arquitetura, não perfil.
- **`LEGACY_FORM=4`, F16/GCN, `MESH_VS=2`/`MESH_IB=4x64`**: são do
  tradutor de shaders do motor LARP do Acontese. O Victory tem os seus
  equivalentes (`MESH_FAST`, `MESH_BATCH=8` já no launcher); os valores
  numéricos não têm a mesma semântica e não foram copiados às cegas.
- **Async compute ligado**: no Acontese é Linux; no Windows eles mesmos
  deixam desligado por pausas não entendidas.
- **Settings.ini de 58 opções dos modos**: o Victory não consome esse
  arquivo; o equivalente dele são os byte-patches do launcher + live
  lines, já aplicados. Valores como grass_lod=0.5 ficam documentados
  aqui para A/B manual no menu do jogo.
- **Expectativa de fps**: os ~15 fps Windows do Acontese são em Ryzen 5
  5500 + 32 GB. No Xeon traduzido o gargalo é CPU; perfil não fecha
  esse gap sozinho. Sem promessa: medir no hardware.

## Checklist de teste (uma variável por vez, mesma cena)

1. Apagar `modmenu.json` salvo ou rodar com `-ForceSeedSkip`.
2. Perfil principal, anotar fps nativo e com FG.
3. `-Fg 0` no mesmo ponto: FG ajudou ou pesou?
4. Perfil Seco: fps nativo subiu? imagem aceitável?
5. Sem `MIP_BIAS`/`ANISO`: borrão vs fps.
6. ReBAR só se a BIOS tiver Above 4G + Resizable BAR.
