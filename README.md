<p align="center"><img src="src-tauri/icons/128x128.png" width="96" alt=""></p>

# Scalipic 3D Kinetics

Uma biblioteca de modelos 3D feitos por IA. Descreves um objeto, juntas imagens de referência, e o Claude modela-o no Blender à tua frente. Depois rodas o modelo, pedes alterações ou continuas à mão.

*A desktop library of 3D models: describe an object, add reference images, and Claude builds it in Blender. The interface is in Portuguese.*

![Um jerrican feito na app](docs/modelo.png)

## Descarregar

| Sistema | Ficheiro |
|---|---|
| **Windows** 10 e 11, 64 bits | [Scalipic-3D-Kinetics-Setup-Windows-x64.exe](https://github.com/ScalipicStudios/Scalipic-3D-Kinetics/releases/latest/download/Scalipic-3D-Kinetics-Setup-Windows-x64.exe) |
| **Linux** 64 bits | [Scalipic-3D-Kinetics-Setup-Linux-x64.tar.gz](https://github.com/ScalipicStudios/Scalipic-3D-Kinetics/releases/latest/download/Scalipic-3D-Kinetics-Setup-Linux-x64.tar.gz) |

O mesmo programa **instala, atualiza e desinstala**. Instala só para o teu utilizador e não pede administrador.

![O instalador](docs/instalador.png)

**Windows.** Abre o ficheiro. O instalador não tem assinatura digital, por isso o Windows pode mostrar "O Windows protegeu o seu PC": escolhe *Mais informações* e *Executar mesmo assim*. Podes comparar o ficheiro com o `SHA256SUMS.txt` da mesma página.

**Linux.** Precisas do WebKitGTK 4.1 (`libwebkit2gtk-4.1-0` em Debian e Ubuntu, `webkit2gtk4.1` em Fedora, `webkit2gtk-4.1` em Arch).

    tar xzf Scalipic-3D-Kinetics-Setup-Linux-x64.tar.gz
    ./scalipic-3d-kinetics-setup

### Desinstalar

- **Windows:** Definições > Aplicações > Scalipic 3D Kinetics, ou abre outra vez o instalador e escolhe *Desinstalar*.
- **Linux:** abre outra vez o instalador e escolhe *Desinstalar*, ou usa o botão direito no ícone da app.

Os teus modelos e configurações ficam, a não ser que marques o contrário. O que apagares vai para a Reciclagem.

### Sem janela

    setup --silent [--dir <pasta>]
    uninstall --uninstall --silent

## O que precisas

O instalador diz-te o que falta e onde o obter.

- **[Blender](https://www.blender.org/download/)**. A app foi feita e testada com o 5.3.
- **[MCP for Blender](https://mcp-for-blender.com/)**, o addon que liga o Claude ao Blender.
- **[Claude Code](https://claude.com/claude-code)**, com sessão iniciada: `claude auth login`. Os modelos contam para os limites do teu plano. Com o Claude Code, a app **nunca usa API keys**.
- **[uv](https://docs.astral.sh/uv/)**, que abre o servidor MCP.

## Usar

1. Escolhe **Novo modelo**, dá-lhe um nome e um perfil, e descreve o que queres. Podes juntar até 8 imagens.
2. O Blender abre e o Claude começa. Os passos aparecem na app, com as imagens que ele vai tirando.
3. Quando acabar, roda o modelo e pede alterações na conversa.
4. Continua à mão com **Abrir no Blender** e **Guardar do Blender**, ou pede o mesmo noutro estilo com **Refazer noutro perfil**.

![Novo modelo](docs/novo.png)

### Perfis

| Perfil | Para quê |
|---|---|
| **AAA** | Pronto para jogo: malha otimizada, UVs e materiais PBR |
| **Realistic** | Fiel ao objeto real: medidas, detalhe fino e marcas de uso |
| **Cartoon** | Formas exageradas e redondas, cores vivas, pouco detalhe |
| **Anime** | Silhueta limpa, cores planas em dois tons e contorno |
| **3D Impress** | Para imprimir: STL em milímetros, e a app verifica se a malha está fechada, sem partes soltas e com base plana |

A app não mede a espessura das paredes: confirma-a no teu slicer. Podes mudar os perfis ou criar os teus. No início do texto, `shading: toon` mostra o modelo em dois tons e `export: stl` cria o STL.

### Agents e Skills

São a equipa que trabalha em cada modelo: direção de arte, artistas, técnica, texturas e controlo de qualidade. Todos os que lá estão entram em todas as sessões. Podes ler, mudar, criar, apagar e repor os originais.

![Agents](docs/agents.png)

### MCP Connections

Cada modelo pronto pode ir para o teu projeto. Para cada motor escolhes **Automático**, **Manual** ou **Desligado**, e vês o estado da ligação.

| Motor | O que precisa | Formato | Estado |
|---|---|---|---|
| **Unity** | [MCP for Unity](https://github.com/CoplayDev/unity-mcp) | FBX | FBX confirmado no Unity 6000.7. Falta confirmar o envio com o editor aberto |
| **Godot** | [godot-mcp](https://github.com/Coding-Solo/godot-mcp) e Node.js | GLB | Copia para o projeto, e o Godot importa quando voltas ao editor |
| **Unreal** | 5.8 ou mais recente, com os plugins Unreal MCP e All Toolsets | FBX | Experimental: só testado com um servidor simulado |

### Configurações

A app encontra sozinha o Claude Code, ou indicas onde está. Também podes usar o **OpenCode**, o **OpenClaude** ou outro programa que aceite as opções do Claude Code. Esses usam o fornecedor e o modelo que lhes configuraste.

## Onde ficam as coisas

| O quê | Windows | Linux |
|---|---|---|
| Modelos: `.blend`, `.glb`, `.fbx`, `.stl`, imagens e conversa | `Documentos\Scalipic 3D Kinetics` | a mesma pasta em Documentos |
| Agents, skills, perfis e configuração | `%LOCALAPPDATA%\com.scalipic.kinetics3d` | `~/.local/share/com.scalipic.kinetics3d` |

`KINETICS_LIBRARY` e `KINETICS_HOME` indicam outras pastas.

## Privacidade e segurança

- O texto e as imagens vão para o Claude, ou para o fornecedor do programa que escolheres. A app não envia mais nada, e a telemetria do addon do Blender fica desligada.
- O Claude só pode observar, medir e correr scripts no Blender, e ler os agents e skills. Os scripts correm em modo seguro, sem ficheiros, programas ou rede.
- A app abre um Blender próprio, numa porta própria. Não mexe noutro que tenhas aberto.

## Limites

- Faz um modelo de cada vez.
- Texturas procedurais do Blender ficam no `.blend`, mas perdem-se no GLB e no FBX.
- Personagens e formas orgânicas são mais difíceis e podem precisar de várias alterações.
- A versão Linux é construída e testada automaticamente, mas ainda não foi usada com o Blender e o Claude.

## Desenvolver

Precisas de Node.js 22, Rust e, em Linux, das [bibliotecas do Tauri](https://tauri.app/start/prerequisites/).

    npm install
    npm run tauri dev
    npm run tauri build -- --no-bundle
    cargo test --manifest-path src-tauri/Cargo.toml

O instalador leva a app dentro dele, por isso constrói-se depois dela:

    KINETICS_APP=<caminho completo da app> cargo build --release --manifest-path installer/Cargo.toml

| Pasta | O que é |
|---|---|
| `src` | A interface, em React e three.js |
| `src-tauri/src` | A app, em Rust e Tauri |
| `src-tauri/scripts` | O que corre no Blender, e `rules.md`, as regras dadas ao Claude |
| `src-tauri/defaults` | Os agents, skills e perfis que vêm com a app |
| `installer` | O instalador e desinstalador |

Cada tag `v*` cria uma versão nova com os downloads para Windows e Linux.
