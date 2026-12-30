<p align="center"><img src="src-tauri/icons/128x128.png" width="96" alt=""></p>

# Scalipic 3D Kinetics

Um estúdio 3D feito com IA. Descreves o que queres e o Claude trabalha no Blender à tua frente:

- **Modelar**: descreves um objeto ou uma personagem, juntas imagens de referência, e ele modela-o com texturas.
- **Rigging**: dá esqueleto às personagens, com olhos e boca, sempre com os mesmos nomes de bones.
- **Animação**: juntas vários objetos numa cena, contas o que acontece, e cada um fica também com a sua animação em separado.

Depois vês o resultado na app, pedes alterações ou continuas à mão.

*A desktop 3D studio: describe an object and Claude models it in Blender, rigs characters with one shared skeleton (eyes and mouth included), and animates scenes with several objects. The interface is in Portuguese.*

![Um jerrican feito na app](docs/modelo.png)

## Descarregar

| Sistema | Ficheiro |
|---|---|
| **Windows** 10 e 11, 64 bits | [Scalipic-3D-Kinetics-Setup-Windows-x64.exe](https://github.com/ScalipicStudios/Scalipic-3D-Kinetics/releases/latest/download/Scalipic-3D-Kinetics-Setup-Windows-x64.exe) |
| **Linux** 64 bits | [Scalipic-3D-Kinetics-Setup-Linux-x64.run](https://github.com/ScalipicStudios/Scalipic-3D-Kinetics/releases/latest/download/Scalipic-3D-Kinetics-Setup-Linux-x64.run) |

O mesmo programa **instala, atualiza e desinstala**. Instala só para o teu utilizador e não pede administrador.

![O instalador](docs/instalador.png)

**Windows.** Abre o ficheiro. O instalador não tem assinatura digital, por isso o Windows pode mostrar "O Windows protegeu o seu PC": escolhe *Mais informações* e *Executar mesmo assim*. Podes comparar o ficheiro com o `SHA256SUMS.txt` da mesma página.

**Linux.** Precisas do WebKitGTK 4.1 (`libwebkit2gtk-4.1-0` em Debian e Ubuntu, `webkit2gtk4.1` em Fedora, `webkit2gtk-4.1` em Arch).

    chmod +x Scalipic-3D-Kinetics-Setup-Linux-x64.run
    ./Scalipic-3D-Kinetics-Setup-Linux-x64.run

### Termos e condições

Para instalar, tens de aceitar os [termos e condições](TERMOS.md). Quem já tinha a app sem os aceitar, também depois de uma atualização automática, vê-os quando a abre. Quem não aceita não pode usar a app, e ela é desinstalada depois de confirmares. Os modelos e as configurações ficam.

### Atualizar

A app procura versões novas quando abre e de 6 em 6 horas, e descarrega-as em segundo plano. Instala-as quando carregas em **Atualizar e reiniciar** ou quando fechas a app, nunca a meio de um modelo. Antes de instalar, confirma o ficheiro com o SHA-256 que o GitHub publica. Podes desligar isto em **Configurações** e procurar à mão.

### Desinstalar

- **Windows:** Definições > Aplicações > Scalipic 3D Kinetics, ou abre outra vez o instalador e escolhe *Desinstalar*.
- **Linux:** abre outra vez o instalador e escolhe *Desinstalar*, ou usa o botão direito no ícone da app.

Os teus modelos e configurações ficam, a não ser que marques o contrário. O que apagares vai para a Reciclagem.

### Sem janela

    setup --silent [--dir <pasta>]
    uninstall --uninstall --silent

Assim instalada, a app pede os termos quando a abres pela primeira vez.

## O que precisas

Só uma coisa, e o instalador diz-te se falta:

- **[Claude Code](https://claude.com/claude-code)**, com sessão iniciada: `claude auth login`. Os modelos contam para os limites do teu plano. Com o Claude Code, a app **nunca usa API keys**.

### O Blender vem com a app

Quando abres a app pela primeira vez, ela prepara sozinha um [Blender 5.3.1](https://www.blender.org/) portátil. Precisa de internet, descarrega cerca de 430 MB e ocupa cerca de 1,1 GB (2 GB livres durante a instalação). Traz já ligado:

- o addon [MCP for Blender](https://mcp-for-blender.com/), que liga o Claude ao Blender, com a telemetria desligada;
- o servidor MCP da mesma versão, que corre no Python do próprio Blender. Não precisas de instalar Python nem uv;
- a exportação glTF e FBX.

Tudo vem das páginas oficiais (blender.org e PyPI), em versões fixas, e a app confirma cada ficheiro pela sua impressão digital. Se a ligação cair, continua de onde parou. Fica na pasta de dados da app, com configurações próprias: um Blender que já tenhas não é alterado. Para usar o teu, indica onde está em *MCP Connections*.

## Usar

1. Escolhe **Novo modelo**, dá-lhe um nome e um perfil, e descreve o que queres. Podes juntar até 8 imagens.
2. O Blender abre e o Claude começa. Os passos aparecem na app, com as imagens que ele vai tirando.
3. Quando acabar, roda o modelo e pede alterações na conversa.
4. Continua à mão com **Abrir no Blender** e **Guardar do Blender**, ou pede o mesmo noutro estilo com **Refazer noutro perfil**.

![Novo modelo](docs/novo.png)

### Rigging

Em **Rigging**, **Novo rig**: escolhes uma personagem acabada da Biblioteca e o Claude dá-lhe um esqueleto, prende-lhe o corpo, a roupa e o equipamento, e testa-a em várias poses. O modelo original não muda.

O esqueleto é sempre o mesmo: 64 bones com os mesmos nomes e a mesma pose de repouso (`Hips`, `Spine`, `Head`, `LeftUpperArm`, `RightFoot`…), os que o Humanoid do Unity e o perfil humanoide do Godot conhecem. Por isso, uma animação feita para uma personagem serve em todas. Inclui a cara: olhos que viram, pálpebras que fecham, maxilar, lábios e cantos da boca, com dentes e língua lá dentro.

![Uma personagem com o esqueleto](docs/rigging.png)

### Animação

Em **Animação**, **Nova animação**: escolhes os objetos e personagens que entram e descreves o que acontece. Podes juntar mais depois. O Claude anima a cena toda, e a app guarda também cada objeto em separado:

| Ficheiro | O que é |
|---|---|
| `model.glb`, `model.fbx` | A cena inteira, com tudo a mexer |
| `animations/<Objeto>.glb` | Um objeto completo, com todos os seus movimentos |
| `animations/<Objeto>@<Movimento>.fbx` | Um movimento. Nas personagens, só o esqueleto, para usar noutras |

Na app podes ver a cena inteira ou um objeto de cada vez, com pausa e o esqueleto por cima. Para andar ou gesticular, uma personagem precisa primeiro de um rig.

![Animação](docs/animacao.png)

### Perfis

| Perfil | Para quê |
|---|---|
| **AAA** | Qualidade de jogo AAA: detalhe rico, desgaste real e texturas PBR em 4K |
| **Realistic** | Fiel ao objeto real: medidas, detalhe fino e marcas de uso |
| **Cartoon** | Formas exageradas e redondas, cores vivas, pouco detalhe |
| **Anime** | Silhueta limpa, cores planas em dois tons e contorno |
| **3D Impress** | Para imprimir: STL em milímetros, e a app verifica se a malha está fechada, sem partes soltas e com base plana |

A app não mede a espessura das paredes: confirma-a no teu slicer. Podes mudar os perfis ou criar os teus. No início do texto, `shading: toon` mostra o modelo em dois tons, `export: stl` cria o STL e `textures: 4096` diz o tamanho das texturas (0 desliga-as).

### Pessoas, materiais e texturas

- **Pessoas** partem de um corpo humano já modelado, com rosto, mãos e unhas. O Claude escolhe altura, pele, olhos, cabelo, traços do rosto e roupa, e modela o equipamento por cima.
- **Materiais** vêm em camadas, com variação, arestas gastas, sujidade e relevo: metal, tinta, borracha, madeira, tecido, couro, pedra e outros.
- **Texturas**: ao guardar, a app converte os materiais em imagens (cor, normal, rugosidade, metal e oclusão). Vão dentro do GLB e do FBX, e ficam também na pasta `textures` do modelo. Demora de um a poucos minutos.

### Agents e Skills

São a equipa que trabalha em cada modelo: direção de arte, artistas, técnica, texturas e controlo de qualidade. Todos os que lá estão entram em todas as sessões. Podes ler, mudar, criar, apagar e repor os originais. Quando a app se atualiza, renova os que não mudaste e deixa os teus como estão.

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
| Modelos, rigs e animações: `.blend`, `.glb`, `.fbx`, `.stl`, imagens e conversa | `Documentos\Scalipic 3D Kinetics` | a mesma pasta em Documentos |
| Agents, skills, perfis e configuração | `%LOCALAPPDATA%\com.scalipic.kinetics3d` | `~/.local/share/com.scalipic.kinetics3d` |

`KINETICS_LIBRARY` e `KINETICS_HOME` indicam outras pastas.

## Privacidade e segurança

- O texto e as imagens vão para o Claude, ou para o fornecedor do programa que escolheres. Para procurar atualizações, a app pergunta ao GitHub qual é a última versão, e o Blender portátil vem de blender.org e do PyPI. Não envia mais nada, e a telemetria do addon do Blender fica desligada.
- O Claude só pode observar, medir e correr scripts no Blender, ler os agents e skills, e usar as ferramentas da app para pessoas, materiais, esqueletos e movimentos. Os scripts correm em modo seguro, sem ficheiros, programas ou rede.
- A app abre um Blender próprio, numa porta própria. Não mexe noutro que tenhas aberto.

## Limites

- Faz um trabalho de cada vez: um modelo, um rig ou uma animação.
- As animações separadas ainda não foram confirmadas dentro do Unity, do Unreal e do Godot.
- As pessoas vêm em pose A e sem esqueleto. Ganham-no em Rigging.
- O esqueleto é para personagens com cabeça, dois braços e duas pernas. Outros objetos animam-se por partes.
- No Unreal, esqueletos e animações são copiados para o projeto, mas tens de os arrastar para o Content Browser.
- Animais e criaturas são modelados de raiz e podem precisar de várias alterações.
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
| `src-tauri/src/kit.rs` | Prepara o Blender portátil. As versões e impressões digitais estão aí e em `scripts/server.txt` |
| `src-tauri/scripts` | O que corre no Blender, e `rules.md`, `rig.md` e `animate.md`, as regras dadas ao Claude |
| `src-tauri/defaults` | Os agents, skills e perfis que vêm com a app |
| `src-tauri/people` | O corpo humano de base e o esqueleto comum, e os scripts que os fazem |
| `installer` | O instalador e desinstalador |
| `TERMOS.md` | Os termos que o instalador e a app mostram. Só quando a linha `Edição` muda é que são pedidos outra vez |

As versões são `BigFeature.SmallFeature.Hotfix`: o primeiro número sobe com uma novidade grande, o segundo com uma pequena e o terceiro com uma correção. Os que ficam à direita voltam a zero.

Para publicar uma versão, muda o número em `package.json`, `src-tauri/tauri.conf.json` e nos dois `Cargo.toml`, e envia a tag com o mesmo número, como `v0.2.0`. O GitHub constrói, testa e põe os instaladores diretamente no release, e as apps instaladas atualizam-se.

## Créditos

O corpo humano de base vem das [Human Base Meshes](https://www.blender.org/download/demo-files/) do Blender Studio, de Dan Ulrich, em domínio público (CC0).
