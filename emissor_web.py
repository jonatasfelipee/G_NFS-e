"""Emite NFS-e no Emissor Nacional pelo navegador, com CNPJ e senha.

    python emissor_web.py --criar-modelo   cria a planilha
    python emissor_web.py --ensaio         preenche até a conferência, sem emitir
    python emissor_web.py                  emite todas as notas da planilha
"""

import argparse
import configparser
import json
import re
from datetime import datetime
from decimal import Decimal
from getpass import getpass
from pathlib import Path

import pandas as pd
from playwright.sync_api import Page, sync_playwright

URL = "https://www.nfse.gov.br/EmissorNacional"
COLUNAS = ["data", "cnpj_tomador", "descricao", "valor"]


# ---------------------------------------------------------------- dados

def texto(valor) -> str:
    return "" if valor is None or pd.isna(valor) else str(valor).strip()


def digitos(valor) -> str:
    return re.sub(r"\D", "", re.sub(r"\.0$", "", texto(valor)))


def dinheiro(valor) -> str:
    """'1500', '1500.00' ou '1.500,00' -> '1.500,00'."""
    t = texto(valor).replace("R$", "").replace(" ", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        raise ValueError(f"Valor ambíguo '{t}'. Escreva com centavos, ex.: 1.500,00")
    if not re.fullmatch(r"\d+(\.\d+)?", t) or Decimal(t) == 0:
        raise ValueError(f"Valor inválido: '{texto(valor)}'")
    return f"{Decimal(t):,.2f}".translate(str.maketrans(",.", ".,"))


def data_br(valor) -> str:
    t = texto(valor)
    if not t:
        return datetime.now().strftime("%d/%m/%Y")
    if "/" in t:
        return datetime.strptime(t, "%d/%m/%Y").strftime("%d/%m/%Y")
    return datetime.strptime(t[:10], "%Y-%m-%d").strftime("%d/%m/%Y")


def ler_planilha(caminho: Path) -> list[dict]:
    notas, chaves = [], set()
    for indice, linha in pd.read_excel(caminho, dtype=str).dropna(how="all").iterrows():
        nota = {
            "linha": indice + 2,
            "doc": digitos(linha["cnpj_tomador"]),
            "valor": dinheiro(linha["valor"]),
            "descricao": texto(linha["descricao"]),
            "competencia": data_br(linha["data"]),
        }
        if len(nota["doc"]) != 14 or not nota["descricao"]:
            raise ValueError(f"Linha {nota['linha']}: confira cnpj_tomador (14 dígitos) e descricao.")
        # Identifica a nota para nunca emitir a mesma duas vezes
        nota["chave_controle"] = "|".join([nota["doc"], nota["competencia"][3:], nota["valor"],
                                           nota["descricao"]])
        if nota["chave_controle"] in chaves:
            raise ValueError(f"Linha {nota['linha']} repetida na planilha.")
        chaves.add(nota["chave_controle"])
        notas.append(nota)
    return notas


# ---------------------------------------------------------------- campos do portal

def esperar(page: Page, ms: int = 800):
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(ms)


def digitar(page: Page, campo: str, valor: str):
    elemento = page.locator(f"#{campo}")
    elemento.click()
    elemento.fill("")
    elemento.press_sequentially(valor, delay=30)
    elemento.press("Tab")
    esperar(page)
    if digitos(elemento.input_value()) != digitos(valor):
        raise ValueError(f"O portal não aceitou o campo {campo}: '{elemento.input_value()}'")


def marcar(page: Page, nome: str, valor: str):
    """Marca um botão de opção, se ele existir na tela."""
    opcao = page.locator(f'input[name="{nome}"][value="{valor}"]').first
    if not opcao.count() or opcao.is_checked() or opcao.is_disabled():
        return  # já marcado ou travado pelo portal
    rotulo = page.locator(f'label:has(input[name="{nome}"][value="{valor}"])').first
    if rotulo.count() and rotulo.is_visible():
        rotulo.click()
    elif opcao.is_visible():
        opcao.check()
    else:
        return  # bloco escondido pelo portal: não se aplica a esta nota
    esperar(page)


def escolher(page: Page, campo: str, valor: str):
    """Define um <select> do portal (mesmo quando há um componente por cima)."""
    if not page.locator(f"#{campo}").count():
        raise ValueError(f"Campo {campo} não encontrado na tela.")
    # A lista pode demorar a carregar depois da escolha anterior
    page.wait_for_function("""([id, v]) => [...document.getElementById(id).options]
        .some(o => o.value === v || o.text.startsWith(v + ' '))""", arg=[campo, valor], timeout=20000)
    achou = page.evaluate("""([id, valor]) => {
        const s = document.getElementById(id);
        const o = [...s.options].find(o => o.value === valor || o.text.startsWith(valor + ' '));
        if (!o) return false;
        s.value = o.value;
        if (window.jQuery) window.jQuery(s).trigger('change').trigger('chosen:updated');
        else s.dispatchEvent(new Event('change', {bubbles: true}));
        return true;
    }""", [campo, valor])
    if not achou:
        raise ValueError(f"Opção '{valor}' não existe no campo {campo}.")
    esperar(page)


def pesquisar(page: Page, campo: str, busca: str):
    """Campo com pesquisa (Select2): digita e clica na opção que contém o texto."""
    page.locator(f"#{campo} + span.select2-container").click()
    page.locator(".select2-search__field").last.fill(busca)
    opcao = page.locator(".select2-results__option").filter(has_text=busca).first
    opcao.wait_for()
    opcao.click()
    esperar(page)


def avancar(page: Page, proxima: str):
    page.locator('button:has-text("Avançar"), a:has-text("Avançar")').first.click()
    try:
        page.wait_for_url(f"**/DPS/{proxima}**", timeout=30000)
    except Exception:
        erros = page.locator(".field-validation-error, .validation-summary-errors, .alert-danger")
        mensagens = "; ".join(t.strip() for t in erros.all_inner_texts() if t.strip())
        raise ValueError(f"O portal não avançou: {mensagens or 'sem mensagem de erro'}")
    esperar(page)


# ---------------------------------------------------------------- etapas

def entrar(page: Page, documento: str, senha: str):
    page.goto(f"{URL}/Login")
    page.fill("#Inscricao", documento)
    page.fill("#Senha", senha)
    page.locator('button:has-text("Entrar")').first.click()
    esperar(page)
    if "/Login" in page.url:
        input("O login não passou. Termine no navegador e pressione ENTER aqui... ")
        if "/Login" in page.url:
            raise SystemExit("Login não realizado. Confira CNPJ e senha.")


def preencher(page: Page, nota: dict, cfg: dict) -> str:
    """Preenche as três telas como no modelo e para na conferência. Devolve o nome do tomador."""
    # Tela Pessoas
    if "/DPS/Pessoas" not in page.url:
        page.goto(f"{URL}/DPS/Pessoas")
    esperar(page)
    digitar(page, "DataCompetencia", nota["competencia"])
    marcar(page, "PreencherInfoIBSCBS", "0")          # IBS/CBS: Não
    marcar(page, "TipoEmitente", "1")                 # Prestador/Fornecedor
    if page.locator("#SimplesNacional_RegimeApuracaoTributosSN").count():
        escolher(page, "SimplesNacional_RegimeApuracaoTributosSN", cfg["regime_sn"])
    marcar(page, "Tomador.LocalDomicilio", "1")       # Brasil
    digitar(page, "Tomador_Inscricao", nota["doc"])
    page.wait_for_function("document.querySelector('#Tomador_Nome').value !== ''", timeout=30000)
    tomador = page.input_value("#Tomador_Nome")
    avancar(page, "Servico")

    # Tela Serviço
    pesquisar(page, "LocalPrestacao_CodigoMunicipioPrestacao", cfg["municipio"])
    pesquisar(page, "ServicoPrestado_CodigoTributacaoNacional", cfg["codigo_servico"])
    marcar(page, "ServicoPrestado.HaExportacaoImunidadeNaoIncidencia", "0")  # Não
    escolher(page, "ServicoPrestado_CodigoNBS", cfg["nbs"])
    page.fill("#ServicoPrestado_Descricao", nota["descricao"])
    avancar(page, "Tributacao")

    # Tela Valores (descontos, ajuste de base e outros tributos ficam em branco)
    digitar(page, "Valores_ValorServico", nota["valor"])
    for nome in ("ISSQN.HaSuspensao", "ISSQN.HaRetencao", "ISSQN.HaBeneficioMunicipal"):
        marcar(page, nome, "0")                       # Não
    page.get_by_text("Não informar nenhum valor estimado").click()
    esperar(page)
    avancar(page, "EmitirNFSe")

    if nota["valor"] not in page.inner_text("body"):
        raise ValueError("O valor da tela de conferência não bate com a planilha.")
    return tomador


def emitir(page: Page) -> str:
    """Clica em 'Emitir NFS-e', espera a tela de sucesso e devolve a chave de acesso."""
    page.locator("#btnProsseguir").click()
    page.locator("#btnNovaNFSe").wait_for(timeout=90000)
    link = page.locator("#btnVisualizar")
    return link.get_attribute("href").rstrip("/").split("/")[-1] if link.count() else ""


def nova_nota(page: Page):
    """Clica no botão 'Nova NFS-e' da tela de sucesso."""
    page.locator("#btnNovaNFSe").click()
    page.wait_for_url("**/DPS/Pessoas**")


# ---------------------------------------------------------------- fluxo

def processar(page: Page, notas: list[dict], cfg: dict, ensaio: bool):
    saida: Path = cfg["saida"]
    saida.mkdir(parents=True, exist_ok=True)
    arquivo = saida / "controle.json"
    controle = json.loads(arquivo.read_text("utf-8")) if arquivo.exists() else {}

    def gravar():
        arquivo.write_text(json.dumps(controle, ensure_ascii=False, indent=1), "utf-8")

    pendentes = []
    for nota in notas:
        status = controle.get(nota["chave_controle"], {}).get("status")
        rotulo = f"linha {nota['linha']} - CNPJ {nota['doc']} - R$ {nota['valor']}"
        if status == "EMITIDA":
            print(f"{rotulo}: já emitida, será pulada.")
        elif status == "EMITINDO":
            print(f"{rotulo}: ATENÇÃO, tentativa anterior não confirmada. Veja no portal; será pulada.")
        else:
            print(f"{rotulo}: a emitir")
            pendentes.append(nota)

    if not ensaio and pendentes and cfg["confirmar"]:
        print(f"\n{len(pendentes)} nota(s) serão emitidas em sequência, sem novas perguntas.")
        if input("Confira a lista e digite EMITIR: ").strip().upper() != "EMITIR":
            print("Cancelado. Nada foi emitido.")
            return

    emitidas, falhas = 0, 0
    for nota in pendentes:
        print(f"\nlinha {nota['linha']} - CNPJ {nota['doc']} - R$ {nota['valor']}")
        try:
            tomador = preencher(page, nota, cfg)
            if ensaio:
                input("   Ensaio: confira a tela (sem fechar o navegador) e pressione ENTER ")
                continue
            # Grava ANTES do clique: se cair a internet, não emite em duplicidade
            registro = {"status": "EMITINDO", "nome": tomador}
            controle[nota["chave_controle"]] = registro
            gravar()
            registro["chave"] = emitir(page)
            registro.update(status="EMITIDA", emissao=datetime.now().isoformat())
            gravar()
            emitidas += 1
            print(f"   emitida para {tomador}")
            if nota is not pendentes[-1]:
                try:
                    nova_nota(page)
                except Exception:
                    pass  # a nota já saiu; preencher() abre a tela da próxima
        except Exception as erro:
            falhas += 1
            if page.is_closed():
                print("   O navegador foi fechado. Rode novamente sem fechá-lo.")
                break
            pasta = saida / "erros"
            pasta.mkdir(exist_ok=True)
            base = pasta / f"linha{nota['linha']}_{datetime.now():%Y%m%d_%H%M%S}"
            base.with_suffix(".txt").write_text(str(erro), "utf-8")
            page.screenshot(path=f"{base}.png", full_page=True)
            base.with_suffix(".html").write_text(page.content(), "utf-8")
            print(f"   ERRO: {erro}\n   Tela salva em {base}.png")
    if not ensaio:
        print(f"\nFim: {emitidas} emitida(s), {falhas} com erro.")


def ler_config(caminho: Path) -> dict:
    if not caminho.exists():
        raise SystemExit(f"Não encontrei {caminho}")
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(caminho, encoding="utf-8-sig")
    cfg = {chave: valor.strip() for secao in ini.sections() for chave, valor in ini[secao].items()}
    cfg["documento"] = digitos(cfg["documento"])
    cfg["confirmar"] = cfg["confirmar_cada_nota"].lower() != "nao"
    cfg["planilha"] = caminho.parent / cfg["planilha"]
    cfg["saida"] = caminho.parent / cfg["pasta_saida"]
    return cfg


def criar_modelo(destino: Path):
    if destino.exists():
        raise SystemExit(f"{destino.name} já existe; não vou sobrescrever.")
    from openpyxl import Workbook
    pasta = Workbook()
    aba = pasta.active
    aba.append(COLUNAS)
    aba.append([datetime.now().strftime("%d/%m/%Y"), "00.000.000/0000-00",
                "MANUTENÇÃO DA PISCINA REFERENTE AO MÊS DE DEZEMBRO/2026", "6.666,66"])
    for linha in aba.iter_rows(min_row=1, max_row=300, max_col=len(COLUNAS)):
        for celula in linha:
            celula.number_format = "@"
    for letra, largura in zip("ABCD", (14, 22, 65, 14)):
        aba.column_dimensions[letra].width = largura
    pasta.save(destino)
    print(f"Planilha criada: {destino}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--criar-modelo", action="store_true")
    parser.add_argument("--ensaio", action="store_true")
    args = parser.parse_args()
    cfg = ler_config(Path(__file__).resolve().with_name("config.ini"))
    if args.criar_modelo:
        return criar_modelo(cfg["planilha"])

    notas = ler_planilha(cfg["planilha"])
    senha = cfg["senha"] or getpass("Senha do Emissor Nacional (não aparece ao digitar): ")
    with sync_playwright() as p:
        navegador = p.chromium.launch(headless=False, slow_mo=100)
        page = navegador.new_context(locale="pt-BR").new_page()
        page.on("dialog", lambda dialogo: dialogo.accept())
        entrar(page, cfg["documento"], senha)
        processar(page, notas, cfg, args.ensaio)
        navegador.close()


if __name__ == "__main__":
    main()
