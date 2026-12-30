# victory-rx580 + PascalVODKA (Ivy Bridge): o que foi fundido

Base: **victory-rx580** v0.3.5 (`533901a`, Old Wolf) — o projeto certo para a
GPU (RX 580: mesh shader emulado, barreiras legadas, FL 12_0).
Overlay: **pascalvodka-ivybridge-avx1-rx580** (2mhx/DeepSeek) — receita para
Xeon Ivy Bridge sem AVX2 + GTX 1080 Ti no PascalVODKA 0.9.8.

## A verdade sobre a fusão

Os dois runtimes **não se fundem**: são arquiteturas diferentes. O
PascalVODKA exige enhanced barriers (a RX 580 não tem — "not supported yet"
no README dele) e resolve AVX2 com um tradutor AOT (`tools/ivb`) que gera
DLLs para o executável próprio dele (`vodka-avx1.exe`); nada disso encaixa no
Victory. O Victory, por sua vez, exige AVX2 na porta
(`apps/victory/src/run.rs`) e não traduz instrução nenhuma do título.

Quem já juntou as duas metades do problema (RX 580 + sem AVX2) foi o
**Shiney-X/victory-rx580-noavx2**: Old Wolf + tradutor AVX2/FMA/BMI2→AVX1 do
unlarp-ivybridge + `victory.exe` compilado para Ivy Bridge. Verificado em 30/12/2026 no fork do Mateus: a árvore dele é a v0.3.5
(inclusive mesh-as-vertex) mais o tradutor — só ~18 arquivos diferem.
Ressalva: histórico squashado em um commit, então updates futuros do
upstream entram como sync manual.

O que esta pasta faz é transplantar do overlay PascalVODKA tudo que é
transplantável de verdade para cima do Victory atual, e deixar o caminho
sem-AVX2 pronto para quando o binário com tradutor estiver na mão.

## O que foi transplantado

| Do PascalVODKA | Aqui |
|---|---|
| Settings agressivos (`settings.ini`, 74 opções) | `tools/migrate_settings.py` converte para perfil Victory; cortes equivalentes já existem nos byte-patches/skip lists do `rx580/`. Perfil pronto: `profiles/rx580-2048sp-ivybridge.json` (720p, skip groups extras, linhas BOOST) e o convertido cru em `profiles/convertido-do-pascalvodka.json` |
| Launcher `run_pv.cmd` (~40 vars `LARP_*`) | Equivalentes mapeados no conversor (resolução/escala, skip intro, painel, pipeline workers, ambient); o resto é listado como sem-equivalente no JSON, sem fingir conversão |
| `ambient-live.txt` | Só o `self` vira `VICTORY_AMBIENT`; o ajuste fino no Victory é `@ambient=`/`@shade=` no skip.txt (mod menu) |
| `tools/migrate_settings.py` | Reescrito como conversor Pascal→Victory (acima) |
| `tools/verify_hashes.py` | Generalizado: manifesto JSON externo (`--create`/`--manifest`), para conferir qualquer release antes de executar |
| `tools/check_aot_load.ps1` | Equivalente conceitual: `tools/preflight.py` (perfil, RAM, threads, AVX2, exe/D3D12Core/jogo) — sem executar binário nenhum |
| Ideia "workers = nº de núcleos" (`LARP_PIPELINE_WORKERS=10`) | `-CpuProfile` no launcher: `VICTORY_CPU_PROFILE=1` escala os pools pelo nº de threads (Xeon 10C/20T ≠ i5 6C do teste original) |

## O que NÃO foi transplantado (e por quê)

- **`tools/ivb` + patch R8**: AOT específico do executável do VODKA. No
  Victory o equivalente é o tradutor do unlarp-ivybridge (já existe no
  noavx2). Portar o `ivb_lower.py` para cá seria reescrever o mecanismo.
- **meshemu (proxy NVIDIA)**: o Victory já emula mesh shader do jeito dele,
  testado na Polaris. O meshemu pressupõe device com enhanced barriers.
- **Enhanced barriers / caminho NVIDIA**: é exatamente o bloqueio que o
  Victory evita usando barreiras legadas em FL 12_0.
- **Frame generation mvfg**: na base noavx2 o FG roda na própria RX 580 e
  vem ligado no launcher dela; nosso perfil desliga no primeiro teste para
  medir fps nativo. O mvfg em si não foi transplantado.
- **Hashes `LARP_SKIP_PIPELINES`/`LARP_LEAVE_OUT`**: formato igual (16 hex),
  namespace não confirmado. O conversor só inclui com
  `--include-skip-hashes`, com aviso.
- **FSR 0.33 (~640x352 interno)**: escala interna mínima do Victory é 0.5 e
  há relato de interiores escuros com `VICTORY_RENDER_SCALE<1`
  (`docs/IGPU.md`). O perfil usa 720p de saída (~853x480 interno).

## Como testar no PC (RX 580 2048SP + Xeon v2)

Pré-requisitos: **32 GB de RAM** (jogo usa 20–23 GB; 16 GB não basta),
Windows 10/11, driver AMD da Polaris, sua cópia do jogo, e o **build com
tradutor** (release do victory-rx580-noavx2). Salve seu trabalho antes:
hangs de GPU com reset de driver são conhecidos.

```powershell
# 1) pré-voo (perfil, RAM, AVX2, arquivos)
python rx580-ivybridge\tools\preflight.py --exe C:\noavx2\victory.exe --game-dir D:\game

# 2) conferir o hash do que você baixou (gere o manifesto da fonte oficial)
python rx580-ivybridge\tools\verify_hashes.py --manifest manifesto.json --root C:\noavx2

# 3) rodar com o perfil 2048SP+Ivy Bridge (não como administrador)
.\rx580-ivybridge\run_rx580_ivybridge.ps1 -GameDir D:\game -Exe C:\noavx2\victory.exe
```

Primeira execução compila pipelines: espere ~3 fps nos primeiros 10–20 min.
Meça o fps **nativo** (FG desligado) num ponto fixo do mapa antes de mexer
em qualquer coisa; depois compare uma variável por vez (ex.: adicionar
`RENDER_SCALE=0.5` ao perfil, grupo `water` nos skips, sombras do sol).

Se o mod menu já tiver salvo estado (`%LOCALAPPDATA%\victory-rx580\modmenu.json`),
ele manda no `skip.txt`: ajuste os grupos na página PASSES ou apague o
`modmenu.json` e rode com `-ForceSeedSkip` para re-semear o perfil.

## Compilar o runtime para Ivy Bridge (só o runtime)

```powershell
$env:RUSTFLAGS = "-C target-cpu=ivybridge"
cargo build --release -p victory --target x86_64-pc-windows-msvc
# ou copie config/cargo-config-ivybridge.toml.example para .cargo/config.toml
```

Isso gera um `victory.exe` que não usa AVX2 **ele mesmo** — mas o código do
título continua AVX2. Sem o tradutor do unlarp-ivybridge embutido (é o que o
fork noavx2 faz), esse exe sozinho crasha no Xeon. O fork noavx2 já está sobre a v0.3.5; o trabalho útil agora é manter o
sync com o upstream e corrigir o .cargo/config.toml dele (o README promete
target-cpu=ivybridge, o arquivo não tem).

## Expectativa honesta de performance

Autor do victory-rx580 (RX 580 cheia + i5-9600K AVX2 + 32 GB): 10–18 fps,
10–13 fps a 1080p/escala 2/3 em luz do dia, quedas a ~4–8 fps em
movimento/cidade. Para 2048SP (~11% mais fraca) + Xeon traduzido:
**~6–12 fps típicos** a 720p com os cortes do perfil. O overlay PascalVODKA
media 22 fps, mas com GTX 1080 Ti — não é referência para esta placa.

## Créditos

victory-rx580/Old Wolf: bymsec, sobre o fork do Simo (@Nharzallah) do VIctory
(Marvisak e contribuidores). Overlay PascalVODKA Ivy Bridge: 2mhx + DeepSeek,
sobre PascalVODKA (CheatoOfficial), pascal-gtx10/meshemu, Elzu400 e notas R8
de VICMACARRA. Caminho sem-AVX2: Shiney-X/victory-rx580-noavx2 +
unlarp-ivybridge (allydevs0). Licença GPL-3.0(-or-later), como os projetos de
origem. Nenhum arquivo do jogo é incluído.
