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

## Código interno (motor, não só perfil)

Comparado o motor completo v1.20.0 com o Victory. Achado principal: o
Victory já tinha quase todos os mecanismos, mas os atalhos float só
ligavam em RDNA e o mesh-as-VS estava desligado no perfil. Entrou:

- **`VICTORY_GCN_FLOAT=15`** (perfil): atalhos float do tradutor
  (max/min sem ordenar -0/+0, legacy mul com um compare, med3 curto,
  fract direto) liberados pra GCN/Polaris Wave64, adaptado do
  `LARP_GCN_FLOAT`/`LARP_LEGACY_NATIVE` do Acontese. Bits: 1 max/min,
  2 legacy, 4 med3, 8 fract; `0` desliga. Entra na chave do cache de
  shaders. Risco: o driver Windows mapear FMax/FMin/Frc diferente da
  ISA GCN; A/B visual + fps, um bit por vez se estranhar.
- **`VICTORY_EMU_INDEXED=1`** (perfil): mesh-as-VS + pull indexado que
  já existia no Victory (equivalente ao `MESH_VS=2`/`MESH_IB` do
  Acontese, com compactação que eles não têm), agora ligado. Não
  portamos os 4 bancos de IB/448 MiB deles; os 2 bancos de 128 MiB
  daqui bastam. Risco: geometria sumindo = desligar e comparar.
- **`VICTORY_MIP_BIAS=auto-soft`** (perfil): modo novo no sampler,
  `log2(render/output)` seguindo `RENDER_SCALE`, igual ao Acontese;
  `auto` é um mip mais nítido. Número continua aceito.
- **`VICTORY_TEXBACK_RATE=2`** (perfil): copyback das texturas de água
  a cada 2 frames após o frame 180 (`LARP_COPYBACK_RATE` deles); foto
  do celular nunca é decimada. Barco/boia estranho = voltar pra 1.
- **`VICTORY_PIPELINE_WORKERS=8`** (perfil): teto AMD do Acontese pros
  workers de pipeline (compilador AMD + 20 GB), em vez dos ~10 do
  default no Xeon de 16 threads.
- **`VICTORY_INDIRECT_BUDGET_LOG2`/`_MOST_DRAW_LOG2`/`_DRAW_WORK_LOG2`**
  (código, default 27/23/26 intacto): bounds do clamp indirect
  configuráveis; o perfil RX 580 do Acontese usa 24/20/23. A/B manual,
  pode cortar trabalho legítimo, por isso não entrou no perfil.
- **`VICTORY_EVEN_PACING=1`** (código, default off): grade temporal no
  `@fpscap`, sem frame curto de catch-up após frame longo
  (`LARP_EVEN_PACING` deles). Só faz sentido com cap perto do fps real.

### O que não coube no código interno e por quê

- **`LEGACY_FORM=4`**: análise global de classes de float do tradutor
  deles. O `GCN_FLOAT` bit 2 já captura a forma curta com prova local;
  a análise global assume buffers finitos (água mantém guard completo
  lá) e é o próximo passo só se o bit 2 medir ganho limpo. Forma 5
  (conservadora) antes da 4.
- **`F16_NATIVE`/`GCN_FLOAT` de 16 bits**: correção depende do
  RADV/dxil-spirv; no D3D12 nativo o Victory já usa uma instrução
  `legacyF32ToF16`, sem a emulação longa que eles substituem.
- **`MESH_SOFT`**: enhanced barriers finas; Polaris no driver Windows
  não expõe enhanced barriers utilizáveis de forma provada, e misturar
  com estado legado rastreado é risco de device removed.
- **Subrender workers/async/early**: tabela binária exata por build do
  título + mover dados internos; projeto novo, não port. Thin +
  cpu_profile já capturam parte no host.
- **Async compute/pass/loose**: segunda fila host + barriers gráficas
  em lista compute são inválidas no D3D12 nativo; no próprio Acontese
  é opt-in fora do Windows.
- **`COHERENT_VIEWS`**: o perfil RX 580 do Acontese desliga (água);
  aqui ficou fora.
- **Traffic/crowd density, phase rate, RT_EMPTY**: lacunas reais, mas
  dependem de hooks por build/census; phase skip sem correção de
  sombra e RT vazio são risco visual alto sem medição antes.
- **RCAS HDR / alinhamento de render**: função de alinhamento é fácil,
  integração é hook no título; RCAS é passe full-output novo. Só com
  artefato medido do sharpen atual.

### Checklist interno (uma variável por vez, mesma cena)

1. Baseline perfil novo completo: fps, imagem, geometria, água/barco.
2. `GCN_FLOAT=0`: fps caiu? imagem mudou? (recompila shaders)
3. Sem `EMU_INDEXED`: geometria/fps comparados.
4. `TEXBACK_RATE=1` perto de água com barco.
5. Indirect 24/20/23 via `-ExtraSettings`: TDR some? geometria some?
