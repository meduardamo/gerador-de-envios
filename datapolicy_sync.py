"""Sincroniza as abas Acompanhadas e Acompanhadas Educação a partir do DataPolicy.

Dois modos de uso:
1. Arquivos exportados do painel do DataPolicy (.xlsx, .xls ou .csv), funciona já:
   python datapolicy_sync.py arquivos --dry-run ISG_datapolicy.xlsx
2. Direto do DataPolicy MCP (quando houver DATAPOLICY_TOKEN ou DATAPOLICY_REFRESH_TOKEN):
   python datapolicy_sync.py mcp --area todas

Por padrão, FMCSV fica de fora da sincronização em massa do modo `mcp` (a aba atual tem
recorte curado pelos 18 subtemas; passe `--incluir-fmcsv` para incluir).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import requests

import sintese_educacao_core as se
import sintese_semana_core as ss

MCP_URL = "https://mcp.datapolicy.co/mcp/eixo-estrategia-politica"
TOKEN_URL = "https://mcp.datapolicy.co/token"
CLIENT_ID_PADRAO = "eixo-estrategia-politica"

CONTEXTOS_SAUDE: dict[str, int] = {
    c: v["datapolicy"] for c, v in ss.CLIENTES.items() if v.get("datapolicy")
}
CONTEXTOS_EDUCACAO: dict[str, int] = dict(se.DATAPOLICY)

_APELIDOS_CTX = {
    "cactus": "Cactus",
    "unfpa": "UNFPA",
    "idec": "IDEC",
    "ieps": "IEPS",  # saiu em 18/12/2026: reconhecer para a linha ser descartada, não cair no cliente do arquivo
    "vital": "Vital",
    "vital strategies": "Vital",
    "umane": "Umane",
    "infinis": "Infinis",
    "coletivo": "Coletivo",
    "coletivo feminista": "Coletivo",
    "asbai": "ASBAI",
    "isg": "ISG",
    "instituto sonho grande": "ISG",
    "iu": "IU",
    "instituto unibanco": "IU",
    "fmcsv": "FMCSV",
    "fcmsv": "FMCSV",
}


def aba_do_cliente(cliente: str) -> str:
    if cliente in se.CLIENTES:
        return se.ABA_ACOMP
    if cliente in ss.CLIENTES:
        return ss.ABA_ACOMP
    raise ValueError(f"Cliente desconhecido para a Síntese: {cliente}")


def cliente_do_contexto(texto: str) -> str | None:
    """Resolve nomes de contexto/arquivo ('Saúde - IEPS', 'Educação - Instituto Sonho Grande') para a chave."""
    norm = unicodedata.normalize("NFC", texto or "").strip().lower()
    limpo = re.sub(r"[_-]+", " ", norm)
    for pedaco in sorted(_APELIDOS_CTX, key=len, reverse=True):
        if re.search(rf"\b{re.escape(pedaco)}\b", limpo):
            return _APELIDOS_CTX[pedaco]
    return None


def extrair_casa_e_id(link: str, proposicao: str = "", orgao: str = "",
                      resolver_api: bool = False) -> tuple[str, str]:
    """Extrai (Casa, ID na Casa) pelo link oficial; opcionalmente consulta APIs abertas."""
    url = (link or "").strip()
    m_cam = re.search(r"idProposicao=(\d+)", url)
    if m_cam:
        return "Câmara dos Deputados", m_cam.group(1)
    m_sen = re.search(r"senado\.leg\.br/.*/materia/(\d+)", url)
    if m_sen:
        id_proc = processo_senado(m_sen.group(1))
        if id_proc:
            return "Senado Federal", id_proc
    if resolver_api and proposicao:
        return ss.casa_e_id(proposicao)
    org_l = (orgao or "").lower()
    if "senado" in org_l:
        return "Senado Federal", ""
    if "câmara" in org_l or "camara" in org_l:
        return "Câmara dos Deputados", ""
    return "", ""


_PROCESSO_SENADO: dict[str, str] = {}


def processo_senado(codigo_materia: str) -> str:
    """Código da matéria (link do Senado e id_fonte do DataPolicy) -> id do processo, que é o que
    a aba guarda e o que ss._mov_senado consulta em /processo/{id}."""
    if codigo_materia not in _PROCESSO_SENADO:
        try:
            r = ss._get(f"{ss.SENADO}/processo", codigoMateria=codigo_materia) or []
        except Exception:  # noqa: BLE001
            r = []
        _PROCESSO_SENADO[codigo_materia] = str(r[0]["id"]) if r and r[0].get("id") else ""
    return _PROCESSO_SENADO[codigo_materia]


def _normalizar_proposicao(texto: str) -> str:
    return re.sub(r"\s+", " ", (texto or "").strip())


def extrair_linhas_arquivo(dados: bytes, nome: str, cliente_padrao: str | None = None,
                           resolver_api: bool = False) -> dict[str, list[tuple[str, str, str, str]]]:
    """Lê XLSX/XLS/CSV do DataPolicy e agrupa por aba -> [(cliente, proposicao, casa, id)]."""
    import io
    import pandas as pd

    alvo_cli = cliente_padrao or cliente_do_contexto(Path(nome).stem)
    if (nome or "").lower().endswith(".csv"):
        bruto = None
        for enc in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                bruto = pd.read_csv(io.BytesIO(dados), header=None, dtype=str, sep=None,
                                    engine="python", encoding=enc)
                break
            except Exception:  # noqa: BLE001
                continue
        if bruto is None:
            raise ValueError(f"Não consegui ler CSV: {nome}")
    else:
        try:
            bruto = pd.read_excel(io.BytesIO(dados), header=None, dtype=str)
        except Exception:  # noqa: BLE001
            bruto = pd.read_html(io.BytesIO(dados), header=None)[0].astype(str)

    linha_cab = 0
    for i in range(min(15, len(bruto))):
        vals = " | ".join(str(v).lower() for v in bruto.iloc[i].tolist())
        if ("ementa" in vals and ("nome" in vals or "identifica" in vals or "proposi" in vals)) or (
            ("órgão" in vals or "orgao" in vals) and ("nome" in vals or "sigla" in vals)
        ):
            linha_cab = i
            break
    df = bruto.iloc[linha_cab + 1:].copy()
    df.columns = [str(c).strip() for c in bruto.iloc[linha_cab].tolist()]
    df = df.fillna("")
    cols = {c.lower(): c for c in df.columns}

    c_ctx = cols.get("contexto")
    c_org = cols.get("órgão") or cols.get("orgao")
    c_nome = cols.get("nome") or cols.get("proposição") or cols.get("proposicao") or cols.get("identificação")
    c_sig, c_num, c_ano = cols.get("sigla"), cols.get("número") or cols.get("numero"), cols.get("ano")
    c_link = cols.get("link da proposição") or cols.get("link da proposicao") or cols.get("link")

    por_aba: dict[str, list[tuple[str, str, str, str]]] = {}
    for _, r in df.iterrows():
        prop = ss._limpar_celula(r.get(c_nome, "")) if c_nome else ""
        if not prop and c_sig and c_num and c_ano:
            sig, num, ano = ss._limpar_celula(r.get(c_sig)), ss._limpar_celula(r.get(c_num)), ss._limpar_celula(r.get(c_ano))
            if sig and num and ano:
                prop = f"{sig} {num}/{ano}"
        prop = _normalizar_proposicao(prop)
        if not prop:
            continue
        cli = cliente_do_contexto(ss._limpar_celula(r.get(c_ctx, ""))) if c_ctx else None
        cli = cli or alvo_cli
        if not cli or (cli not in ss.CLIENTES and cli not in se.CLIENTES):
            continue
        link = ss._limpar_celula(r.get(c_link, "")) if c_link else ""
        org = ss._limpar_celula(r.get(c_org, "")) if c_org else ""
        casa, id_ = extrair_casa_e_id(link, prop, org, resolver_api=True)
        por_aba.setdefault(aba_do_cliente(cli), []).append((cli, prop, casa, id_))
    return por_aba


# ─── Cliente Streamable HTTP do DataPolicy MCP ───────────────────────────────
def token_mcp(session: requests.Session | None = None) -> str:
    """Obtém Bearer token via DATAPOLICY_TOKEN ou troca DATAPOLICY_REFRESH_TOKEN."""
    tok = (os.getenv("DATAPOLICY_TOKEN") or "").strip()
    if tok:
        return tok
    refresh = (os.getenv("DATAPOLICY_REFRESH_TOKEN") or "").strip()
    if not refresh:
        raise RuntimeError(
            "Defina DATAPOLICY_TOKEN ou DATAPOLICY_REFRESH_TOKEN para autenticar no DataPolicy MCP."
        )
    cid = (os.getenv("DATAPOLICY_CLIENT_ID") or CLIENT_ID_PADRAO).strip()
    csec = (os.getenv("DATAPOLICY_CLIENT_SECRET") or "").strip()
    data = {"grant_type": "refresh_token", "refresh_token": refresh, "client_id": cid}
    if csec:
        data["client_secret"] = csec
    http = session or requests
    r = http.post(TOKEN_URL, data=data, timeout=30)
    r.raise_for_status()
    payload = r.json()
    access = payload.get("access_token")
    if not access:
        raise RuntimeError("Resposta do /token do DataPolicy não trouxe access_token.")
    return access


def _decodificar_resposta_mcp(resp: requests.Response) -> dict[str, Any]:
    ctype = (resp.headers.get("content-type") or "").lower()
    if "text/event-stream" not in ctype:
        return resp.json() if resp.text.strip() else {}
    eventos = []
    for linha in resp.text.splitlines():
        if linha.startswith("data:"):
            bruto = linha[5:].strip()
            if bruto and bruto != "[DONE]":
                eventos.append(json.loads(bruto))
    if not eventos:
        return {}
    for ev in reversed(eventos):
        if "result" in ev or "error" in ev:
            return ev
    return eventos[-1]


class ClienteMCP:
    """Cliente mínimo de Streamable HTTP para o servidor MCP da DataPolicy."""

    def __init__(self, token: str, url: str = MCP_URL, session: requests.Session | None = None):
        self.url = url
        self.token = token
        self.sess = session or requests.Session()
        self.session_id: str | None = None
        self._seq = 0
        self._tools_cache: dict[str, dict] | None = None

    def _rpc(self, method: str, params: dict | None = None, notify: bool = False) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        body: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notify:
            self._seq += 1
            body["id"] = self._seq
        r = self.sess.post(self.url, headers=headers, json=body, timeout=60)
        r.raise_for_status()
        if "Mcp-Session-Id" in r.headers:
            self.session_id = r.headers["Mcp-Session-Id"]
        if notify:
            return {}
        data = _decodificar_resposta_mcp(r)
        if "error" in data:
            raise RuntimeError(f"Erro MCP em {method}: {data['error']}")
        return data.get("result") or {}

    def iniciar(self) -> None:
        self._rpc("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "gerador-de-envios", "version": "1.0"},
        })
        self._rpc("notifications/initialized", notify=True)

    def tools(self) -> dict[str, dict]:
        if self._tools_cache is None:
            res = self._rpc("tools/list", {})
            self._tools_cache = {t["name"]: t for t in res.get("tools") or []}
        return self._tools_cache

    def chamar(self, nome: str, argumentos: dict[str, Any]) -> Any:
        res = self._rpc("tools/call", {"name": nome, "arguments": argumentos})
        if res.get("isError"):
            raise RuntimeError(f"Ferramenta {nome} retornou erro: {res}")
        if "structuredContent" in res and res["structuredContent"] is not None:
            return res["structuredContent"]
        textos = [c.get("text", "") for c in res.get("content") or [] if c.get("type") == "text"]
        junto = "\n".join(t for t in textos if t).strip()
        if not junto:
            return {}
        try:
            return json.loads(junto)
        except json.JSONDecodeError:
            return {"raw_text": junto}


def _linha_de_item_mcp(cliente: str, item: dict, resolver_api: bool = False) -> tuple[str, str, str, str] | None:
    prop = item.get("nome") or ""
    if not prop and item.get("sigla_tipo") and item.get("numero") and item.get("ano"):
        prop = f"{item['sigla_tipo']} {item['numero']}/{item['ano']}"
    prop = _normalizar_proposicao(str(prop))
    if not prop:
        return None
    link = str(item.get("url") or item.get("link") or "")
    fonte = str(item.get("fonte") or "")
    id_fonte = str(item.get("id_fonte") or "")
    if fonte.startswith("Câmara") and id_fonte:
        return cliente, prop, "Câmara dos Deputados", id_fonte
    if fonte.startswith("Senado") and id_fonte:
        id_proc = processo_senado(id_fonte)
        if id_proc:
            return cliente, prop, "Senado Federal", id_proc
    casa, id_ = extrair_casa_e_id(link, prop, fonte, resolver_api=True)
    return cliente, prop, casa, id_


def buscar_proposicoes_contexto(mcp: ClienteMCP, cliente: str, contexto_id: int,
                                resolver_api: bool = False) -> list[tuple[str, str, str, str]]:
    """Lista as proposições seguidas de um contexto via `proposicoes_seguidas`, todas as páginas.

    Resposta: {resultados: [{nome, url, fonte, id_fonte, ...}], pagina, total_paginas}."""
    linhas, vistos = [], set()
    pagina, total = 1, 1
    while pagina <= total:
        payload = mcp.chamar("proposicoes_seguidas",
                             {"id_contexto": contexto_id, "pagina": pagina, "tamanho_pagina": 100})
        if not isinstance(payload, dict) or not isinstance(payload.get("resultados"), list):
            raise RuntimeError(f"Resposta inesperada de proposicoes_seguidas ({cliente}): {str(payload)[:300]}")
        total = int(payload.get("total_paginas") or 1)
        for it in payload["resultados"]:
            linha = _linha_de_item_mcp(cliente, it, resolver_api=resolver_api) if isinstance(it, dict) else None
            if linha and (linha[0], linha[1].upper()) not in vistos:
                vistos.add((linha[0], linha[1].upper()))
                linhas.append(linha)
        pagina += 1
    return linhas


# ─── Escrita no Google Sheets ────────────────────────────────────────────────
def _gc():
    import gspread
    from google.oauth2.service_account import Credentials

    raw = (os.getenv("GOOGLE_SHEETS_CREDS") or os.getenv("GOOGLE_CREDENTIALS_JSON") or "").strip()
    if not raw:
        cred_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")
        if cred_path and Path(cred_path).exists():
            raw = Path(cred_path).read_text(encoding="utf-8")
    if not raw:
        raise RuntimeError("Defina GOOGLE_SHEETS_CREDS ou GOOGLE_CREDENTIALS_JSON.")
    creds = Credentials.from_service_account_info(
        json.loads(raw), scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
    return gspread.authorize(creds)


def sincronizar_aba(ws, linhas: list[tuple[str, str, str, str]], origem: str,
                    hoje: str, dry_run: bool = False) -> dict[str, Any]:
    atuais = ss.ler_acompanhadas(ws)
    tem = {(a["Cliente"].strip(), a["Proposição"].strip().upper()) for a in atuais}
    novas = []
    for cli, prop, casa, id_ in linhas:
        chave = (cli.strip(), prop.strip().upper())
        if chave in tem:
            continue
        tem.add(chave)
        novas.append([cli, prop.strip(), casa, id_, origem, hoje])
    if novas and not dry_run:
        ws.append_rows(novas, value_input_option="RAW")
    return {"adicionadas": len(novas), "ignoradas": len(linhas) - len(novas), "novas": novas}


def _sheet_id() -> str:
    sid = (os.getenv("AGENDA_SHEET_ID") or "").strip()
    if not sid:
        raise RuntimeError("Defina AGENDA_SHEET_ID com o ID da planilha da Agenda.")
    return sid


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sincroniza proposições do DataPolicy para o Sheets.")
    sub = parser.add_subparsers(dest="modo", required=True)

    p_arq = sub.add_parser("arquivos", help="Lê exports .xlsx/.xls/.csv do DataPolicy")
    p_arq.add_argument("caminhos", nargs="+", help="Arquivos exportados do DataPolicy")
    p_arq.add_argument("--cliente", default="", help="Força o cliente quando o arquivo não traz Contexto")
    p_arq.add_argument("--resolver-api", action="store_true", help="Busca Casa/ID nas APIs se faltar no link")
    p_arq.add_argument("--dry-run", action="store_true", help="Mostra o que entraria sem gravar no Sheets")

    p_mcp = sub.add_parser("mcp", help="Consulta direto o servidor MCP do DataPolicy")
    p_mcp.add_argument("--area", choices=("saude", "educacao", "todas"), default="todas")
    p_mcp.add_argument("--cliente", default="", help="Sincroniza só um cliente específico")
    p_mcp.add_argument("--incluir-fmcsv", action="store_true", help="Inclui FMCSV (lista grande sem filtro)")
    p_mcp.add_argument("--resolver-api", action="store_true", help="Busca Casa/ID nas APIs se faltar no link")
    p_mcp.add_argument("--dry-run", action="store_true", help="Mostra o que entraria sem gravar no Sheets")

    args = parser.parse_args(argv)
    hoje = dt.datetime.now(ZoneInfo("America/Recife")).strftime("%d/%m/%Y")
    por_aba: dict[str, list[tuple[str, str, str, str]]] = {}

    if args.modo == "arquivos":
        for caminho in args.caminhos:
            p = Path(caminho)
            lidas = extrair_linhas_arquivo(
                p.read_bytes(), p.name, cliente_padrao=args.cliente or None, resolver_api=args.resolver_api
            )
            for aba, rows in lidas.items():
                por_aba.setdefault(aba, []).extend(rows)
        origem = "DataPolicy (export)"
    else:
        mcp = ClienteMCP(token_mcp())
        mcp.iniciar()
        alvos: dict[str, int] = {}
        if args.area in ("saude", "todas"):
            alvos.update(CONTEXTOS_SAUDE)
        if args.area in ("educacao", "todas"):
            alvos.update(CONTEXTOS_EDUCACAO)
        if args.cliente:
            if args.cliente not in alvos:
                raise ValueError(f"Cliente {args.cliente} não está mapeado na área {args.area}.")
            alvos = {args.cliente: alvos[args.cliente]}
        elif not args.incluir_fmcsv:
            alvos.pop("FMCSV", None)
        for cli, ctx_id in alvos.items():
            rows = buscar_proposicoes_contexto(mcp, cli, ctx_id, resolver_api=args.resolver_api)
            por_aba.setdefault(aba_do_cliente(cli), []).extend(rows)
            print(f"{cli} ({ctx_id}): {len(rows)} proposições lidas")
        origem = "DataPolicy (MCP)"

    if not por_aba:
        print("Nenhuma proposição encontrada para sincronizar.")
        return 0

    sh = _gc().open_by_key(_sheet_id())
    for aba, rows in por_aba.items():
        res = sincronizar_aba(sh.worksheet(aba), rows, origem, hoje, dry_run=args.dry_run)
        prefixo = "[dry-run] " if args.dry_run else ""
        print(f"{prefixo}{aba}: +{res['adicionadas']} novas ({res['ignoradas']} já estavam na aba)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
