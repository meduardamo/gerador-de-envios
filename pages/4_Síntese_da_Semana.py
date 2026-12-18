from __future__ import annotations

import datetime as dt
import hashlib
import html as _html
import json
import re
import os
from pathlib import Path
from zoneinfo import ZoneInfo

import gspread
import streamlit as st
from google.oauth2.service_account import Credentials

import sintese_semana_core as ss
import sintese_compartilhada as comp
import sintese_educacao_pagina as edu
import importlib
from urllib.parse import unquote

# o Streamlit Cloud às vezes mantém o módulo velho depois de um push; recarrega a cada rodada
ss = importlib.reload(ss)
comp = importlib.reload(comp)
edu = importlib.reload(edu)


from base_pagina import exigir_login, iniciar
from estilo_paginas import cabecalho, esc, vazio
from estilo_paginas import chip as _chip, secao as _secao

iniciar("Síntese da Semana")

st.markdown("""<style>
.block-container, [data-testid="stMainBlockContainer"] { max-width: 1320px !important; padding: 1.8rem 2.5rem 4rem !important; background: #F4F3EF; }

/* botões: contorno neutro; a ação principal da etapa em vinho cheio */
[data-testid="stButton"] button, [data-testid="stDownloadButton"] > button, [data-testid="stPopover"] > div > button,
[data-testid="stPopover"] button[kind] {
    border-radius: 8px !important; border: 1px solid #DADAD4 !important; background: #fff !important;
    color: #192D4E !important; font-weight: 600 !important; letter-spacing: 0 !important; text-transform: none !important;
    padding: 6px 14px !important; min-height: 36px !important; box-shadow: none !important; transition: border-color .15s, background .15s; }
[data-testid="stButton"] button p, [data-testid="stDownloadButton"] button p, [data-testid="stPopover"] button p { font-size: 13px !important; font-weight: 600 !important; }
[data-testid="stButton"] button:hover, [data-testid="stDownloadButton"] > button:hover, [data-testid="stPopover"] button:hover { border-color: #192D4E !important; }
button[kind="primary"], [data-testid="stBaseButton-primary"] { background: #962E4D !important; border-color: #962E4D !important; color: #fff !important; }
button[kind="primary"] p, [data-testid="stBaseButton-primary"] p { color: #fff !important; }
button[kind="primary"]:hover, [data-testid="stBaseButton-primary"]:hover { background: #7A2640 !important; border-color: #7A2640 !important; }

/* rótulo de campo como nos painéis de transição e apuração */
[data-testid="stWidgetLabel"] p { font-size: 0.72rem !important; font-weight: 600 !important; letter-spacing: .04em !important;
    text-transform: uppercase !important; color: #4E5A6E !important; }
[data-testid="stDateInput"] div[data-baseweb="input"] { background: #fff !important; border: 1px solid #DADAD4 !important; border-radius: 8px !important; }
label:has(input[role="switch"]:checked) > div:first-of-type { background-color: #962E4D !important; }
[data-testid="stCheckbox"] [data-testid="stWidgetLabel"] p, [data-testid="stToggle"] [data-testid="stWidgetLabel"] p,
label:has(input[role="switch"]) p { text-transform: none !important; letter-spacing: 0 !important; font-size: 13px !important;
    font-weight: 500 !important; color: #192D4E !important; }
[data-testid="stFileUploaderDropzone"] { background: #fff !important; border: 1px dashed #B9B5AA !important; border-radius: 8px !important; }
/* campo de envio em português (o Streamlit só escreve em inglês) */
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p { font-size: 0 !important; }
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after { content: "Enviar arquivo"; font-size: 14px; }
[data-testid="stFileUploaderDropzoneInstructions"] span { font-size: 0 !important; }
[data-testid="stFileUploaderDropzoneInstructions"] span::after { content: "Arraste aqui ou clique, até 200 MB"; font-size: 13px; }
.st-key-sint_div_arq [data-testid="stFileUploaderDropzoneInstructions"] span::after, div[class*="st-key-sint_div_arq_"] [data-testid="stFileUploaderDropzoneInstructions"] span::after { content: "Arraste aqui ou clique: Word ou PDF, até 200 MB"; }
div[class*="st-key-xls_"] [data-testid="stFileUploaderDropzoneInstructions"] span::after { content: "Arraste aqui ou clique: XLSX ou CSV, até 200 MB"; }

/* cabeçalho */
.st-key-sx_barra { align-items: flex-end; gap: 28px !important; margin-bottom: 6px; }
/* data por extenso no meio da altura da caixa de Semana (o -16px do markdown é compensado) */
.sx-periodo { font-size: 15px; font-weight: 700; color: #192D4E; white-space: nowrap; height: 36px; margin-bottom: 17px; display: flex; align-items: center; }
.st-key-sx_barra [data-testid="stElementContainer"]:has([data-testid="stCheckbox"]) { margin-bottom: 6px; }

/* régua das três etapas */
.eg-etapas { display: grid; grid-template-columns: repeat(3, 1fr); background: #fff; border: 1px solid #DADAD4; border-radius: 8px; margin: 10px 0 4px; }
.eg-etapa { display: flex; gap: 12px; padding: 14px 18px; align-items: flex-start; }
.eg-etapa + .eg-etapa { border-left: 1px solid #DADAD4; }
.eg-etapa .m { flex: 0 0 26px; height: 26px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 12px; font-weight: 800; }
.eg-etapa .r { font-size: 13.5px; font-weight: 700; color: #111; line-height: 1.3; }
.eg-etapa .d { font-size: 12px; color: #4A4A4A; margin-top: 3px; line-height: 1.4; }
@media (max-width: 820px) { .eg-etapas { grid-template-columns: 1fr; } .eg-etapa + .eg-etapa { border-left: 0; border-top: 1px solid #DADAD4; } }

/* título de seção: quadrado de cor, nome, contagem e (i) */
[data-testid="stTabs"], [data-baseweb="tab-panel"] { overflow: visible !important; }
.eg-explica, p.eg-explica { color: #4A4A4A !important; font-size: 13px !important; line-height: 1.5 !important; margin: 0 0 10px !important; }
.eg-explica a { color: #962E4D; }

/* faixa de resumo */
.eg-resumo { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 18px; background: #fff; border: 1px solid #DADAD4; border-radius: 8px;
    padding: 11px 16px; font-size: 13px; color: #4A4A4A; margin: 10px 0 8px; }
.eg-resumo b { color: #192D4E; font-size: 16px; font-weight: 800; margin-right: 3px; font-variant-numeric: tabular-nums; }
.eg-resumo .sep { color: #D5D2CA; }
.eg-resumo .alerta b { color: #B4532A; }

/* clientes em pílula; a escolhida em marinho */
[data-testid="stButtonGroup"] button { border: 1px solid #DADAD4 !important; border-radius: 999px !important; background: #fff !important; box-shadow: none !important;
    padding: 4px 14px !important; min-height: 34px; }
[data-testid="stButtonGroup"] button p { font-size: 12.5px !important; font-weight: 500 !important; color: #192D4E !important; }
[data-testid="stButtonGroup"] button[aria-pressed="true"], [data-testid="stButtonGroup"] button[aria-checked="true"], [data-testid="stButtonGroup"] button[kind="pillsActive"] {
    background: #192D4E !important; border-color: #192D4E !important; }
[data-testid="stButtonGroup"] button[aria-pressed="true"] p, [data-testid="stButtonGroup"] button[aria-checked="true"] p, [data-testid="stButtonGroup"] button[kind="pillsActive"] p {
    color: #fff !important; font-weight: 600 !important; }

/* abas dos clientes: filete vinho na escolhida */
[data-testid="stTabs"] [role="tablist"] { border-bottom: 1px solid #DADAD4 !important; gap: 0 !important; }
[data-testid="stTabs"] [role="tab"] { padding: 10px 18px 9px !important; border-bottom: 2px solid transparent !important; background: transparent !important; border-radius: 0 !important; }
[data-testid="stTabs"] [role="tab"] p { font-size: 13px !important; font-weight: 500 !important; color: #4A4A4A !important; }
[data-testid="stTabs"] [role="tab"][aria-selected="true"] { border-bottom-color: #962E4D !important; }
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p { color: #192D4E !important; font-weight: 700 !important; }
[data-testid="stTabs"] div[data-baseweb="tab-highlight"], [data-testid="stTabs"] .react-aria-SelectionIndicator { background-color: #962E4D !important; }

/* números do cliente */
.eg-nums { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 16px 0 0; }
@media (max-width: 820px) { .eg-nums { grid-template-columns: repeat(2, minmax(0, 1fr)); } }

/* itens (bullet, proposição, movimentação, ato): bloco branco com a chave à direita */
div[class*="st-key-it_"] { background: #fff; border: 1px solid #DADAD4; border-radius: 8px; padding: 14px 18px; margin-bottom: 8px; gap: .35rem; transition: border-color .15s; }
div[class*="st-key-it_"]:hover { border-color: #B9B5AA; }
div[class*="st-key-it_"]:has(input[role="switch"]:not(:checked)) { background: #F7F6F2; }
div[class*="st-key-it_"] [data-testid="stMarkdownContainer"], div[class*="st-key-it_"] [data-testid="stMarkdown"] { margin-bottom: 0 !important; }
div[class*="st-key-ac_"] [data-testid="stPopover"] button { padding: 2px 10px !important; min-height: 30px !important; }
div[class*="st-key-ac_"] [data-testid="stPopover"] button p { font-size: 12px !important; }
[data-testid="stPopoverBody"] { width: min(640px, 90vw) !important; max-width: none !important; }
.sx-fora { opacity: .5; }
.sx-fora .sx-h a { text-decoration: line-through !important; }
.sx-top { display: flex; flex-wrap: wrap; gap: 6px; margin: 0 0 7px; }
p.sx-h { font-size: 15px !important; line-height: 1.45 !important; margin: 0 0 4px !important; font-weight: 700; }
.sx-h a, .sx-h a:visited { color: #192D4E !important; text-decoration: none !important; }
.sx-h a:hover { color: #962E4D !important; text-decoration: underline !important; text-underline-offset: 3px; }
.sx-h .teor { font-size: 12px; font-weight: 600; margin-left: 8px; }
.sx-h .teor a { color: #962E4D !important; }
p.sx-txt { font-size: 14px !important; line-height: 1.6 !important; color: #222 !important; margin: 0 !important; }
p.sx-ementa { font-size: 13px !important; line-height: 1.55 !important; color: #3A3A3A !important; margin: 0 !important; }
p.sx-and { font-size: 13px !important; line-height: 1.55 !important; color: #111 !important; margin: 8px 0 0 !important; padding: 8px 12px; background: #F7F6F2; border-radius: 6px; }
.sx-and span { display: block; font-size: 10.5px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: #4E5A6E; margin-bottom: 2px; }
p.sx-meta { font-size: 12px !important; color: #6A6A66 !important; margin: 7px 0 0 !important; line-height: 1.5 !important; }
p.sx-meta a, p.sx-txt a, p.sx-ementa a { color: #962E4D !important; }
p.sx-quem { font-size: 11.5px !important; color: #8A6A2E !important; margin: 7px 0 0 !important; line-height: 1.4 !important; }
div[class*="st-key-nt_"] { margin: 20px 0 8px; gap: .45rem; }
div[class*="st-key-nt_"] [data-testid="stMarkdownContainer"], div[class*="st-key-nt_"] [data-testid="stMarkdown"] { margin-bottom: 0 !important; }
div[class*="st-key-nt_"] [data-testid="stButtonGroup"] button { min-height: 26px !important; padding: 2px 12px !important; }
div[class*="st-key-nt_"] [data-testid="stButtonGroup"] button p { font-size: 12px !important; }
p.sx-not { font-size: 13.5px !important; font-weight: 600; color: #192D4E !important; margin: 0 !important; line-height: 1.4 !important; }
p.sx-not a { color: #192D4E !important; }
p.sx-semcli { font-size: 12px !important; color: #6A6A66 !important; margin: 0 !important; }
.st-key-sx_visao { margin: 10px 0 4px; }
.st-key-sx_vigia { background: #FFF8E8; border: 1px solid #EAD9B0; border-radius: 8px; padding: 6px 12px; margin: 6px 0; }

/* expansores (notícias por seção, planilha do DataPolicy) */
[data-testid="stExpander"] details { border: 1px solid #DADAD4 !important; border-radius: 8px !important; background: #fff !important; }
[data-testid="stExpander"] summary p { font-size: 13px !important; font-weight: 600 !important; color: #192D4E !important; }
.st-key-sb_falha [data-testid="stExpander"] details { border-color: #E8C9B5 !important; background: #FBF4EF !important; }
.st-key-sb_falha summary p { color: #B4532A !important; }

/* entregas: uma linha por cliente */
.st-key-sx_entregas { background: #fff; border: 1px solid #DADAD4; border-radius: 8px; padding: 4px 18px; gap: 0 !important; margin-top: 12px; }
div[class*="st-key-lin_"] { border-bottom: 1px solid #ECEBE6; padding: 10px 0; }
div[class*="st-key-lin_"]:last-child { border-bottom: 0; }
.st-key-lin_cab { padding: 10px 0 8px !important; border-bottom: 2px solid #192D4E !important; }
.sx-th { font-size: 0.69rem; font-weight: 600; letter-spacing: .03em; text-transform: uppercase; color: #4E5A6E; }
.sx-cli { font-size: 14px; font-weight: 700; color: #192D4E; margin: 0; line-height: 1.3; }
.sx-cli span { display: block; font-size: 12px; font-weight: 500; color: #6A6A66; margin-top: 3px; }
.sx-anx-sub { font-size: 11.5px; font-weight: 500; color: #6E7787; margin-top: 5px; line-height: 1.2; }
.sx-sem-anx { display: flex; align-items: center; height: 32px; margin: 0; }
.sx-tag-vazio { background: #F1F3F5; color: #5C6779; font-size: 10.5px; font-weight: 600; padding: 0 8px; height: 24px; display: inline-flex; align-items: center; border-radius: 4px; border: 1px solid #D8DCE0; text-transform: uppercase; letter-spacing: .03em; }
div[class*="st-key-lin_"] [data-testid="stDownloadButton"] button, div[class*="st-key-lin_"] [data-testid="stPopover"] button { min-height: 32px !important; height: 32px !important; padding: 3px 12px !important; }
.st-key-sx_entregas [data-testid="stPopoverBody"], div[class*="st-key-lin_"] [data-testid="stPopoverBody"] { width: min(760px, 92vw) !important; }
.sx-email { font-size: 14px; line-height: 1.6; }
.sx-email h3 { font-size: 15px; color: #192D4E; margin: 14px 0 6px; }
.sx-nota, p.sx-nota { font-size: 12.5px !important; color: #4A4A4A !important; margin: 8px 0 0 !important; }
.st-key-sx_entregas [data-testid="stMarkdownContainer"], .st-key-sx_entregas [data-testid="stMarkdown"] { margin-bottom: 0 !important; }
</style>""", unsafe_allow_html=True)


# ========= LOGIN =========
authenticator = exigir_login()


# ========= DADOS =========
from concurrent.futures import ThreadPoolExecutor
from google import genai

LOGO_PATH = "logo_eixo_gov_magenta.png"
MODELO = Path("modelos/sintese_semana_modelo.docx")
MODELO_IDEC = Path("modelos/sintese_semana_modelo_idec.docx")
FONTES = Path("fontes")
GEMINI_API_KEY = (st.secrets.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY", "")).strip()
import gemini_config

GEMINI_MODEL = gemini_config.MODELO
LINKS_EDU_PASTA = (st.secrets.get("LINKS_EDUCACAO_FOLDER_ID") or os.getenv("LINKS_EDUCACAO_FOLDER_ID", "")).strip()
DOU_SHEET_ID = (st.secrets.get("DOU_CLIENTES_SHEET_ID") or os.getenv("DOU_CLIENTES_SHEET_ID", "")).strip()
AGENDA_SHEET_ID = (st.secrets.get("AGENDA_SHEET_ID") or os.getenv("AGENDA_SHEET_ID", "")).strip()
SS = st.session_state
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
# cor de cada bloco, a mesma no número do topo e no título da seção
COR = {"dest": "#962E4D", "novas": "#192D4E", "movs": "#4FA882", "dou": "#A96FAB"}


def _carregar_google_creds_dict():
    if "GOOGLE_SHEETS_CREDS" in st.secrets:
        return dict(st.secrets["GOOGLE_SHEETS_CREDS"])
    if "GOOGLE_CREDENTIALS_JSON" in st.secrets:
        raw = st.secrets["GOOGLE_CREDENTIALS_JSON"]
        return json.loads(raw) if isinstance(raw, str) else dict(raw)
    creds_json = os.getenv("GOOGLE_SHEETS_CREDS", "") or os.getenv("GOOGLE_CREDENTIALS_JSON", "")
    return json.loads(creds_json) if creds_json else None


@st.cache_resource
def _gc():
    creds = _carregar_google_creds_dict()
    if not creds:
        raise RuntimeError("Credencial do Google não configurada.")
    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    return gspread.authorize(Credentials.from_service_account_info(creds, scopes=scopes))


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _movs_da_semana(ini: dt.date, fim: dt.date, chave_lista: int):
    ws = _gc().open_by_key(AGENDA_SHEET_ID).worksheet(ss.ABA_ACOMP)
    return ss.movimentacoes_semana(ss.ler_acompanhadas(ws), ini, fim)


# ─── Rodada compartilhada (planilha da Agenda, abas "Síntese rodada" e "Síntese revisão") ───
COMP = bool(AGENDA_SHEET_ID)
WIDGETS = ("sb_", "sc_", "sd_", "sp_", "sm_", "cp_", "nb_", "ap_", "lk_", "au_")


@st.cache_resource
def _abas_comp():
    return comp.abas(_gc().open_by_key(AGENDA_SHEET_ID))


@st.cache_data(ttl=20, show_spinner=False)
def _rodada(semana: dt.date):
    return comp.ler_rodada(_abas_comp()[0], semana)


@st.cache_data(ttl=20, show_spinner=False)
def _revisao(semana: dt.date, versao: str):
    return comp.ler_revisao(_abas_comp()[1], semana, versao)


def _quem() -> str:
    login = st.session_state.get("name") or st.session_state.get("username") or ""
    nome = (SS.get("sx_quem") or "").strip()
    return f"{login} ({nome})" if nome else login


def _gravar(semana: dt.date, partes: dict, apagar: tuple = ()) -> bool:
    """Grava partes da rodada da semana para a equipe; falha vira aviso e a sessão segue."""
    if not COMP:
        return False
    try:
        comp.salvar_partes(_abas_comp()[0], semana, partes, _quem(), apagar)
        _rodada.clear()
        SS["_assinatura"] = None  # o vigia toma a rodada nova como base
        meta = SS.setdefault("sint_meta", {})
        for k in partes:
            meta[k] = (_quem(), comp.agora())
        for k in apagar:
            meta.pop(k, None)
        return True
    except Exception as e:  # noqa: BLE001
        st.warning(f"Não consegui gravar a rodada para a equipe ({type(e).__name__}: {e}). "
                   "O que está na tela continua valendo só para você.")
        return False


def _nova_versao() -> str:
    return comp.agora() + " " + comp.chave_de(_quem(), str(dt.datetime.now().timestamp()))[:4]


def _mudou(chave: str, semana: dt.date, versao: str | None):
    """Chave ou texto mudou: vai para a aba de revisão e a equipe vê na próxima atualização."""
    if not COMP or not versao or chave not in SS:
        return
    try:
        quando = comp.registrar(_abas_comp()[1], semana, versao, chave, SS[chave], _quem())
        SS.setdefault("_rev_aplicado", {})[chave] = quando
        _revisao.clear()
        SS["_assinatura"] = None
    except Exception as e:  # noqa: BLE001
        SS["_rev_erro"] = f"{type(e).__name__}: {e}"


def _aplicar_a_todos(c: str, i: int, b: dict, alvos: list[tuple[str, int]]):
    """Callback do Editar: o título e o texto deste bullet passam para os bullets da mesma notícia nos
    outros clientes (roda antes do script, então pode trocar o valor de campo já desenhado)."""
    vals = {"t": SS.get(f"sb_{c}_{i}_t", b["titulo"]), "x": SS.get(f"sb_{c}_{i}_x", b["texto"])}
    _gravar_iguais({f"sb_{c2}_{j}_{suf}": v for c2, j in alvos for suf, v in vals.items()}, len(alvos))


def _aplicar_audiencia(ka: str, a: dict, alvos: list[tuple[str, str]]):
    """O mesmo para a audiência: alvos são (cliente, chave do item) nos outros clientes que a recebem."""
    vals = {"t": SS.get(f"{ka}_t", a["titulo"]), "x": SS.get(f"{ka}_x", a["texto"])}
    _gravar_iguais({f"{k2}_{suf}": v for _, k2 in alvos for suf, v in vals.items()}, len(alvos))


def _gravar_iguais(novos: dict, n_clientes: int, aviso: str | None = None):
    SS.update(novos)
    SS.pop("sint_arquivos", None)
    SS.pop("sint_emails", None)
    versao = SS.get("sint_versao")
    if COMP and versao:
        try:
            quando = comp.registrar_varios(_abas_comp()[1], INI, versao, novos, _quem())
            SS.setdefault("_rev_aplicado", {}).update({k: quando for k in novos})
            _revisao.clear()
            SS["_assinatura"] = None
        except Exception as e:  # noqa: BLE001
            SS["_rev_erro"] = f"{type(e).__name__}: {e}"
    SS["_toast"] = aviso or f"Título e texto aplicados em {n_clientes} {'cliente' if n_clientes == 1 else 'clientes'}."


def _mudou_junto(chave: str, outras: list[str]):
    """Campo do card da vista por tema: o texto vale para todos os clientes do card."""
    v = SS.get(chave)
    _gravar_iguais({chave: v, **{k: v for k in outras}}, len(outras) + 1,
                   aviso=f"Mudança aplicada em {len(outras) + 1} clientes.")


def _sem_texto(noticias: list[dict]) -> list[dict]:
    """Notícias sem o corpo (só serve para gerar bullets; a rodada guarda o resto)."""
    return [{k: v for k, v in n.items() if k != "texto"} for n in noticias]


def _sem_conteudo(dou: dict) -> dict:
    return {c: [{k: v for k, v in a.items() if k != "conteudo"} for a in atos] for c, atos in dou.items()}


def _adotar(remoto: dict):
    """Troca o que está na sessão pela rodada gravada (de outra pessoa ou de outra aba)."""
    for k in ("sint_div", "sint_noticias", "sint_bullets", "sint_erros", "sint_dou", "sint_arquivos",
              "sint_emails", "sint_movs_xls", "_rev_aplicado", "sint_arquivo"):
        SS.pop(k, None)
    for k in [k for k in list(SS.keys()) if str(k).startswith(WIDGETS)]:
        del SS[k]
    v = (remoto.get("versao") or {}).get("valor")
    SS["sint_versao"] = v
    SS["sint_meta"] = {k: (r["por"], r["em"]) for k, r in remoto.items()}
    if v:
        mapa = {"divisao": "sint_div", "noticias": "sint_noticias", "bullets": "sint_bullets",
                "erros": "sint_erros", "dou": "sint_dou", "movs_xls": "sint_movs_xls"}
        for parte, chave in mapa.items():
            if parte in remoto:
                SS[chave] = remoto[parte]["valor"]
    SS["sint_upload_ver"] = SS.get("sint_upload_ver", 0) + 1  # esvazia o campo de arquivo


def secao(titulo: str, contagem: str = "", cor: str = "", info: str = "", menor: bool = False):
    _secao(titulo, contagem, cor, info, menor)


def chip(texto, tipo: str = "") -> str:
    return _chip(texto, "alerta" if tipo == "duvida" else tipo)


def _a(url: str, txt: str) -> str:
    return f'<a href="{esc(url)}" target="_blank">{esc(txt)}</a>' if url else esc(txt)


def plural(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def _ultima_mudanca(grupo: str) -> str:
    """'Lívia desligou, 19/11 10:32': a última linha da revisão entre as chaves do item."""
    rev = SS.get("_rev") or {}
    ult = max((r | {"k": k} for k, r in rev.items() if k == grupo or k.startswith(grupo + "_")),
              key=lambda r: r["n"], default=None)
    if not ult:
        return ""
    if isinstance(ult["valor"], bool):
        acao = "ligou" if ult["valor"] else "desligou"
    else:
        acao = "editou"
    return f"{comp.quem_curto(ult['por']) or 'Alguém'} {acao}, {comp.hora_curta(ult['em'])}"


def _campo(tipo, rotulo: str, chave: str, valor: str, outras: list[str] | None = None, **kw):
    """text_input/text_area que grava na revisão ao sair do campo (com outras: o mesmo valor nessas chaves)."""
    # value sempre preenchido: sem ele o Streamlit manda "" como padrão ao navegador, e o campo que
    # monta depois (popover Editar aberto numa rodada seguinte) devolvia "" no próximo clique, o
    # on_change gravava o vazio na revisão e o bullet perdia título e texto
    if outras:
        return tipo(rotulo, key=chave, on_change=_mudou_junto, args=(chave, outras), value=SS.get(chave, valor), **kw)
    return tipo(rotulo, key=chave, on_change=_mudou, args=(chave, INI, SS.get("sint_versao")),
                value=SS.get(chave, valor), **kw)


def _com_links(texto: str) -> str:
    """HTML do texto com os links postos à mão."""
    return "".join(_a(link, t) if link else _html.escape(t) for t, link in ss.partes_com_link(texto.strip()))


def _por_link(chave: str, valor: str, outras: tuple = ()):
    """Callback do Pôr link: marca o trecho no texto e grava na revisão."""
    novo, erro = ss.por_link(SS.get(chave, valor), SS.get(f"lk_{chave}_t", ""), SS.get(f"lk_{chave}_u", ""))
    SS[f"lk_{chave}_erro"] = erro
    if erro:
        return
    SS[chave] = novo
    SS[f"lk_{chave}_t"] = SS[f"lk_{chave}_u"] = ""
    SS.pop("sint_arquivos", None)
    SS.pop("sint_emails", None)
    if outras:
        _gravar_iguais({chave: novo, **{k: novo for k in outras}}, len(outras) + 1,
                       aviso=f"Link posto em {len(outras) + 1} clientes.")
    else:
        _mudou(chave, INI, SS.get("sint_versao"))


def _campo_link(chave: str, valor: str, outras: tuple = ()):
    """Trecho + endereço + botão, para pôr link em qualquer parte do texto do item."""
    with st.container(horizontal=True, vertical_alignment="bottom", gap="small", key=f"lkbox_{chave}"):
        st.text_input("Trecho do texto", key=f"lk_{chave}_t", placeholder="Portaria 5.123/2026")
        st.text_input("Link", key=f"lk_{chave}_u", placeholder="https://...")
        st.button("Pôr link", key=f"lk_{chave}_go", icon=":material/add_link:", on_click=_por_link,
                  args=(chave, valor, tuple(outras)))
    if SS.get(f"lk_{chave}_erro"):
        st.caption(f":red[{SS[f'lk_{chave}_erro']}]")
    elif ss.partes_com_link(SS.get(chave, valor)) and ss.sem_links(SS.get(chave, valor)) != SS.get(chave, valor):
        st.caption("No texto o link aparece como `[trecho](endereço)`. Para tirar, apague os colchetes e o endereço.")


def _item(chave: str, html_corpo: str, valor: bool = True, editar=None, nota: str = ""):
    """Um bloco branco: conteúdo à esquerda; à direita, Editar (quando há) e a chave de incluir.
    A chave e o texto editado vão para a aba de revisão, e a equipe vê o mesmo estado."""
    grupo = chave[:-3] if chave.endswith("_on") else chave
    with st.container(key=f"it_{chave}"):
        col1, col2 = st.columns([0.85, 0.15], vertical_alignment="top")
        with col2, st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center",
                                gap="small", key=f"ac_{chave}"):
            if editar:
                with st.popover("Editar", icon=":material/edit:"):
                    editar()
            ini = {"value": bool(SS.get(chave, valor))}  # mesmo motivo de _campo
            on = st.toggle("Incluir", key=chave, label_visibility="collapsed", on_change=_mudou,
                           args=(chave, INI, SS.get("sint_versao")),
                           help="Desligado, o item não vai para o Word nem para o email", **ini)
        with col1:
            marca = _ultima_mudanca(grupo) or nota
            st.markdown(f'<div class="{"" if on else "sx-fora"}">{html_corpo}'
                        + (f'<p class="sx-quem">{esc(marca)}</p>' if marca else "") + "</div>",
                        unsafe_allow_html=True)


def _segunda(d: dt.date) -> dt.date:
    return d - dt.timedelta(days=d.weekday())


def _limpar_tudo():
    for k in ("sint_arquivo", "sint_div", "sint_noticias", "sint_bullets", "sint_dou",
              "sint_arquivos", "sint_emails", "sint_acomp_ok", "sint_acomp_n",
              "sint_movs_xls", "sint_erros", "sint_semana", "sint_versao", "sint_meta",
              "_rev_aplicado", "_rev", "_atualizar_dou"):
        SS.pop(k, None)
    for k in [k for k in list(SS.keys()) if str(k).startswith(WIDGETS + ("xls_",))]:
        SS.pop(k, None)
    SS["sint_upload_ver"] = SS.get("sint_upload_ver", 0) + 1
    edu.limpar()


# ========= BARRA LATERAL (igual às outras páginas: logo, descrição, usuário e sair) =========
with st.sidebar:
    st.markdown(
        '<div style="border-left:3px solid #962E4D;padding:10px 12px;margin:10px 0 0 0;background:transparent;">'
        '<p style="font-family:Montserrat,sans-serif;font-size:12.5px;color:#111;line-height:1.65;margin:0;">'
        'Síntese semanal. <strong>Saúde</strong>: lê a <strong>Divisão semanal</strong>, gera os bullets de cada '
        'cliente, consulta as <strong>movimentações</strong> na Câmara e no Senado e monta o Word, o PDF e o email. '
        '<strong>Educação</strong> e <strong>Primeira Infância</strong>: leem o doc de links da semana, resumem cada '
        'link e montam ISG e IU, e FMCSV.'
        '</p></div>', unsafe_allow_html=True)
    st.markdown("---")
    # o nome entra em "quem mexeu" de cada item; mesmo cookie da Agenda da Semana
    if "sx_quem" not in SS:
        try:
            _cookie = st.context.cookies.get("ag_quem")
        except Exception:  # noqa: BLE001
            _cookie = None
        if isinstance(_cookie, str) and _cookie:
            SS["sx_quem"] = unquote(_cookie)
    st.text_input("Seu nome", key="sx_quem", placeholder="Seu nome",
                  help="Aparece para a equipe ao lado de cada item que você ligar, desligar ou editar.")
    if (SS.get("sx_quem") or "").strip() and SS.get("_quem_gravado") != SS["sx_quem"].strip():
        SS["_quem_gravado"] = SS["sx_quem"].strip()
        st.html("<script>window.parent.document.cookie = " + json.dumps("ag_quem=")
                + " + encodeURIComponent(" + json.dumps(SS["_quem_gravado"])
                + ") + '; path=/; max-age=31536000; SameSite=Lax';</script>", unsafe_allow_javascript=True)
    st.markdown("---")
    with st.popover("Limpar tudo", width="stretch"):
        st.markdown('<p class="eg-explica">Apaga a rodada da semana escolhida para toda a equipe: Divisão, '
                    'bullets, DOU e o que cada um ligou, desligou ou editou.</p>', unsafe_allow_html=True)
        if st.button("Apagar a semana", type="primary", width="stretch"):
            if COMP and SS.get("sint_semana"):
                try:
                    comp.apagar_semana(_abas_comp()[0], SS["sint_semana"])
                    _rodada.clear()
                except Exception as e:  # noqa: BLE001
                    st.warning(f"Não consegui apagar na planilha: {e}")
            _limpar_tudo()
            # o rerun sai antes dos campos Área e Semana e o Streamlit descartaria o que estava escolhido
            SS["_barra_guardada"] = {k: SS[k] for k in ("sint_area", "sint_dia") if SS.get(k)}
            st.rerun()
    st.markdown("---")
    st.caption(f"Usuário: **{st.session_state.get('name', '')}** ({st.session_state.get('username', '')})")
    authenticator.logout("Sair", "sidebar")

# ========= CABEÇALHO =========
cabecalho("Síntese da Semana", "Do documento da semana ao Word, ao PDF e ao corpo do email de cada cliente.")

hoje = dt.datetime.now(ZoneInfo("America/Sao_Paulo")).date()
padrao = _segunda(hoje)
AREAS_SINT = ["Saúde", "Educação", "Primeira Infância"]  # as áreas da Agenda que têm síntese
# ?area=educacao no endereço abre direto na área (cada equipe salva o seu link)
_sem_acento = lambda t: t.lower().translate(str.maketrans("áéíóúãõç", "aeiouaoc"))  # noqa: E731
_area_url = _sem_acento(str(st.query_params.get("area", "")))
_area_ini = next((i for i, a in enumerate(AREAS_SINT) if _area_url and _sem_acento(a).startswith(_area_url[:3])), 0)
SS.update(SS.pop("_barra_guardada", {}))  # Área e Semana voltam como estavam depois do Limpar tudo
with st.container(horizontal=True, key="sx_barra", vertical_alignment="bottom"):
    AREA = st.selectbox("Área", AREAS_SINT, index=_area_ini, key="sint_area", width=200,
                        help="Mostra só os clientes da área, como na Agenda da Semana. Educação e Primeira Infância "
                             "usam o mesmo doc de links.")
    dia = st.date_input("Semana", value=padrao, format="DD/MM/YYYY", width=170, key="sint_dia",
                        help="Escolha qualquer dia: vale a semana de segunda a sexta.")
    INI = _segunda(dia)
    FIM = INI + dt.timedelta(days=4)
    PERIODO = ss.periodo_extenso(INI, FIM)
    st.markdown(f'<div class="sx-periodo">{esc(PERIODO)}</div>', unsafe_allow_html=True)
    quinzenal = AREA == "Saúde" and st.toggle("Incluir ASBAI e Desiderata (quinzenais)", value=False)

if AREA != "Saúde":
    edu.render(INI, FIM, GEMINI_API_KEY, GEMINI_MODEL, LINKS_EDU_PASTA, AREA,
               abrir_aba=(lambda: _gc().open_by_key(AGENDA_SHEET_ID).worksheet(edu.se.ABA_ACOMP)) if AGENDA_SHEET_ID else None)
    st.stop()

if SS.get("sint_semana") != INI:  # trocou a semana: DOU, movimentações e arquivos são outros
    SS["sint_semana"] = INI
    for k in ("sint_dou", "sint_arquivos", "sint_emails", "sint_movs_xls"):
        SS.pop(k, None)
    for k in [k for k in SS.keys() if str(k).startswith(("sd_", "sm_"))]:
        del SS[k]
    if COMP:  # a semana nova pode já ter rodada gravada (ou nenhuma)
        SS.pop("sint_versao", None)
        SS["_forcar_adocao"] = True

# a rodada da semana é uma só para a equipe: quem abre vê o que já foi feito
if COMP:
    try:
        remoto = _rodada(INI)
    except Exception as e:  # noqa: BLE001
        remoto = None
        st.warning(f"Não consegui ler a rodada da equipe na planilha ({type(e).__name__}). Seguindo só com esta sessão.")
    if remoto is not None:
        v_rem = (remoto.get("versao") or {}).get("valor")
        forcar = SS.pop("_forcar_adocao", False)  # antes do or: senão sobrava e apagava campos na 2ª rodada
        if v_rem != SS.get("sint_versao") or forcar:
            _adotar(remoto)
        else:
            mapa = {"divisao": "sint_div", "noticias": "sint_noticias", "bullets": "sint_bullets",
                    "erros": "sint_erros", "dou": "sint_dou", "movs_xls": "sint_movs_xls"}
            mudou_algo = False
            for parte, chave in mapa.items():
                if parte in remoto and remoto[parte]["valor"] != SS.get(chave):
                    SS[chave] = remoto[parte]["valor"]
                    SS.setdefault("sint_meta", {})[parte] = (remoto[parte]["por"], remoto[parte]["em"])
                    mudou_algo = True
            if mudou_algo:
                SS.pop("sint_arquivos", None)
                SS.pop("sint_emails", None)
                SS.pop("sint_acomp_ok", None)
        rev = {}
        if SS.get("sint_versao"):
            try:
                rev = _revisao(INI, SS["sint_versao"])
            except Exception:  # noqa: BLE001
                rev = {}
            aplicado = SS.setdefault("_rev_aplicado", {})
            # chave que sumiu da sessão também recebe a revisão de novo: o Streamlit apaga o valor de
            # widget que não foi desenhado numa rodada (troca para Educação e volta, por exemplo), e sem
            # isso o item voltava ao padrão na tela e no Word mesmo desligado ou editado pela equipe
            for k, r in rev.items():
                if aplicado.get(k) != r["em"] or k not in SS:
                    SS[k] = r["valor"]
                    aplicado[k] = r["em"]
        SS["_rev"] = rev
        SS["_assinatura"] = (SS.get("sint_versao"), len(rev), max((r["n"] for r in rev.values()), default=-1),
                             tuple(sorted((k, r["em"]) for k, r in remoto.items())))
if SS.get("_toast"):
    st.toast(SS.pop("_toast"))
if SS.get("_rev_erro"):
    st.warning(f"Uma mudança não foi gravada para a equipe: {SS.pop('_rev_erro')}")

etapas_ph = st.empty()


@st.fragment(run_every=30)
def _vigia():
    """A cada 30 s confere se alguém da equipe mexeu na rodada; se mexeu, oferece atualizar
    (não recarrega sozinho para não perder um texto sendo digitado)."""
    if not COMP or not SS.get("sint_semana"):
        return
    try:
        rem = _rodada(SS["sint_semana"])
        v = (rem.get("versao") or {}).get("valor")
        rv = _revisao(SS["sint_semana"], v) if v else {}
    except Exception:  # noqa: BLE001
        return
    assin = (v, len(rv), max((r["n"] for r in rv.values()), default=-1),
             tuple(sorted((k, r["em"]) for k, r in rem.items())))
    if SS.get("_assinatura") is None:  # depois de gravação própria: base nova, sem aviso
        SS["_assinatura"] = assin
        return
    if assin != SS["_assinatura"]:
        ult = max(rv.values(), key=lambda r: r["n"], default=None)
        quem = comp.quem_curto(ult["por"]) if ult else ""
        with st.container(horizontal=True, vertical_alignment="center", key="sx_vigia"):
            st.markdown(f'<p class="eg-explica" style="margin:0 !important">A equipe mexeu nesta rodada'
                        f'{" (por último: " + esc(quem) + ")" if quem else ""}.</p>', unsafe_allow_html=True)
            if st.button("Atualizar", icon=":material/refresh:", key="sx_vigia_btn"):
                st.rerun(scope="app")


_vigia()


def _etapas():
    div_ = SS.get("sint_div")
    bl = SS.get("sint_bullets") or {}
    arqs_ = SS.get("sint_arquivos")
    nb = sum(len(v) for v in bl.values())
    n_pend = len(ss.noticias_pendentes(div_["noticias"], SS.get("sint_noticias"))) if (div_ and bl) else 0
    itens = [
        ("feita" if div_ else "atual", "Divisão semanal",
         f'{plural(len(div_["noticias"]), "notícia", "notícias")}, '
         f'{plural(len(div_["proposicoes"]), "proposição nova", "proposições novas")}'
         + (f', {plural(len(div_["audiencias"]), "audiência", "audiências")}' if div_.get("audiencias") else "")
         + (f' e {plural(len(div_["dou"]), "ato no DOU", "atos no DOU")}' if div_.get("dou") else "") if div_
         else "Suba o PDF ou o Word baixado do Docs"),
        (("atual" if n_pend else "feita") if bl else ("atual" if div_ else "aberta"), "Bullets e revisão",
         (f'{plural(nb, "bullet", "bullets")} em {plural(len(bl), "cliente", "clientes")}'
          + (f', {plural(n_pend, "notícia nova", "notícias novas")}' if n_pend else "")) if bl
         else "Gerados a partir das notícias e dos temas de cada cliente"),
        ("feita" if arqs_ else ("atual" if bl else "aberta"), "Word, PDF e email",
         f'{plural(len(SS.get("sint_emails") or {}), "cliente pronto", "clientes prontos")} para baixar' if arqs_
         else "Síntese, anexo e corpo do email por cliente"),
    ]
    etapas_ph.markdown('<div class="eg-etapas">' + "".join(
        f'<div class="eg-etapa {e}"><div class="m">{"✓" if e == "feita" else i}</div>'
        f'<div><div class="r">{esc(r)}</div><div class="d">{esc(d)}</div></div></div>'
        for i, (e, r, d) in enumerate(itens, 1)) + "</div>", unsafe_allow_html=True)


def _parar():
    _etapas()
    st.stop()


CLIS = [c for c, v in ss.CLIENTES.items() if quinzenal or not v.get("quinzenal")]

# ========= 1. DIVISÃO SEMANAL =========
secao("1. Divisão semanal", cor="#962E4D", info="No Docs: Arquivo > Fazer download > PDF ou Microsoft Word (.docx). Os dois servem: "
      "a página lê os links de notícia por tema, os relatórios de audiências públicas e a tabela de novas proposições.")
META = SS.get("sint_meta") or {}


def _por_em(parte: str) -> str:
    por, em = META.get(parte, ("", ""))
    return f"{comp.quem_curto(por) or 'alguém'} em {comp.hora_curta(em)}" if em else ""


if SS.get("sint_div") and META.get("divisao"):
    st.markdown(f'<p class="eg-explica">Divisão desta semana enviada por {esc(_por_em("divisao"))}. '
                'Quem abrir a página vê a mesma rodada. Subir outro arquivo (inteiro ou só com o que entrou depois) '
                'acrescenta só o que é novo, gera os bullets das notícias novas e mantém os bullets e edições já feitos. '
                'Para recomeçar do zero, use <strong>Limpar tudo</strong> na barra lateral.</p>', unsafe_allow_html=True)
arq = st.file_uploader("Divisão semanal - Saúde", type=["docx", "pdf"], label_visibility="collapsed",
                       key=f"sint_div_arq_{SS.get('sint_upload_ver', 0)}")
if arq is not None:
    raw = arq.getvalue()
    chave_arq = (arq.name, len(raw), hashlib.md5(raw).hexdigest())
    if SS.get("sint_arquivo") != chave_arq:
        try:
            lida = ss.ler_divisao(raw, arq.name)
        except Exception:  # noqa: BLE001
            lida = None
            st.error("Não consegui abrir o arquivo. Baixe a Divisão de novo no Docs (Arquivo > Fazer download > PDF ou .docx) e envie outra vez.")
        if lida is not None:
            vazia = not lida["noticias"] and not lida["proposicoes"] and not lida.get("dou") and not lida.get("audiencias")
            tem_div_previa = bool(SS.get("sint_div") and any(SS["sint_div"].get(k) for k in ("noticias", "proposicoes", "dou", "audiencias")))
            if vazia and tem_div_previa:
                st.warning("O arquivo enviado não tem links de notícia, audiências, novas proposições nem atos do DOU. A Divisão anterior foi mantida.")
            elif tem_div_previa:
                SS["sint_arquivo"] = chave_arq
                mesclada, novos = ss.mesclar_divisoes(SS["sint_div"], lida)
                SS["sint_div"] = mesclada
                SS["sint_upload_ver"] = SS.get("sint_upload_ver", 0) + 1
                if sum(novos.values()):
                    for k in ("sint_arquivos", "sint_emails", "sint_acomp_ok"):
                        SS.pop(k, None)
                    if novos["dou"] and SS.get("sint_dou") is not None:
                        SS["_atualizar_dou"] = True
                    if novos["noticias"] and SS.get("sint_bullets"):
                        SS["_gerar_novas_auto"] = True  # as notícias novas viram bullet logo depois do upload
                    if SS.get("sint_versao"):
                        _gravar(INI, {"divisao": SS["sint_div"]})
                    else:
                        v = _nova_versao()
                        if _gravar(INI, {"versao": v, "divisao": SS["sint_div"]}):
                            SS["sint_versao"] = v
                    itens_msg = [x for x in (
                        plural(novos["noticias"], "notícia nova", "notícias novas") if novos["noticias"] else "",
                        plural(novos["proposicoes"], "proposição", "proposições") if novos["proposicoes"] else "",
                        plural(novos["audiencias"], "audiência", "audiências") if novos["audiencias"] else "",
                        plural(novos["dou"], "ato no DOU", "atos no DOU") if novos["dou"] else "",
                    ) if x]
                    SS["_toast"] = f"Divisão atualizada: +{', '.join(itens_msg)}. Bullets e edições anteriores mantidos."
                else:
                    SS["_toast"] = "Nenhum item novo encontrado neste arquivo (tudo já estava na Divisão desta semana)."
                st.rerun()
            else:
                SS["sint_arquivo"] = chave_arq
                SS["sint_div"] = lida
                for k in ("sint_noticias", "sint_bullets", "sint_dou", "sint_arquivos", "sint_emails", "sint_acomp_ok",
                          "sint_acomp_n", "sint_movs_xls", "sint_erros", "_rev_aplicado", "_rev"):
                    SS.pop(k, None)
                for k in [k for k in SS.keys() if str(k).startswith(WIDGETS)]:
                    del SS[k]
                if not vazia:
                    v = _nova_versao()
                    if _gravar(INI, {"versao": v, "divisao": SS["sint_div"]},
                               apagar=("noticias", "bullets", "erros", "dou", "movs_xls")):
                        SS["sint_versao"] = v
                    SS["sint_upload_ver"] = SS.get("sint_upload_ver", 0) + 1
                    st.rerun()

div = SS.get("sint_div")
if not div:
    _parar()
if not div["noticias"] and not div["proposicoes"] and not div.get("dou") and not div.get("audiencias"):
    st.warning("O arquivo não tem links de notícia, audiências, novas proposições nem atos do DOU. Confira se é a Divisão semanal - Saúde.")
    _parar()

nots = div["noticias"]
falhas = [n for n in (SS.get("sint_noticias") or []) if n.get("erro")]
partes = [f'<span><b>{len(nots)}</b>notícias</span>', '<span class="sep">|</span>',
          f'<span><b>{len({n["secao"] for n in nots})}</b>temas</span>', '<span class="sep">|</span>',
          f'<span><b>{len(div["proposicoes"])}</b>novas proposições</span>']
if div.get("audiencias"):
    partes += ['<span class="sep">|</span>', f'<span><b>{len(div["audiencias"])}</b>{"audiência" if len(div["audiencias"]) == 1 else "audiências"}</span>']
if div.get("dou"):
    partes += ['<span class="sep">|</span>', f'<span><b>{len(div["dou"])}</b>atos no DOU</span>']
if falhas:
    partes += ['<span class="sep">|</span>', f'<span class="alerta"><b>{len(falhas)}</b>não lidas</span>']
st.markdown('<div class="eg-resumo">' + "".join(partes) + "</div>", unsafe_allow_html=True)
with st.expander("Ver as notícias por tema"):
    for sec in dict.fromkeys(n["secao"] for n in nots):
        st.markdown(f"**{_html.escape(sec)}**")
        for n in nots:
            if n["secao"] == sec:
                st.markdown(f"- {n['url']}")
for a in div.get("audiencias", []):
    curto = a["titulo"] if len(a["titulo"]) <= 110 else a["titulo"][:110].rsplit(" ", 1)[0] + "..."
    if not a["clientes"]:
        st.warning(f"Audiência sem cliente na Divisão, não entrou em nenhuma síntese: {curto}")
    elif a.get("nao_lidos"):
        st.warning(f"Audiência com nome que não é de cliente ({', '.join(a['nao_lidos'])}): {curto}")
sem_cli = [p["proposicao"] for p in div["proposicoes"] if not p["clientes"]]
if sem_cli:
    st.warning(f"{'Proposição sem cliente na Divisão, não entrou' if len(sem_cli) == 1 else 'Proposições sem cliente na Divisão, não entraram'} "
               f"em nenhuma síntese: {', '.join(sem_cli)}")
if falhas:
    with st.container(key="sb_falha"), st.expander(f"{plural(len(falhas), 'notícia não foi lida e ficou', 'notícias não foram lidas e ficaram')} de fora"):
        for n in falhas:
            st.markdown(f"- {n['url']} ({n['erro']})")

# ========= 2. BULLETS =========
secao("2. Bullets", cor="#962E4D", info="Uma chamada ao Gemini por cliente, só com os temas dele na matriz. "
      "O texto segue o padrão da equipe: título com o fato no presente e um parágrafo de 3 a 4 linhas. Revise, edite ou desligue o que não servir.")
st.markdown('<p class="eg-explica">Escolha os clientes desta rodada.</p>', unsafe_allow_html=True)
escolhidos = st.pills("Clientes", CLIS, default=CLIS, selection_mode="multi", label_visibility="collapsed",
                      format_func=lambda c: ss.CLIENTES[c]["titulo"])

tem_bullets = bool(SS.get("sint_bullets"))
nots_novas = ss.noticias_pendentes(nots, SS.get("sint_noticias")) if tem_bullets else []
if tem_bullets and META.get("bullets"):
    st.markdown(f'<p class="eg-explica">Bullets gerados por {esc(_por_em("bullets"))}.'
                + (f' Há <strong>{esc(plural(len(nots_novas), "notícia nova", "notícias novas"))}</strong> na Divisão ainda sem bullet.'
                   if nots_novas else "")
                + '</p>', unsafe_allow_html=True)
elif tem_bullets and nots_novas:
    st.markdown(f'<p class="eg-explica">Há <strong>{esc(plural(len(nots_novas), "notícia nova", "notícias novas"))}</strong> '
                'na Divisão ainda sem bullet.</p>', unsafe_allow_html=True)

gerar_novas = False
gerar_tudo = False
atualizar_dou_btn = False
with st.container(horizontal=True, vertical_alignment="center", gap="small", key="sx_bullets_acoes"):
    if not tem_bullets:
        gerar_tudo = st.button("Ler notícias e gerar bullets", type="primary")
    else:
        if nots_novas:
            gerar_novas = st.button(f"Gerar bullets só das novas ({len(nots_novas)})", type="primary",
                                    help="Lê só as notícias novas da Divisão e acrescenta os bullets sem alterar o que já foi editado.")
        if SS.get("sint_dou") is not None:
            atualizar_dou_btn = st.button("Buscar novos atos no DOU", icon=":material/refresh:",
                                          help="Puxa os atos novos da Divisão sem alterar os atos e resumos já revisados.")
        with st.popover("Gerar tudo do zero"):
            st.markdown('<p class="eg-explica">Refaz os bullets de todas as notícias para toda a equipe e '
                        '<strong>zera o que foi ligado, desligado ou editado</strong>.</p>', unsafe_allow_html=True)
            gerar_tudo = st.button("Confirmar e gerar do zero", type="primary", width="stretch")

if atualizar_dou_btn:
    SS["_atualizar_dou"] = True

if SS.pop("_gerar_novas_auto", False) and nots_novas and not gerar_tudo:
    gerar_novas = True

if gerar_novas:
    if not GEMINI_API_KEY:
        st.error("Faltou a GEMINI_API_KEY nos Secrets.")
        _parar()
    if not escolhidos:
        st.warning("Escolha ao menos um cliente.")
        _parar()
    with st.spinner(f"Baixando {plural(len(nots_novas), 'notícia nova', 'notícias novas')}..."):
        baixadas_novas = ss.baixar_todas(nots_novas)
    client = genai.Client(api_key=GEMINI_API_KEY)
    novas_div, cache_props = div.get("proposicoes") or [], {}
    bullets_atual = {c: list(v) for c, v in (SS.get("sint_bullets") or {}).items()}
    erros_atual = dict(SS.get("sint_erros") or {})
    barra = st.progress(0.0, text=f"Gerando bullets das notícias novas: 0 de {len(escolhidos)} clientes")
    quem_lbl = comp.quem_curto(_quem()) or "Alguém"
    quando_lbl = comp.hora_curta(comp.agora())

    def _um_novo(c):
        try:
            return c, ss.gerar_bullets(client, GEMINI_MODEL, c, baixadas_novas, INI, novas_div, cache_props), None
        except Exception as e:  # noqa: BLE001
            return c, [], f"{type(e).__name__}: {e}"[:300]

    n_add = 0
    with ThreadPoolExecutor(5) as ex:
        for n_feito, (c, bl, err) in enumerate(ex.map(_um_novo, escolhidos), 1):
            barra.progress(n_feito / len(escolhidos),
                           text=f"Gerando bullets das notícias novas: {n_feito} de {len(escolhidos)} clientes")
            ja_urls = {ss.normalizar_url(b.get("url", "")) for b in bullets_atual.get(c, []) if b.get("url")}
            extras = []
            for b in bl:
                u = ss.normalizar_url(b.get("url", ""))
                if u and u in ja_urls:
                    continue
                if u:
                    ja_urls.add(u)
                extras.append({**b, "adicionado": f"Nova Divisão ({quem_lbl}), {quando_lbl}"})
            bullets_atual.setdefault(c, []).extend(extras)
            n_add += len(extras)
            if err:
                erros_atual[c] = err
            else:
                erros_atual.pop(c, None)
    barra.empty()
    ss.unificar_por_noticia(bullets_atual, {ss.normalizar_url(n["url"]) for n in nots_novas})
    SS["sint_noticias"] = list(SS.get("sint_noticias") or []) + _sem_texto(baixadas_novas)
    SS["sint_bullets"], SS["sint_erros"] = bullets_atual, erros_atual
    for k in ("sint_arquivos", "sint_emails"):
        SS.pop(k, None)
    SS["_atualizar_dou"] = True
    partes_save = {"divisao": div, "noticias": SS["sint_noticias"], "bullets": bullets_atual, "erros": erros_atual}
    if SS.get("sint_versao"):
        _gravar(INI, partes_save)
    else:
        v = _nova_versao()
        if _gravar(INI, {"versao": v, **partes_save}):
            SS["sint_versao"] = v
    SS["_toast"] = (
        f"{plural(n_add, 'bullet novo adicionado', 'bullets novos adicionados')} "
        f"de {plural(len(nots_novas), 'notícia nova', 'notícias novas')}. Edições anteriores mantidas."
        if n_add else
        f"{plural(len(nots_novas), 'notícia nova lida', 'notícias novas lidas')} "
        "(nenhum bullet novo para os clientes escolhidos). Edições anteriores mantidas."
    )
    st.rerun()

if gerar_tudo:
    if not GEMINI_API_KEY:
        st.error("Faltou a GEMINI_API_KEY nos Secrets.")
        _parar()
    if not escolhidos:
        st.warning("Escolha ao menos um cliente.")
        _parar()
    with st.spinner("Baixando as notícias..."):
        SS["sint_noticias"] = ss.baixar_todas(nots)
    client = genai.Client(api_key=GEMINI_API_KEY)
    baixadas = SS["sint_noticias"]  # thread não enxerga st.session_state
    novas_div, cache_props = div.get("proposicoes") or [], {}
    bullets, erros = {}, {}
    barra = st.progress(0.0, text=f"Gerando bullets: 0 de {len(escolhidos)} clientes")

    def _um(c):
        try:
            return c, ss.gerar_bullets(client, GEMINI_MODEL, c, baixadas, INI, novas_div, cache_props), None
        except Exception as e:  # noqa: BLE001
            return c, [], f"{type(e).__name__}: {e}"[:300]

    with ThreadPoolExecutor(5) as ex:
        for n_feito, (c, bl, err) in enumerate(ex.map(_um, escolhidos), 1):
            barra.progress(n_feito / len(escolhidos), text=f"Gerando bullets: {n_feito} de {len(escolhidos)} clientes")
            bullets[c] = bl
            if err:
                erros[c] = err
    barra.empty()
    ss.unificar_por_noticia(bullets)  # o modelo escolhe quem recebe; o texto da notícia é um só
    SS["sint_noticias"] = _sem_texto(SS["sint_noticias"])
    SS["sint_bullets"], SS["sint_erros"] = bullets, erros
    for k in list(SS.keys()):
        if str(k).startswith(WIDGETS):
            del SS[k]
    for k in ("sint_arquivos", "sint_emails", "sint_dou", "_rev_aplicado", "_rev"):
        SS.pop(k, None)
    v = _nova_versao()  # bullets novos: as revisões da versão anterior não valem mais
    if _gravar(INI, {"versao": v, "divisao": div, "noticias": SS["sint_noticias"], "bullets": bullets,
                     "erros": erros}, apagar=("dou",)):
        SS["sint_versao"] = v
    st.rerun()  # redesenha o resumo (não lidas) e a régua com o resultado

noticias = SS.get("sint_noticias")
if noticias is None:
    _parar()
for c, e in SS.get("sint_erros", {}).items():
    if c not in ss.CLIENTES:  # rodada gravada antes de o cliente sair
        continue
    st.error(f"{ss.CLIENTES[c]['titulo']}: {e}")

clipping = ss.clipping_por_cliente(noticias)
bullets = {c: b for c, b in SS.get("sint_bullets", {}).items() if c in ss.CLIENTES}
abas = [c for c in bullets]
if not abas:
    _parar()

# DOU: só os atos que a equipe separou na Divisão semanal (pedido da Mayara, 08/12/2026).
# A planilha da raspagem só completa órgão, data e texto do ato que a Divisão traz só com o link.
_atualizar_dou = SS.pop("_atualizar_dou", False)
if "sint_dou" not in SS or _atualizar_dou:
    existente_dou = SS.get("sint_dou") if _atualizar_dou else None
    ja_resumidos = [a for atos_ex in (existente_dou or {}).values() for a in atos_ex if a.get("resumo")]

    dou_por_link = {}
    if DOU_SHEET_ID:
        with st.spinner("Lendo o DOU da raspagem..."):
            try:
                gc = _gc()
                falhou = []
                for c in abas:
                    try:
                        ss.ler_dou_cliente(gc, DOU_SHEET_ID, c, INI, FIM, por_link=dou_por_link)
                    except Exception as e:  # noqa: BLE001
                        falhou.append(f"{ss.CLIENTES[c]['titulo']} ({type(e).__name__})")
                if falhou:
                    st.caption("Raspagem do DOU não lida para: " + ", ".join(falhou) + ". Órgão e texto vêm do in.gov.br.")
            except Exception as e:  # noqa: BLE001
                st.caption(f"Raspagem do DOU não lida ({type(e).__name__}). Órgão e texto vêm do in.gov.br.")

    dou_div = div.get("dou", [])
    combinados = {}
    novos_por_cli = {}
    todos_para_completar = {}
    campos_dou = ("ato", "resumo", "resumo_raspagem", "orgao", "orgao_topo", "publicado")

    def _kc(a):
        return ss.normalizar_url(a.get("link", "")) + "|" + ss.norm_ato(a.get("ato_div") or a.get("ato"))

    for c in abas:
        exist_c = list((existente_dou or {}).get(c, []))
        novos_c = []

        # Atos da Divisão semanal
        for a in dou_div:
            duvida = False
            pertence = False
            for cli, d_flag in a.get("clientes", []):
                if cli == c:
                    pertence = True
                    duvida = d_flag
                    break
            if not pertence:
                continue

            if any(ss.mesmo_ato(e, a) for e in exist_c + novos_c):
                continue

            # O que falta no ato da Divisão vem da linha da raspagem do mesmo ato.
            da_planilha = ss.linha_raspagem(dou_por_link, a)
            falta = {k: da_planilha[k] for k in ("ato", "orgao", "orgao_topo", "data", "resumo", "conteudo")
                     if da_planilha.get(k) and (not a.get(k) or (k == "orgao_topo" and a[k] == "OUTROS"))}
            item = {**a, **falta, "ato_div": a.get("ato", ""), "duvida": duvida, "origem": "divisao"}
            reap = next((e for e in ja_resumidos if ss.mesmo_ato(e, a)), None)
            if reap:
                item = {**item, **{k: reap[k] for k in campos_dou if reap.get(k)}}
            elif item.get("link"):
                todos_para_completar[_kc(item)] = item
            novos_c.append(item)

        combinados[c] = exist_c
        novos_por_cli[c] = novos_c

    if todos_para_completar:
        with st.spinner(f"Completando {plural(len(todos_para_completar), 'ato', 'atos')} do DOU..."), ThreadPoolExecutor(8) as ex:
            completos = dict(zip(todos_para_completar.keys(),
                                 ex.map(ss.completar_ato_dou, todos_para_completar.values())))
        # resumo no padrão da equipe (prompt da Mayara): um por ato, a partir do texto completo
        if GEMINI_API_KEY:
            client_dou = genai.Client(api_key=GEMINI_API_KEY)

            def _resumo(a):
                try:
                    return ss.resumir_ato_dou(client_dou, GEMINI_MODEL, a), None
                except Exception as e:  # noqa: BLE001
                    return ss.sem_reticencias(a.get("resumo") or ""), f"{type(e).__name__}"

            with st.spinner(f"Resumindo {plural(len(completos), 'ato', 'atos')} do DOU..."), ThreadPoolExecutor(6) as ex:
                resumos = dict(zip(completos.keys(), ex.map(_resumo, completos.values())))
            falhou_res = sum(1 for _, e in resumos.values() if e)
            if falhou_res:
                st.warning(f"{plural(falhou_res, 'ato ficou', 'atos ficaram')} com o resumo da raspagem "
                           "(o Gemini não respondeu). Dá para editar no próprio ato.")
            for kc, (r, _) in resumos.items():
                completos[kc]["resumo_raspagem"] = completos[kc].get("resumo", "")
                completos[kc]["resumo"] = r
        for c in abas:
            novos_por_cli[c] = [
                {**a, **{k: completos[_kc(a)][k] for k in campos_dou if k in completos[_kc(a)]}}
                if _kc(a) in completos else a
                for a in novos_por_cli[c]
            ]

    n_novos_dou = sum(len(v) for v in novos_por_cli.values())
    for c in abas:
        combinados[c] = combinados[c] + novos_por_cli[c]

    if existente_dou is None or n_novos_dou:
        SS["sint_dou"] = _sem_conteudo(combinados)
        if existente_dou is not None:
            SS.pop("sint_arquivos", None)
            SS.pop("sint_emails", None)
        if SS.get("sint_versao"):
            _gravar(INI, {"dou": SS["sint_dou"]})
    if atualizar_dou_btn:
        st.toast(f"{plural(n_novos_dou, 'ato novo adicionado', 'atos novos adicionados')} no DOU."
                 if n_novos_dou else "Nenhum ato novo no DOU.")


def _so_da_divisao(dou: dict) -> tuple[dict, bool]:
    """Rodada gravada antes de 09/12 traz atos da raspagem: fica só o que está na Divisão do cliente
    (o ato da raspagem que também está na Divisão vira da Divisão, com a dúvida marcada lá)."""
    por_cli = {}
    for a in div.get("dou") or []:
        for cli, d in a.get("clientes") or []:
            por_cli.setdefault(cli, []).append((a, bool(d)))
    out, mudou = {}, False
    for c, atos in dou.items():
        fica = []
        for a in atos:
            if a.get("origem") == "divisao":
                fica.append(a)
                continue
            par = next((x for x in por_cli.get(c, []) if ss.mesmo_ato(a, x[0])), None)
            mudou = True
            if par:
                fica.append({**a, "origem": "divisao", "duvida": par[1]})
        out[c] = fica
    return out, mudou


dou_por_cli, _dou_mudou = _so_da_divisao(SS.get("sint_dou") or {})
if _dou_mudou:
    SS["sint_dou"] = dou_por_cli
    SS.pop("sint_arquivos", None)
    SS.pop("sint_emails", None)
    if SS.get("sint_versao"):
        _gravar(INI, {"dou": dou_por_cli})

# proposições acompanhadas: as novas da Divisão entram na lista; depois, a tramitação da semana
movs_por_cli = None
if AGENDA_SHEET_ID:
    if div.get("proposicoes") and not SS.get("sint_acomp_ok"):
        try:
            ws = _gc().open_by_key(AGENDA_SHEET_ID).worksheet(ss.ABA_ACOMP)
            n_acomp = ss.acrescentar_novas(ws, div["proposicoes"], ss.ler_acompanhadas(ws),
                                           hoje.strftime("%d/%m/%Y"))
            SS["sint_acomp_n"] = SS.get("sint_acomp_n", 0) + n_acomp
        except Exception as e:  # noqa: BLE001
            st.warning(f"Não consegui pôr as novas proposições na lista de acompanhadas: {e}")
        SS["sint_acomp_ok"] = True
    with st.spinner("Consultando a tramitação na Câmara e no Senado (na primeira vez da semana leva cerca de 1 minuto)..."):
        try:
            movs_por_cli = _movs_da_semana(INI, FIM, SS.get("sint_acomp_n", 0))
        except Exception as e:  # noqa: BLE001
            st.warning(f"Movimentações: {e}")
    if (movs_por_cli or {}).get(ss.ERRO_CAMARA):
        err_c = movs_por_cli[ss.ERRO_CAMARA]
        st.warning(
            f"**Câmara dos Deputados indisponível ({err_c}):** a API pública da Câmara não respondeu "
            "e suas movimentações não puderam ser verificadas nesta rodada. As do Senado foram carregadas normalmente. "
            "Para incluir movimentações da Câmara, use a opção **Acrescentar do DataPolicy (XLSX/CSV)** na aba de cada cliente."
        )
        if st.button("Consultar a Câmara de novo", icon=":material/refresh:", key="sx_camara_de_novo"):
            _movs_da_semana.clear()
            st.rerun()
    elif (movs_por_cli or {}).get(ss.SEM_RESPOSTA):
        n_sr = len(movs_por_cli[ss.SEM_RESPOSTA])
        st.warning(f"{plural(n_sr, 'proposição acompanhada não respondeu', 'proposições acompanhadas não responderam')} "
                   "na Câmara ou no Senado e pode faltar na tabela de movimentações. Confira no DataPolicy.")
        if st.button("Consultar de novo", icon=":material/refresh:", key="sx_sem_resposta_de_novo"):
            _movs_da_semana.clear()
            st.rerun()
if SS.get("sint_acomp_n"):
    st.markdown(f'<p class="eg-explica">{plural(SS["sint_acomp_n"], "proposição nova da Divisão entrou", "proposições novas da Divisão entraram")} '
                'na lista de acompanhadas.</p>', unsafe_allow_html=True)


def _movs_de(c):
    """Sem a apresentação de proposição que já está em Novas proposições (seria a mesma informação)."""
    novas = {re.sub(r"\s+", " ", p["proposicao"]).upper() for p in _novas_de(c)}
    todas = (movs_por_cli or {}).get(c, []) + SS.get("sint_movs_xls", {}).get(c, [])
    return [m for m in todas if not (re.sub(r"\s+", " ", m["proposicao"]).upper() in novas and ss.so_apresentacao(m))]


def _novas_de(c):
    return [p for p in div["proposicoes"] if c in [x for x, _ in p["clientes"]]]


# Chaves pelo conteúdo do item, não pela posição: movimentações são consultadas na hora e a
# ordem pode mudar entre uma pessoa e outra; a revisão gravada tem de cair no item certo.
def _chaves(prefixo: str, c: str, itens: list[dict], ident) -> list[str]:
    out, vistos = [], {}
    for it in itens:
        base = f"{prefixo}_{c}_{comp.chave_de(ident(it))}"
        vistos[base] = vistos.get(base, 0) + 1
        out.append(base if vistos[base] == 1 else f"{base}_{vistos[base]}")
    return out


def _k_novas(c, itens):
    return _chaves("sp", c, itens, lambda p: re.sub(r"\s+", " ", p["proposicao"]).upper())


def _k_movs(c, itens):
    return _chaves("sm", c, itens, lambda m: re.sub(r"\s+", " ", m["proposicao"]).upper() + (m.get("link") or ""))


def _k_dou(c, itens):
    return _chaves("sd", c, itens, lambda a: (a.get("link") or a.get("ato") or "").strip().rstrip("/"))


def _auds_de(c) -> list[tuple[str, dict]]:
    """[(chave, audiência)] do cliente, já com título, texto e seção editados pela equipe."""
    itens = ss.audiencias_do_cliente(div.get("audiencias"), c)
    chaves = _chaves("au", c, itens, lambda a: a["titulo"] + a["url"])
    return [(k, {**a, "secao": SS.get(f"{k}_s") or a["secao"]}) for k, a in zip(chaves, itens)]


def _aud_padrao(a) -> bool:
    return not a["duvida"] and bool(a["url"])


def _dou_padrao(a) -> bool:
    """A equipe já escolheu o ato na Divisão: entra ligado, salvo marcado com "?"."""
    return not a.get("duvida")


def _acrescentar_bullet(dest: str, b: dict, aviso: str):
    """Anexa bullet manual ou copiado no fim da lista do cliente para preservar os índices da revisão."""
    bullets.setdefault(dest, []).append(b)
    SS["sint_bullets"] = bullets
    for k in ("sint_arquivos", "sint_emails"):
        SS.pop(k, None)
    if SS.get("sint_versao"):
        _gravar(INI, {"bullets": bullets})
    st.toast(aviso)
    st.rerun()


nots_validas = [n for n in noticias if not ss.secao_de_clipping(n.get("secao", ""))]


def _card_bullet(c: str, i: int, b: dict, com_cliente: bool = False):
    """Bloco do bullet; na vista por tema o topo mostra o cliente e a seção do Word dele."""
    tit = SS.get(f"sb_{c}_{i}_t", b["titulo"])
    txt = SS.get(f"sb_{c}_{i}_x", b["texto"])
    docs = ", ".join(_a(d["url"], d["nome"]) for d in b.get("documentos", []))

    def _editar(c=c, i=i, b=b):
        _campo(st.text_input, "Título", f"sb_{c}_{i}_t", b["titulo"])
        _campo(st.text_area, "Texto", f"sb_{c}_{i}_x", b["texto"], height=150)
        _campo_link(f"sb_{c}_{i}_x", b["texto"])
        alvos = [(c2, j) for c2 in CLIS if c2 != c
                 for j, b2 in enumerate(bullets.get(c2, [])) if b.get("url") and b2.get("url") == b["url"]]
        if alvos:
            nomes = ", ".join(dict.fromkeys(ss.CLIENTES[c2]["titulo"] for c2, _ in alvos))
            st.button(f"Aplicar a todos com esta notícia ({len(alvos)})", key=f"ap_{c}_{i}",
                      icon=":material/done_all:", on_click=_aplicar_a_todos, args=(c, i, b, alvos),
                      help=f"Troca título e texto do bullet da mesma notícia em: {nomes}.")
        destinos = [x for x in CLIS if x != c]
        if destinos:
            st.divider()
            dest = st.selectbox("Copiar para outro cliente", destinos,
                                format_func=lambda x: ss.CLIENTES[x]["titulo"],
                                key=f"cp_{c}_{i}_dst")
            sec_dest = st.selectbox("Seção no destino", ss.secoes_do_cliente(dest),
                                    key=f"cp_{c}_{i}_sec_{dest}")
            if st.button("Copiar bullet", key=f"cp_{c}_{i}_go", icon=":material/content_copy:"):
                quem = comp.quem_curto(_quem()) or "Alguém"
                novo = {
                    "url": b.get("url", ""),
                    "secao": sec_dest,
                    "tema": b.get("tema", ""),
                    "titulo": SS.get(f"sb_{c}_{i}_t", b["titulo"]).strip(),
                    "texto": SS.get(f"sb_{c}_{i}_x", b["texto"]).strip(),
                    "documentos": list(b.get("documentos") or []),
                    "fonte_titulo": b.get("fonte_titulo", ""),
                    "adicionado": f"{quem} copiou de {ss.CLIENTES[c]['titulo']}, {comp.hora_curta(comp.agora())}",
                }
                _acrescentar_bullet(dest, novo, f"Bullet copiado para {ss.CLIENTES[dest]['titulo']}.")

    if com_cliente:
        topo = chip(ss.CLIENTES[c]["titulo"], "org") + chip(b["secao"] if c == "IDEC" else f"Destaques {b['secao']}")
    else:
        topo = chip(b.get("tema")) if b.get("tema") else ""
    _item(f"sb_{c}_{i}_on",
          (f'<div class="sx-top">{topo}</div>' if topo else "")
          + f'<p class="sx-h">{_a(b["url"], ss.sem_links(tit).rstrip(".") + ".")}</p>'
          f'<p class="sx-txt">{_com_links(txt)}</p>'
          + (f'<p class="sx-meta">Documentos citados: {docs}</p>' if docs else ""),
          editar=_editar, nota=b.get("adicionado", ""))


def _card_aud(c: str, ka: str, a: dict, com_cliente: bool = False):
    tit, txt = SS.get(f"{ka}_t", a["titulo"]), SS.get(f"{ka}_x", a["texto"])

    def _editar_aud(c=c, ka=ka, a=a):
        _campo(st.text_input, "Título", f"{ka}_t", a["titulo"])
        _campo(st.text_area, "Texto", f"{ka}_x", a["texto"], height=110)
        _campo_link(f"{ka}_x", a["texto"])
        opcoes = ss.secoes_do_cliente(c)
        st.selectbox("Seção", opcoes, index=opcoes.index(a["secao"]), key=f"{ka}_s", on_change=_mudou,
                     args=(f"{ka}_s", INI, SS.get("sint_versao")))
        alvos = [(c2, k2) for c2 in abas if c2 != c for k2, a2 in _auds_de(c2)
                 if (a2["titulo"], a2["url"]) == (a["titulo"], a["url"])]
        if alvos:
            nomes = ", ".join(ss.CLIENTES[c2]["titulo"] for c2, _ in alvos)
            st.button(f"Aplicar a todos com esta audiência ({len(alvos)})", key=f"ap_{ka}",
                      icon=":material/done_all:", on_click=_aplicar_audiencia, args=(ka, a, alvos),
                      help=f"Troca título e texto da mesma audiência em: {nomes}.")

    cli = (chip(ss.CLIENTES[c]["titulo"], "org") + chip(a["secao"] if c == "IDEC" else f"Destaques {a['secao']}")
           if com_cliente else chip("Audiência pública"))
    _item(f"{ka}_on",
          f'<div class="sx-top">{chip("marcada com ? na Divisão", "duvida") if a["duvida"] else ""}'
          f'{chip("sem link do relatório", "duvida") if not a["url"] else ""}{cli}</div>'
          f'<p class="sx-h">{_a(a["url"], ss.sem_links(tit).rstrip(".") + ".")}</p>'
          f'<p class="sx-txt">{_com_links(txt)}</p>', valor=_aud_padrao(a), editar=_editar_aud)


def _membro_bullet(c: str, i: int, b: dict) -> dict:
    return {"c": c, "base": f"sb_{c}_{i}", "tit": b["titulo"], "txt": b["texto"], "sec": b["secao"], "on": True,
            "docs": b.get("documentos") or [], "nota": b.get("adicionado", "")}


def _membro_aud(c: str, ka: str, a: dict) -> dict:
    return {"c": c, "base": ka, "tit": a["titulo"], "txt": a["texto"], "sec": a["secao"], "on": _aud_padrao(a),
            "docs": [], "nota": ""}


def _atual(m: dict) -> tuple[str, str]:
    return SS.get(f"{m['base']}_t", m["tit"]), SS.get(f"{m['base']}_x", m["txt"])


def _rotulo_secao(m: dict) -> str:
    return f"IDEC: {m['sec']}" if m["c"] == "IDEC" else f"Destaques {m['sec']}"


def _cards_juntos(chave: str, membros: list[dict], url: str, topo_extra: str = ""):
    """Vista por tema: um card por texto. Clientes com o mesmo título e texto dividem o card, e Editar e
    Pôr link mudam o texto de todos eles. Se a notícia tiver versões diferentes (edição feita só num
    cliente, ou rodada de antes de 03/12/2026), cada versão tem o seu card, com os clientes dela."""
    versoes: dict[tuple[str, str], list[dict]] = {}
    for m in membros:
        versoes.setdefault(_atual(m), []).append(m)
    varias = len(versoes) > 1
    for n_v, ((tit, txt), ms) in enumerate(versoes.items()):
        m0, resto = ms[0], ms[1:]
        on = any(SS.get(f"{m['base']}_on", m["on"]) for m in ms)
        chips = "".join(chip(ss.CLIENTES[m["c"]]["titulo"], "org") for m in ms) if varias else ""
        chips += "".join(chip(r) for r in dict.fromkeys(_rotulo_secao(m) for m in ms))
        docs = ", ".join(_a(d["url"], d["nome"]) for d in m0["docs"])
        marca = _ultima_mudanca(m0["base"]) or m0["nota"]
        nomes = ", ".join(ss.CLIENTES[m["c"]]["titulo"] for m in ms)
        with st.container(key=f"it_g{chave}_{n_v}"):
            col1, col2 = st.columns([0.85, 0.15], vertical_alignment="top")
            with col2, st.container(horizontal=True, horizontal_alignment="right", key=f"ac_g{chave}_{n_v}"):
                with st.popover("Editar", icon=":material/edit:"):
                    st.caption(f"Vale para: {nomes}.")
                    _campo(st.text_input, "Título", f"{m0['base']}_t", m0["tit"],
                           outras=[f"{m['base']}_t" for m in resto])
                    _campo(st.text_area, "Texto", f"{m0['base']}_x", m0["txt"], height=150,
                           outras=[f"{m['base']}_x" for m in resto])
                    _campo_link(f"{m0['base']}_x", m0["txt"], outras=tuple(f"{m['base']}_x" for m in resto))
                    if varias:
                        outros = [m for m in membros if m not in ms]
                        novos = {f"{m['base']}_{suf}": v for m in outros for suf, v in (("t", tit), ("x", txt))}
                        st.button("Usar este texto em todos os clientes desta notícia", key=f"ig_{chave}_{n_v}",
                                  icon=":material/done_all:", on_click=_gravar_iguais,
                                  args=(novos, len(outros), f"Texto igualado em {len(membros)} clientes."))
            with col1:
                st.markdown(f'<div class="{"" if on else "sx-fora"}">'
                            + (f'<div class="sx-top">{topo_extra}{chips}</div>' if (chips or topo_extra) else "")
                            + f'<p class="sx-h">{_a(url, ss.sem_links(tit).rstrip(".") + ".")}</p>'
                            f'<p class="sx-txt">{_com_links(txt)}</p>'
                            + (f'<p class="sx-meta">Documentos citados: {docs}</p>' if docs else "")
                            + (f'<p class="sx-quem">{esc(marca)}</p>' if marca else "") + "</div>",
                            unsafe_allow_html=True)


def _juntar_versoes(grupos: list[list[dict]]):
    """Botão da rodada gerada antes de 03/12/2026: em cada notícia, a versão central vale para todos."""
    novos = {}
    for membros in grupos:
        textos = [_atual(m) for m in membros]
        t, x = textos[ss._versao_central([a + " " + b for a, b in textos])]
        for m in membros:
            if _atual(m) != (t, x):
                novos[f"{m['base']}_t"], novos[f"{m['base']}_x"] = t, x
    if novos:
        _gravar_iguais(novos, len(grupos), aviso=f"Um texto só em {plural(len(grupos), 'notícia', 'notícias')}.")


def _pills_clientes(chave: str, itens: list[tuple[str, str, bool]]):
    """Callback dos botões de cliente da vista por tema: liga ou desliga o(s) bullet(s) daquele
    cliente, com a mesma gravação na revisão que a chave do próprio bullet."""
    marcados = set(SS.get(chave) or [])
    for c, k, padrao in itens:
        novo = c in marcados
        if bool(SS.get(k, padrao)) != novo:
            SS[k] = novo
            _mudou(k, INI, SS.get("sint_versao"))


def _gerar_para(alvo: list[dict], clientes: list[str]):
    """Botão Gerar bullet para...: a equipe escolhe o cliente e o modelo escreve o bullet das notícias que ele
    ainda não tem, sem o filtro de tema do prompt (ss.REGRA_FORCAR). Uma chamada por cliente."""
    if not GEMINI_API_KEY:
        st.error("Faltou a GEMINI_API_KEY nos Secrets.")
        return
    U = ss.normalizar_url
    ja = {c: {U(b.get("url", "")) for b in bullets.get(c, [])} for c in clientes}
    quem = comp.quem_curto(_quem()) or "Alguém"
    quando = comp.hora_curta(comp.agora())
    # notícia que outro cliente já tem: vai o mesmo texto (com as edições da equipe), sem chamar o modelo
    n_copia = 0
    for n in alvo:
        u = U(n["url"])
        fonte = next(((c2, i2, b2) for c2 in bullets for i2, b2 in enumerate(bullets[c2]) if U(b2.get("url", "")) == u), None)
        if not fonte:
            continue
        c2, i2, b2 = fonte
        tit, txt = SS.get(f"sb_{c2}_{i2}_t", b2["titulo"]), SS.get(f"sb_{c2}_{i2}_x", b2["texto"])
        sec_comum = next((b3["secao"] for c3 in bullets if c3 != "IDEC" for b3 in bullets[c3] if U(b3.get("url", "")) == u), "Executivo")
        for c in clientes:
            if u in ja[c]:
                continue
            if c == "IDEC":
                sec = (ss.AREA_CONJUNTURA_IDEC if ss.e_conjuntura(n.get("secao", ""))
                       else ss.secao_da_audiencia({"titulo": tit, "texto": txt}, "IDEC"))
            else:
                sec = sec_comum
            bullets.setdefault(c, []).append({**b2, "secao": sec, "titulo": tit, "texto": txt,
                                              "adicionado": f"{quem} levou para o cliente, {quando}"})
            ja[c].add(u)
            n_copia += 1
    alvo = [n for n in alvo if any(U(n["url"]) not in ja[c] for c in clientes)]
    if not alvo:
        SS["sint_bullets"] = bullets
        for k in ("sint_arquivos", "sint_emails"):
            SS.pop(k, None)
        if n_copia and SS.get("sint_versao"):
            _gravar(INI, {"bullets": bullets})
        SS["_toast"] = f"{plural(n_copia, 'bullet levado', 'bullets levados')} com o texto que já existia."
        st.rerun()
    with st.spinner(f"Lendo {plural(len(alvo), 'notícia', 'notícias')} de novo..."):
        lidas = [n for n in ss.baixar_todas(alvo) if n.get("texto")]
    if not lidas:
        st.warning("Não consegui ler a notícia de novo. Use Adicionar bullet na aba do cliente.")
        return
    client = genai.Client(api_key=GEMINI_API_KEY)
    novas_div, cache_props = div.get("proposicoes") or [], {}

    def _um(c):
        pend = [n for n in lidas if U(n["url"]) not in ja[c]]
        if not pend:
            return c, [], None
        try:
            return c, ss.gerar_bullets(client, GEMINI_MODEL, c, pend, INI, novas_div, cache_props, forcar=True), None
        except Exception as e:  # noqa: BLE001
            return c, [], f"{type(e).__name__}: {e}"[:200]

    n_add, falhas = n_copia, []
    urls_novas = set()
    with st.spinner(f"Gerando para {', '.join(ss.CLIENTES[c]['titulo'] for c in clientes)}..."), ThreadPoolExecutor(5) as ex:
        for c, bl, err in ex.map(_um, clientes):
            extras = []
            for b in bl:
                if U(b.get("url", "")) in ja[c]:
                    continue
                ja[c].add(U(b.get("url", "")))
                urls_novas.add(U(b.get("url", "")))
                extras.append({**b, "adicionado": f"{quem} gerou para o cliente, {quando}"})
            bullets.setdefault(c, []).extend(extras)
            n_add += len(extras)
            if err:
                falhas.append(f"{ss.CLIENTES[c]['titulo']} ({err})")
    ss.unificar_por_noticia(bullets, urls_novas)  # gerada para vários clientes de uma vez: um texto só
    SS["sint_bullets"] = bullets
    for k in ("sint_arquivos", "sint_emails"):
        SS.pop(k, None)
    if n_add and SS.get("sint_versao"):
        _gravar(INI, {"bullets": bullets})
    SS["_toast"] = (f"{plural(n_add, 'bullet gerado', 'bullets gerados')}."
                    + (f" Falhou: {'; '.join(falhas)}" if falhas else ""))
    st.rerun()


def _popover_gerar(chave: str, rotulo: str, alvo: list[dict], opcoes: list[str], explica: str):
    if not opcoes or not alvo:
        return
    with st.popover(rotulo, icon=":material/auto_awesome:", key=f"gp_{chave}"):
        st.markdown(f'<p class="eg-explica">{esc(explica)}</p>', unsafe_allow_html=True)
        escolhidos_g = st.pills("Clientes", opcoes, selection_mode="multi", key=f"gp_{chave}_c",
                                format_func=lambda c: ss.CLIENTES[c]["titulo"])
        if st.button("Gerar", type="primary", key=f"gp_{chave}_go", disabled=not escolhidos_g):
            _gerar_para(alvo, list(escolhidos_g))


def _grupo(chave: str, cabeca_html: str, itens: list[tuple[str, str, bool]], render, sem: list[str], nota: str = "",
           gerar: tuple[list[dict], list[str]] | None = None):
    """Notícia (ou audiência) da Divisão: título, botões dos clientes que têm bullet dela (ligado =
    vai para o Word), quem ficou sem e, embaixo, o bullet de cada cliente."""
    with st.container(key=f"nt_{chave}"):
        st.markdown(cabeca_html, unsafe_allow_html=True)
        if itens:
            clis = list(dict.fromkeys(c for c, _, _ in itens))
            # estado dos botões vem sempre das chaves dos bullets (que a equipe também muda)
            SS[f"tm_{chave}"] = [c for c in clis if any(SS.get(k, p) for c2, k, p in itens if c2 == c)]
            st.pills("Clientes", clis, selection_mode="multi", key=f"tm_{chave}",
                     format_func=lambda c: ss.CLIENTES[c]["titulo"], label_visibility="collapsed",
                     on_change=_pills_clientes, args=(f"tm_{chave}", itens))
        meta = []
        if sem:
            meta.append("Sem bullet: " + ", ".join(ss.CLIENTES[c]["titulo"] for c in sem))
        if nota:
            meta.append(nota)
        if meta:
            st.markdown(f'<p class="sx-semcli">{esc("; ".join(meta))}</p>', unsafe_allow_html=True)
        if gerar:
            _popover_gerar(chave, "Gerar bullet para...", gerar[0], gerar[1],
                           "Se algum cliente já tem esta notícia, o escolhido recebe o mesmo texto. Se nenhum tem, "
                           "o modelo escreve o bullet, sem o filtro de tema, e leva alguns segundos.")
    render()


# Na vista por tema só o primeiro cliente de cada card desenha os campos e nenhuma chave de bullet é
# desenhada; o Streamlit apaga o valor de widget que some da tela, e o texto ou a chave dos outros
# clientes voltaria ao original. Regravar o valor pela sessão o desliga do widget e ele fica.
for _k in [k for k in SS.keys() if str(k).startswith(("sb_", "au_")) and str(k).endswith(("_t", "_x", "_on", "_s"))]:
    SS[_k] = SS[_k]

VISAO = st.segmented_control("Organizar os bullets", ["Por tema", "Por cliente"], default="Por tema",
                             key="sx_visao", label_visibility="collapsed") or "Por tema"
POR_TEMA = VISAO == "Por tema"

if POR_TEMA:
    st.markdown('<p class="eg-explica">Na ordem da Divisão semanal. Em cada notícia, os botões mostram os clientes '
                'que receberam bullet dela: desmarcar tira o bullet daquele cliente do Word e do email. '
                'Cada notícia tem um texto só, para todos os clientes marcados; Editar muda o texto de todos. '
                'Para levar a notícia a quem ficou sem, use Gerar bullet para... na notícia ou Gerar o tema para... no tema.</p>',
                unsafe_allow_html=True)

    def _u(url: str) -> str:
        return ss.normalizar_url(url or "")

    por_url, vistas = {}, {}
    for n in nots_validas:
        if _u(n["url"]):
            vistas.setdefault(_u(n["url"]), n)
    soltos = []
    for c in abas:
        for i, b in enumerate(bullets[c]):
            u = _u(b.get("url"))
            (por_url.setdefault(u, []) if u in vistas else soltos).append((c, i, b))

    com_versoes = [ms for ms in ([_membro_bullet(c, i, b) for c, i, b in its] for its in por_url.values())
                   if len({_atual(m) for m in ms}) > 1]
    if com_versoes:
        with st.container(horizontal=True, vertical_alignment="center", key="sx_juntar"):
            st.markdown(f'<p class="eg-explica" style="margin:0">{esc(plural(len(com_versoes), "notícia tem", "notícias têm"))} '
                        'um texto diferente para cada cliente (rodada gerada antes de 03/12 ou edição feita num cliente só).</p>',
                        unsafe_allow_html=True)
            st.button("Usar um texto só por notícia", icon=":material/merge:", on_click=_juntar_versoes,
                      args=(com_versoes,), help="Em cada notícia, a versão mais parecida com as outras passa a valer para "
                      "todos os clientes. As edições ficam gravadas para a equipe como qualquer edição.")

    for sec in dict.fromkeys(n.get("secao", "") for n in vistas.values()):
        nots_sec = [n for n in vistas.values() if n.get("secao", "") == sec]
        n_bul = sum(len(por_url.get(_u(n["url"]), [])) for n in nots_sec)
        secao(sec or "Sem tema", f'{plural(len(nots_sec), "notícia", "notícias")}, {plural(n_bul, "bullet", "bullets")}',
              COR["dest"], "Notícias deste tema na Divisão e o bullet de cada cliente.", menor=True)
        lidas_sec = [n for n in nots_sec if not n.get("erro")]
        com_falta = [c for c in abas if any(c not in {c2 for c2, _, _ in por_url.get(_u(n["url"]), [])} for n in lidas_sec)]
        _popover_gerar("t" + comp.chave_de(sec)[:12], "Gerar o tema para...", lidas_sec, com_falta, "O modelo escreve, para cada cliente escolhido, o bullet das notícias deste tema que "
                       "ele ainda não tem, sem o filtro de tema. Leva alguns segundos.")
        for n in nots_sec:
            u = _u(n["url"])
            itens_b = por_url.get(u, [])
            tit_n = n.get("titulo") or n.get("fonte_titulo") or n["url"]
            sem = [c for c in abas if c not in {c2 for c2, _, _ in itens_b}]
            faltam = list(sem)
            nota = ""
            if not itens_b:
                sem = []
                nota = ("Notícia não lida, ficou sem bullet" if n.get("erro")
                        else "Nenhum cliente recebeu bullet desta notícia")
            _grupo(comp.chave_de(u)[:12], f'<p class="sx-not">{_a(n["url"], tit_n)}</p>',
                   [(c, f"sb_{c}_{i}_on", True) for c, i, _ in itens_b],
                   lambda itens_b=itens_b, u=u, n=n: _cards_juntos(comp.chave_de(u)[:12],
                                                                   [_membro_bullet(c, i, b) for c, i, b in itens_b], n["url"]),
                   sem, nota,
                   gerar=None if n.get("erro") else ([n], faltam))

    auds_todas = [(c, ka, a) for c in abas for ka, a in _auds_de(c)]
    if auds_todas:
        grupos_a = {}
        for c, ka, a in auds_todas:
            grupos_a.setdefault((a["titulo"], a["url"]), []).append((c, ka, a))
        secao("Audiências públicas", plural(len(grupos_a), "audiência", "audiências"), COR["dest"],
              "Relatórios de audiências públicas da Divisão, com os clientes marcados nela.", menor=True)
        for (t_a, u_a), its in grupos_a.items():
            _grupo("au" + comp.chave_de(t_a + u_a)[:12], f'<p class="sx-not">{_a(u_a, t_a)}</p>',
                   [(c, f"{ka}_on", _aud_padrao(a)) for c, ka, a in its],
                   lambda its=its, t_a=t_a, u_a=u_a: _cards_juntos(
                       "au" + comp.chave_de(t_a + u_a)[:12], [_membro_aud(c, ka, a) for c, ka, a in its], u_a,
                       chip("Audiência pública")
                       + (chip("marcada com ? na Divisão", "duvida") if any(a["duvida"] for _, _, a in its) else "")),
                   [])

    if soltos:
        secao("Fora da Divisão", plural(len(soltos), "bullet", "bullets"), COR["dest"],
              "Bullets adicionados à mão ou com link que não está na Divisão.", menor=True)
        for c, i, b in soltos:
            _card_bullet(c, i, b, True)
    if not por_url and not soltos and not auds_todas:
        vazio("Nenhuma notícia da semana tem relação direta com os temas dos clientes.")
    st.markdown('<p class="eg-explica" style="margin-top:22px">Por cliente: clipping, bullet adicionado à mão, '
                'novas proposições, movimentações e DOU.</p>', unsafe_allow_html=True)

tabs = st.tabs([f"{ss.CLIENTES[c]['titulo']} ({len(bullets[c]) + len(_auds_de(c))})" for c in abas])
for c, tab in zip(abas, tabs):
    with tab:
        novas = _novas_de(c)
        movs_c = _movs_de(c)
        atos = dou_por_cli.get(c, [])
        auds = _auds_de(c)
        nums = [("dest", len(bullets[c]) + len(clipping.get(c, [])) + len(auds), "destaques" if c != "IDEC" else "destaques por área"),
                ("novas", len(novas), "novas proposições"),
                ("movs", "-" if c == "Desiderata" else len(movs_c), "movimentações na semana"),
                ("dou", len(atos), "atos no DOU")]
        st.markdown('<div class="eg-nums">' + "".join(
            f'<div class="eg-num"><div class="v"><i style="background:{COR[k]}"></i>{v}</div><div class="d">{esc(d)}</div></div>'
            for k, v, d in nums) + "</div>", unsafe_allow_html=True)

        if clipping.get(c):
            secao("Clipping da semana", plural(len(clipping[c]), "matéria", "matérias"), COR["dest"],
                  "Seção de clipping da Divisão: título e lide da própria matéria, sem reescrever.", menor=True)
            for i, cl in enumerate(clipping[c]):
                _item(f"sc_{c}_{i}", f'<p class="sx-h">{_a(cl["url"], cl["titulo"])}</p>'
                                     f'<p class="sx-txt">{esc(cl["lide"])}</p>')

        if POR_TEMA:
            n_dest = len(bullets[c]) + len(auds)
            secao("Destaques", plural(n_dest, "bullet", "bullets") if n_dest else "", COR["dest"], menor=True)
            st.markdown('<p class="eg-explica">Os bullets do cliente estão acima, por tema. '
                        'Para vê-los aqui, escolha Por cliente no topo da seção.</p>', unsafe_allow_html=True)
        else:
            for sec in ss.secoes_do_cliente(c):
                doses = [(i, b) for i, b in enumerate(bullets[c]) if b["secao"] == sec]
                auds_sec = [(k, a) for k, a in auds if a["secao"] == sec]
                if not doses and not auds_sec:
                    continue
                secao(sec if c == "IDEC" else f"Destaques {sec}", plural(len(doses) + len(auds_sec), "bullet", "bullets"),
                      COR["dest"],
                      "Gerados só com as notícias da Divisão e os temas do cliente; no fim, os relatórios de audiências "
                      "públicas marcados para o cliente na Divisão. Editar muda título e texto; "
                      "a chave tira o bullet do Word e do email.", menor=True)
                for i, b in doses:
                    _card_bullet(c, i, b)
                for ka, a in auds_sec:
                    _card_aud(c, ka, a)
            if not bullets[c] and not clipping.get(c) and not auds:
                secao("Destaques", "", COR["dest"], menor=True)
                vazio("Nenhuma notícia da semana tem relação direta com os temas do cliente.")
        with st.popover("Adicionar bullet", icon=":material/add:", key=f"nb_{c}_pop"):
            escolhida = st.selectbox(
                "Notícia da Divisão (opcional)", [None] + nots_validas,
                format_func=lambda n: "Colar outro link manualmente" if n is None
                else f"[{n.get('secao', '')}] {(n.get('titulo') or n['url'])[:75]}",
                key=f"nb_{c}_not",
            )
            if escolhida and escolhida.get("titulo"):
                st.caption(escolhida["titulo"])
            url_manual = "" if escolhida else st.text_input(
                "Link da notícia (opcional)", key=f"nb_{c}_url", placeholder="https://..."
            )
            sec_nb = st.selectbox("Seção", ss.secoes_do_cliente(c), key=f"nb_{c}_sec")
            tema_nb = st.text_input(
                "Tema (opcional)", key=f"nb_{c}_tema",
                placeholder="Se vazio, usa a seção da notícia escolhida",
            )
            tit_nb = st.text_input("Título", key=f"nb_{c}_tit", placeholder="Frase no presente resumindo o fato.")
            txt_nb = st.text_area("Texto", key=f"nb_{c}_txt", height=130,
                                  placeholder="Um parágrafo de 3 a 4 linhas com os fatos essenciais.",
                                  help="Para pôr link, adicione o bullet e use Editar, ou escreva `[trecho](https://...)`.")
            if st.button("Adicionar à síntese", type="primary", key=f"nb_{c}_go",
                         disabled=not (tit_nb.strip() and txt_nb.strip())):
                quem = comp.quem_curto(_quem()) or "Alguém"
                novo = {
                    "url": (escolhida["url"] if escolhida else url_manual).strip(),
                    "secao": sec_nb,
                    "tema": tema_nb.strip() or (escolhida.get("secao", "") if escolhida else ""),
                    "titulo": tit_nb.strip(),
                    "texto": txt_nb.strip(),
                    "documentos": [],
                    "fonte_titulo": escolhida.get("titulo", "") if escolhida else "",
                    "adicionado": f"{quem} adicionou, {comp.hora_curta(comp.agora())}",
                }
                for kf in (f"nb_{c}_not", f"nb_{c}_url", f"nb_{c}_tema", f"nb_{c}_tit", f"nb_{c}_txt"):
                    SS.pop(kf, None)
                _acrescentar_bullet(c, novo, f"Bullet adicionado em {ss.CLIENTES[c]['titulo']}.")

        secao("Novas proposições", plural(len(novas), "proposição", "proposições") if novas else "", COR["novas"],
              "Da tabela NOVAS PROPOSIÇÕES da Divisão. As marcadas com ? entram desligadas. "
              "Cada uma entra na lista de acompanhadas do cliente.", menor=True)
        if not novas:
            vazio("Nenhuma proposição nova marcada para o cliente na Divisão.")
        for kp, p in zip(_k_novas(c, novas), novas):
            duvida = any(x == c and d for x, d in p["clientes"])
            _item(kp,
                  (f'<div class="sx-top">{chip("marcada com ? na Divisão", "duvida")}</div>' if duvida else "")
                  + f'<p class="sx-h">{_a(p.get("link", ""), p["proposicao"])}</p>'
                  f'<p class="sx-ementa">{esc(p["ementa"])}</p>'
                  + (f'<p class="sx-meta">Autoria: {esc(p["autor"])}</p>' if p.get("autor") else ""), valor=not duvida)

        url_m = ss.url_datapolicy(c)
        secao("Movimentações da semana", plural(len(movs_c), "proposição", "proposições") if movs_c else "", COR["movs"],
              "Último andamento da semana de cada proposição que o cliente acompanha, consultado na Câmara e no Senado.",
              menor=True)
        if c == "Desiderata":
            vazio("Proposições do Desiderata são de Niterói e do RJ; entram à mão.")
        else:
            if url_m:
                st.markdown(f'<p class="eg-explica">Fonte: Câmara e Senado, <a href="{url_m}" target="_blank">'
                            'conferir no DataPolicy</a></p>', unsafe_allow_html=True)
            if movs_por_cli is None:
                vazio("Não consegui consultar a Câmara e o Senado agora.")
            elif not movs_c:
                if (movs_por_cli or {}).get(ss.ERRO_CAMARA):
                    vazio(f"Nenhuma proposição do Senado andou na semana. (A API da Câmara estava indisponível: {movs_por_cli[ss.ERRO_CAMARA]}; use a planilha do DataPolicy abaixo se precisar das movimentações da Câmara).")
                else:
                    vazio("Nenhuma proposição acompanhada andou na semana.")
            for km, m in zip(_k_movs(c, movs_c), movs_c):
                casa = "Senado" if "senado" in (m.get("link") or "") else ("Câmara" if "camara" in (m.get("link") or "") else "")
                quem = "; ".join(x for x in [m.get("autor") and f"Autoria: {esc(m['autor'])}",
                                              m.get("relator") and f"Relatoria: {esc(m['relator'])}"] if x)
                teor = f'<span class="teor">{_a(m["teor"], "inteiro teor ↗")}</span>' if m.get("teor") else ""
                _item(km,
                      f'<div class="sx-top">{chip(m.get("data"), "data")}{chip(m.get("orgao"), "org")}{chip(casa)}</div>'
                      f'<p class="sx-h">{_a(m.get("link", ""), m["proposicao"])}{teor}</p>'
                      f'<p class="sx-ementa">{esc(m.get("ementa", ""))}</p>'
                      f'<p class="sx-and"><span>Andamento</span>{esc(m.get("andamento", ""))}</p>'
                      + (f'<p class="sx-meta">{quem}</p>' if quem else ""), valor=not ss.mov_rotina(m))
            if url_m:
                with st.expander("Acrescentar do DataPolicy (XLSX/CSV)"):
                    st.markdown(f'<p class="eg-explica">Se faltar alguma, abra o <a href="{url_m}" target="_blank">'
                                'painel do DataPolicy</a>, exporte em Excel ou CSV e suba o arquivo. O que já está acima '
                                'não se repete.</p>', unsafe_allow_html=True)
                    xls = st.file_uploader("Planilha do DataPolicy", type=["xls", "xlsx", "csv"], key=f"xls_{c}",
                                           label_visibility="collapsed")
                    if xls is not None and SS.get(f"xls_lido_{c}") != (xls.name, xls.size):
                        try:
                            ja = {m["proposicao"].upper() for m in (movs_por_cli or {}).get(c, [])}
                            extra = [m for m in ss.ler_movimentacoes(xls.getvalue(), xls.name, INI, FIM)
                                     if m["proposicao"].upper() not in ja]
                            SS.setdefault("sint_movs_xls", {})[c] = extra
                            SS[f"xls_lido_{c}"] = (xls.name, xls.size)
                            if SS.get("sint_versao"):
                                _gravar(INI, {"movs_xls": SS["sint_movs_xls"]})
                            st.rerun()
                        except Exception as e:  # noqa: BLE001
                            st.error(f"Não consegui ler o arquivo: {e}")

        secao("Novas publicações (DOU)", plural(len(atos), "ato", "atos") if atos else "", COR["dou"],
              "Atos que a equipe separou para o cliente na seção DOU da Divisão semanal.", menor=True)
        if not atos:
            vazio("Nenhum ato do DOU com este cliente na Divisão.")
        for kd, a in zip(_k_dou(c, atos), atos):
            chip_duvida = chip("marcado com ? na Divisão", "duvida") if a.get("duvida") else ""
            resumo = SS.get(f"{kd}_x", a.get("resumo", ""))

            def _editar_dou(kd=kd, a=a):
                _campo(st.text_area, "Resumo", f"{kd}_x", a.get("resumo", ""), height=150)
                _campo_link(f"{kd}_x", a.get("resumo", ""))

            _item(kd,
                  f'<div class="sx-top">{chip_duvida}{chip(a.get("publicado"), "data")}{chip(a.get("orgao_topo") or a.get("orgao"), "org")}</div>'
                  f'<p class="sx-h">{_a(a["link"], a["ato"])}</p>'
                  f'<p class="sx-ementa">{_com_links(resumo)}</p>'
                  + (f'<p class="sx-meta">{esc(a["orgao"])}</p>' if a.get("orgao") else ""),
                  valor=_dou_padrao(a), editar=_editar_dou)


def _bullets_por_tema() -> list[tuple[str, list[dict]]]:
    """Para o Word com todos os clientes: os bullets ligados, na ordem da vista por tema (temas da
    Divisão, audiências, fora da Divisão), um por texto, com os clientes que recebem cada um."""
    def _u(url: str) -> str:
        return ss.normalizar_url(url or "")

    def _sec(c: str, sec: str) -> str:
        return sec if c == "IDEC" else f"Destaques {sec}"

    vistas = {}
    for n in nots_validas:
        if _u(n["url"]):
            vistas.setdefault(_u(n["url"]), n)
    por_url, soltos = {}, []
    for c in abas:
        for i, b in enumerate(bullets[c]):
            if not SS.get(f"sb_{c}_{i}_on", True):
                continue
            item = {**b, "titulo": SS.get(f"sb_{c}_{i}_t", b["titulo"]), "texto": SS.get(f"sb_{c}_{i}_x", b["texto"]),
                    "c": c}
            u = _u(b.get("url"))
            (por_url.setdefault(u, []) if u in vistas else soltos).append(item)

    def _juntar(itens: list[dict]) -> list[dict]:
        versoes: dict[tuple[str, str], dict] = {}
        for it in itens:
            v = versoes.setdefault((it["titulo"], it["texto"]), {**it, "clientes": []})
            v["clientes"].append((it["c"], _sec(it["c"], it["secao"])))
        return list(versoes.values())

    temas: dict[str, list[dict]] = {}
    for u, n in vistas.items():
        if u in por_url:
            temas.setdefault(n.get("secao", "") or "Sem tema", []).extend(_juntar(por_url[u]))
    auds = {}
    for c in abas:
        for ka, a in _auds_de(c):
            if SS.get(f"{ka}_on", _aud_padrao(a)):
                auds.setdefault((a["titulo"], a["url"]), []).append(
                    {**a, "titulo": SS.get(f"{ka}_t", a["titulo"]), "texto": SS.get(f"{ka}_x", a["texto"]), "c": c})
    saida = list(temas.items())
    if auds:
        saida.append(("Audiências públicas", [v for its in auds.values() for v in _juntar(its)]))
    if soltos:
        por_link: dict[str, list[dict]] = {}
        for it in soltos:
            por_link.setdefault(_u(it.get("url")) or f"sem-link-{id(it)}", []).append(it)
        saida.append(("Fora da Divisão", [v for its in por_link.values() for v in _juntar(its)]))
    return saida


# ========= 3. WORD, PDF E EMAIL =========
secao("3. Word, PDF e email", cor="#962E4D", info="Síntese: o Word completo. Anexo: novas proposições, movimentações e DOU, "
      "o arquivo do botão do email (em Word e em PDF). Email: o corpo pronto para copiar e colar no Wix, com os links.")

with st.container(horizontal=True, vertical_alignment="center", key="sx_acoes"):
    gerar = st.button("Gerar arquivos", type="primary", icon=":material/description:")
    arqs = SS.get("sint_arquivos")
    if arqs and not gerar:
        st.download_button("Baixar tudo (.zip)", ss.pacote_zip(arqs), icon=":material/download:",
                           file_name=f"Sínteses {INI:%d.%m} a {FIM:%d.%m.%Y}.zip", mime="application/zip")
        geral = SS.get("sint_geral")
        if geral:
            nome_g, dados_g, n_g = geral
            st.download_button(f"{ss.GERAL} ({n_g})", dados_g, file_name=nome_g, mime=DOCX,
                               icon=":material/download:", key="sx_baixar_geral",
                               help="Para revisão interna, fora do zip: todos os bullets da semana dos clientes de Saúde em um Word só, "
                                    "na ordem da Divisão, cada um uma vez, com os clientes que recebem. "
                                    "As correções voltam para cá pelo Editar de cada notícia.")

if gerar:
    arquivos, emails = {}, {}
    with st.spinner("Montando o Word de cada cliente..."):
        for c in abas:
            bl = []
            for i, b in enumerate(bullets[c]):
                if SS.get(f"sb_{c}_{i}_on", True):
                    bl.append({**b, "titulo": SS.get(f"sb_{c}_{i}_t", b["titulo"]),
                               "texto": SS.get(f"sb_{c}_{i}_x", b["texto"])})
            # audiências no fim da seção, depois dos bullets de notícia
            bl += [{**a, "titulo": SS.get(f"{k_}_t", a["titulo"]), "texto": SS.get(f"{k_}_x", a["texto"])}
                   for k_, a in _auds_de(c) if SS.get(f"{k_}_on", _aud_padrao(a))]
            cl = [x for i, x in enumerate(clipping.get(c, [])) if SS.get(f"sc_{c}_{i}", True)]
            _nv, _dc, _mv = _novas_de(c), dou_por_cli.get(c, []), _movs_de(c)
            novas = [p for k_, p in zip(_k_novas(c, _nv), _nv)
                     if SS.get(k_, not any(x == c and d for x, d in p["clientes"]))]
            atos = [{**a, "resumo": SS.get(f"{k_}_x", a.get("resumo", ""))}
                    for k_, a in zip(_k_dou(c, _dc), _dc) if SS.get(k_, _dou_padrao(a))]
            movs = [m for k_, m in zip(_k_movs(c, _mv), _mv) if SS.get(k_, not ss.mov_rotina(m))]
            modelo = (MODELO_IDEC if c == "IDEC" else MODELO).read_bytes()
            nome = ss.nome_arquivo(c, INI, FIM)
            arquivos[nome] = ss.gerar_docx(modelo, c, PERIODO, bl, cl, novas, movs, atos)
            if novas or movs or atos:
                arquivos[nome.replace(".docx", " - anexo.docx")] = ss.gerar_docx(
                    modelo, c, PERIODO, [], None, novas, movs, atos, so_anexo=True)
            emails[c] = ss.html_email(c, PERIODO, bl, cl)
            arquivos[nome.replace(".docx", " - email.html")] = emails[c].encode("utf8")
    if ss.pdf_disponivel():
        with st.spinner("Convertendo para PDF..."):
            arquivos.update(ss.docx_para_pdf({k: v for k, v in arquivos.items() if k.endswith(".docx")}, str(FONTES)))
    temas_g = _bullets_por_tema()
    n_g = sum(len(its) for _, its in temas_g)
    SS["sint_geral"] = (ss.nome_arquivo_geral(INI, FIM), ss.gerar_geral(MODELO.read_bytes(), PERIODO, temas_g), n_g) if n_g else None
    SS["sint_arquivos"], SS["sint_emails"] = arquivos, emails
    st.rerun()

arqs = SS.get("sint_arquivos")
if arqs:
    tem_pdf = any(k.endswith(".pdf") for k in arqs)
    with st.container(key="sx_entregas"):
        larg = [0.28, 0.22, 0.32, 0.18]
        with st.container(key="lin_cab"):
            for col, t in zip(st.columns(larg, vertical_alignment="center"), ["Cliente", "Síntese", "Anexo", "Email"]):
                col.markdown(f'<div class="sx-th">{t}</div>', unsafe_allow_html=True)
        for k, c in enumerate(abas):
            nome = ss.nome_arquivo(c, INI, FIM)
            anexo = nome.replace(".docx", " - anexo.docx")
            n_on = (sum(1 for i in range(len(bullets[c])) if SS.get(f"sb_{c}_{i}_on", True))
                    + sum(1 for k_, a in _auds_de(c) if SS.get(f"{k_}_on", _aud_padrao(a))))
            _nv, _dc, _mv = _novas_de(c), dou_por_cli.get(c, []), _movs_de(c)
            n_mov = sum(1 for k_, m in zip(_k_movs(c, _mv), _mv) if SS.get(k_, not ss.mov_rotina(m)))
            n_novas = sum(1 for k_, p in zip(_k_novas(c, _nv), _nv)
                          if SS.get(k_, not any(x == c and d for x, d in p["clientes"])))
            n_dou = sum(1 for k_, a in zip(_k_dou(c, _dc), _dc) if SS.get(k_, _dou_padrao(a)))
            tem_anx = (n_novas + n_mov + n_dou) > 0
            with st.container(key=f"lin_{k}"):
                c0, c1, c2, c3 = st.columns(larg, vertical_alignment="top")
                sub_cli = [plural(n_on, "bullet", "bullets")]
                if clipping.get(c):
                    sub_cli.append(plural(len(clipping[c]), "clipping", "clippings"))
                c0.markdown(f'<p class="sx-cli">{esc(ss.CLIENTES[c]["titulo"])}<span>{", ".join(sub_cli)}</span></p>',
                            unsafe_allow_html=True)
                with c1:
                    with st.container(horizontal=True, gap="small"):
                        if nome in arqs:
                            st.download_button("Word", arqs[nome], file_name=nome, mime=DOCX, key=f"dl_{k}_sin_w",
                                               icon=":material/description:")
                        pdf = nome.replace(".docx", ".pdf")
                        if pdf in arqs:
                            st.download_button("PDF", arqs[pdf], file_name=pdf, mime="application/pdf",
                                               key=f"dl_{k}_sin_p", icon=":material/picture_as_pdf:")
                    st.markdown('<div class="sx-anx-sub" style="visibility:hidden;">&nbsp;</div>', unsafe_allow_html=True)
                with c2:
                    if tem_anx:
                        with st.container(horizontal=True, gap="small"):
                            if anexo in arqs:
                                st.download_button("Word", arqs[anexo], file_name=anexo, mime=DOCX, key=f"dl_{k}_anx_w",
                                                   icon=":material/description:")
                            pdf = anexo.replace(".docx", ".pdf")
                            if pdf in arqs:
                                st.download_button("PDF", arqs[pdf], file_name=pdf, mime="application/pdf",
                                                   key=f"dl_{k}_anx_p", icon=":material/picture_as_pdf:")
                        itens_anx = []
                        if n_novas:
                            itens_anx.append(plural(n_novas, "nova", "novas"))
                        if n_mov:
                            itens_anx.append(plural(n_mov, "mov", "movs"))
                        if n_dou:
                            itens_anx.append(plural(n_dou, "ato no DOU", "atos no DOU"))
                        st.markdown(f'<div class="sx-anx-sub">{", ".join(itens_anx)}</div>', unsafe_allow_html=True)
                    else:
                        st.markdown('<div class="sx-sem-anx"><span class="sx-tag-vazio">Sem anexo</span></div>'
                                    '<div class="sx-anx-sub">Nenhuma proposição ou ato</div>',
                                    unsafe_allow_html=True)
                corpo = (SS.get("sint_emails") or {}).get(c)
                if corpo:
                    with c3, st.popover("Ver email", icon=":material/mail:"):
                        conteudo = corpo.split("<body", 1)[-1].split(">", 1)[-1].rsplit("</body>", 1)[0]
                        cid = f"em_{k}_{re.sub(r'[^a-zA-Z0-9]', '_', c)}"
                        btn_copy_html = f"""
                        <div style="display:flex; justify-content:flex-end; margin-bottom:12px;">
                            <button id="btn_{cid}" type="button" style="
                                background: #192D4E; color: #FFFFFF; border: none; border-radius: 4px;
                                padding: 6px 12px; font-size: 13px; font-weight: 600; cursor: pointer;
                                transition: background 0.2s;
                            ">Copiar email formatado</button>
                        </div>
                        <div id="cnt_{cid}" class="sx-email">{conteudo}</div>
                        <script>
                        (function() {{
                            function setup() {{
                                const btn = document.getElementById("btn_{cid}");
                                const cnt = document.getElementById("cnt_{cid}");
                                if (!btn || !cnt) {{ setTimeout(setup, 40); return; }}
                                btn.onclick = function() {{
                                    const htmlData = cnt.innerHTML;
                                    const textData = cnt.innerText || cnt.textContent;
                                    let ok = false;
                                    try {{
                                        const listener = function(e) {{
                                            e.clipboardData.setData("text/html", htmlData);
                                            e.clipboardData.setData("text/plain", textData);
                                            e.preventDefault();
                                        }};
                                        document.addEventListener("copy", listener);
                                        ok = document.execCommand("copy");
                                        document.removeEventListener("copy", listener);
                                    }} catch(e) {{}}
                                    if (!ok && navigator.clipboard && window.ClipboardItem) {{
                                        try {{
                                            const bHtml = new Blob([htmlData], {{ type: "text/html" }});
                                            const bText = new Blob([textData], {{ type: "text/plain" }});
                                            navigator.clipboard.write([new ClipboardItem({{ "text/html": bHtml, "text/plain": bText }})]).then(() => {{
                                                sucesso();
                                            }});
                                            return;
                                        }} catch(e) {{}}
                                    }}
                                    if (ok) {{
                                        sucesso();
                                    }} else {{
                                        btn.innerText = "Erro ao copiar";
                                    }}
                                    function sucesso() {{
                                        btn.innerText = "Copiado!";
                                        btn.style.background = "#265C4B";
                                        setTimeout(function() {{
                                            btn.innerText = "Copiar email formatado";
                                            btn.style.background = "#192D4E";
                                        }}, 2500);
                                    }}
                                }};
                            }}
                            setup();
                        }})();
                        </script>
                        """
                        st.html(btn_copy_html, unsafe_allow_javascript=True)
    if not tem_pdf:
        st.markdown('<p class="sx-nota">O PDF não está disponível neste servidor; baixe o Word e exporte pelo Word ou pelo Docs.</p>',
                    unsafe_allow_html=True)
    st.markdown('<p class="sx-nota">Email: abra "Ver email", clique em "Copiar email formatado" e cole no Wix; os links e negritos vão junto.</p>',
                unsafe_allow_html=True)

_etapas()
