# 🧾 Emissor automático de NFS-e

Robô em Python que entra no [Emissor Nacional da NFS-e](https://www.nfse.gov.br/EmissorNacional) com **CNPJ e senha** e emite, uma atrás da outra, todas as notas fiscais listadas em uma planilha. Não precisa de certificado digital.

```
📊 notas.xlsx  ──►  🤖 robô  ──►  🌐 portal da NFS-e  ──►  🧾 notas emitidas
```

> ⚠️ **O programa emite notas fiscais de verdade.** Sempre faça o [ensaio](#-passo-5-ensaio-não-emite-nada) antes. Este é um projeto independente, sem vínculo com o governo ou com o portal.

## 📑 Sumário

- [O problema](#-o-problema)
- [Como funciona](#-como-funciona)
- [Como foi feito](#️-como-foi-feito)
- [Como instalar e usar no Windows](#-como-instalar-e-usar-no-windows)
- [Como instalar e usar no Linux](#-como-instalar-e-usar-no-linux)
- [Segurança contra nota duplicada](#️-segurança-contra-nota-duplicada)
- [Problemas comuns](#-problemas-comuns)
- [Limitações](#-limitações)

## 🎯 O problema

Quem presta o mesmo serviço para vários clientes repete no portal, nota após nota, quase os mesmos cliques. Só quatro informações mudam:

| Muda em cada nota (planilha) | É sempre igual (`config.ini`) |
|---|---|
| Data de competência | Município da prestação |
| CNPJ do tomador | Código de tributação nacional |
| Descrição do serviço | Código NBS |
| Valor | Regime do Simples Nacional |

## 🔄 Como funciona

O robô abre um navegador visível e faz o que uma pessoa faria:

```mermaid
flowchart TD
    A([Início]) --> B[Lê config.ini e notas.xlsx]
    B --> C[Faz login com CNPJ e senha]
    C --> D[Mostra a lista de notas]
    D --> E{Você digitou EMITIR?}
    E -- Não --> Z([Fim sem emitir])
    E -- Sim --> F[1. Tela Pessoas<br/>data e CNPJ do tomador]
    F --> G[2. Tela Serviço<br/>município, código, NBS, descrição]
    G --> H[3. Tela Valores<br/>valor do serviço]
    H --> I{Valor da conferência<br/>bate com a planilha?}
    I -- Não --> X[Salva o erro e<br/>passa para a próxima]
    I -- Sim --> J[Clica em Emitir NFS-e]
    J --> K[Registra em controle.json]
    K --> L{Há mais notas?}
    X --> L
    L -- Sim --> M[Clica em Nova NFS-e] --> F
    L -- Não --> N([Fim: mostra o resumo])
```

## 🛠️ Como foi feito

1. **Primeira ideia: API oficial.** Exige certificado digital A1, que não estava disponível.
2. **Solução: automatizar o navegador.** Capturas de tela do portal mostraram quais campos eram preenchidos.
3. **Ajustes com o uso real**, como os da tabela abaixo.

| Problema encontrado | Solução |
|---|---|
| O Excel apagava o zero inicial do CNPJ | Planilha modelo com células em formato de texto |
| O download do PDF é protegido por CAPTCHA | O robô só emite; o PDF é baixado manualmente |
| Clicava no "Nova NFS-e" do menu, e não no botão da tela | Uso do identificador único do botão |

### Tecnologias

| Ferramenta | Para que serve |
|---|---|
| **Python** | Linguagem do programa |
| **Playwright** | Controla o navegador (Chromium) |
| **pandas** e **openpyxl** | Leem e criam a planilha |
| **configparser** | Lê o `config.ini` |

### Arquivos

```
📁 projeto
├── 🐍 emissor_web.py       o programa
├── ⚙️ config.exemplo.ini   modelo de configuração
├── 📋 requirements.txt     bibliotecas necessárias
├── ▶️ instalar.bat         instala tudo
├── ▶️ criar_planilha.bat   gera a planilha modelo
├── ▶️ ensaio.bat           preenche sem emitir
└── ▶️ emitir.bat           emite as notas
```

### Por dentro do código

| Função | O que faz |
|---|---|
| `ler_planilha` | Lê e valida CNPJ, valor, data e descrição |
| `entrar` | Faz o login |
| `preencher` | Preenche as três telas e confere o valor |
| `emitir` | Clica em emitir e espera a confirmação |
| `nova_nota` | Volta ao início para a próxima nota |
| `processar` | Controla a fila, o registro e os erros |

## 💻 Como instalar e usar no Windows

Usa Linux? Vá para a [seção do Linux](#-como-instalar-e-usar-no-linux).

### 📥 Passo 1: instalar o Python

Baixe o Python 3.10 ou mais novo em [python.org/downloads](https://www.python.org/downloads/) e marque **"Add python.exe to PATH"** na instalação. Para conferir, abra o Prompt de Comando:

```bat
py --version
```

### 📦 Passo 2: baixar o projeto e instalar

No GitHub, clique em **Code → Download ZIP** e extraia. Abra a pasta extraída, digite `cmd` na barra de endereço do Explorador, aperte Enter e rode:

```bat
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m playwright install chromium
```

### ⚙️ Passo 3: configurar

Faça uma cópia de `config.exemplo.ini` com o nome `config.ini` e edite no Bloco de Notas:

```ini
[acesso]
documento = 00.000.000/0000-00   ; seu CNPJ
senha =                          ; em branco = o programa pergunta

[servico]
municipio = Mossoró
codigo_servico = 07.10.02
nbs = 118031000
regime_sn = 1
```

> 💡 Os valores de `[servico]` são um exemplo (limpeza). Use os do **seu** serviço, como aparecem em uma nota que você já emitiu. Na dúvida, pergunte ao seu contador.

### 📊 Passo 4: preencher a planilha

Dê dois cliques em `criar_planilha.bat`, abra o `notas.xlsx` e coloque uma nota por linha:

| data | cnpj_tomador | descricao | valor |
|---|---|---|---|
| 26/12/2026 | 00.000.000/0000-00 | LIMPEZA DA PISCINA REF. DEZEMBRO/2026 | 500,00 |
| 26/12/2026 | 11.111.111/1111-11 | LIMPEZA DA PISCINA REF. DEZEMBRO/2026 | 750,00 |

Apague a linha de exemplo, salve e **feche o Excel**. Se a data ficar em branco, vale a data de hoje.

### 🧪 Passo 5: ensaio (não emite nada)

Dê dois cliques em `ensaio.bat`. O robô preenche tudo e para na tela de conferência. Revise os dados e aperte **Enter** na janela preta para passar à próxima. **Não feche o navegador.**

### ✅ Passo 6: emitir

Dê dois cliques em `emitir.bat`, confira a lista e digite `EMITIR`. No final aparece o resumo:

```
Fim: 2 emitida(s), 0 com erro.
```

Os PDFs (DANFSe) podem ser baixados no portal, em **NFS-e emitidas**.

## 🐧 Como instalar e usar no Linux

Os arquivos `.bat` são só do Windows. No Linux, tudo é feito pelo terminal.

> As instruções abaixo ainda não foram testadas em uma máquina Linux com o portal real. Faça o ensaio antes de emitir.

### 📥 Passo 1: instalar o Python

| Distribuição | Comando |
|---|---|
| Arch, Omarchy, Manjaro | `sudo pacman -S --needed python chromium` |
| Ubuntu, Debian, Mint | `sudo apt install python3 python3-venv` |
| Fedora | `sudo dnf install python3` |

### 📦 Passo 2: baixar o projeto e instalar

No GitHub, clique em **Code → Download ZIP**, extraia, abra o terminal dentro da pasta e rode:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
```

- **Ubuntu ou Debian:** se faltarem bibliotecas do sistema, rode `.venv/bin/python -m playwright install --with-deps chromium`.
- **Arch e derivados:** pode aparecer um aviso de sistema não suportado oficialmente. Continue e não use `--with-deps`.

### ⚙️ Passo 3: configurar

```bash
cp -n config.exemplo.ini config.ini
nano config.ini
```

Preencha como explicado no [passo 3 do Windows](#️-passo-3-configurar). Para salvar no `nano`: Ctrl+O, Enter e Ctrl+X.

### ▶️ Passo 4: usar

| O que fazer | Comando |
|---|---|
| Criar a planilha | `.venv/bin/python emissor_web.py --criar-modelo` |
| Ensaiar (não emite) | `.venv/bin/python emissor_web.py --ensaio` |
| Emitir as notas | `.venv/bin/python emissor_web.py` |

Preencha o `notas.xlsx` no LibreOffice, mantenha o formato `.xlsx` e feche o arquivo antes de executar.

> ⚠️ **Vindo do Windows?** Copie também a pasta `notas_emitidas`. É o registro que impede emitir a mesma nota duas vezes.

### 🌐 Se o navegador não abrir

Instale o Chromium da sua distribuição e, no `emissor_web.py`, troque:

```python
navegador = p.chromium.launch(headless=False, slow_mo=100)
```

por (confira o caminho com `which chromium`):

```python
navegador = p.chromium.launch(executable_path="/usr/bin/chromium", headless=False, slow_mo=100)
```

## 🛡️ Segurança contra nota duplicada

O arquivo `notas_emitidas/controle.json` guarda o que já foi feito:

| Situação | O que acontece ao rodar de novo |
|---|---|
| `EMITIDA` | A nota é pulada |
| `EMITINDO` (não houve confirmação) | A nota é pulada e você é avisado para conferir no portal |
| Sem registro | A nota é emitida |

A nota é reconhecida por **CNPJ + mês + valor + descrição**. Não apague o `controle.json`.

## 🔧 Problemas comuns

| Mensagem ou sintoma | Solução |
|---|---|
| `Python não foi encontrado` | Use `py` no lugar de `python`, como no passo 2 |
| `No such file: requirements.txt` | O Prompt não está na pasta do projeto |
| `confira cnpj_tomador (14 dígitos)` | Formate a célula como texto e recupere o zero inicial |
| `O portal não avançou` | Leia a mensagem e revise os dados da linha |
| Outro `ERRO` | Veja os arquivos em `notas_emitidas/erros` |

Antes de repetir uma nota que deu erro, **confira no portal se ela já saiu**.

## 🚧 Limitações

- Não baixa o PDF.
- Atende tomador com **CNPJ** e um único tipo de serviço por configuração.
- Não preenche descontos, retenções ou outros tributos.
- Se o portal mudar de aparência, o código pode precisar de ajustes.

## 🔒 Antes de publicar ou compartilhar

Nunca envie ao GitHub `config.ini`, planilhas ou a pasta `notas_emitidas`: há dados de clientes, e os arquivos de erro `.html` contêm dados da sua sessão. O `.gitignore` deste projeto já bloqueia esses itens quando você usa o `git`. **No envio manual pelo site, o `.gitignore` não protege**, então selecione os arquivos com cuidado.
