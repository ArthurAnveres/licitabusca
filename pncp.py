"""Cliente da API pública de consultas do PNCP."""

from __future__ import annotations

import hashlib
import json
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

CONSULTA = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
ITENS = "https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{sequencial}/itens"

MODALIDADES = {
    4: "Concorrência eletrônica",
    5: "Concorrência presencial",
    6: "Pregão eletrônico",
    7: "Pregão presencial",
    8: "Dispensa de licitação",
    9: "Inexigibilidade",
}

_trava = threading.Lock()
_pausa_ate = 0.0
_em_voo = 0
_teto_vagas = 4
_seguidas = 0

_getaddrinfo = socket.getaddrinfo


def _getaddrinfo_ipv4(host, port, family=0, type=0, proto=0, flags=0):
    # No Render o IPv6 do PNCP fica pendurado e a leitura engasga.
    if isinstance(host, str) and host.endswith("pncp.gov.br"):
        family = socket.AF_INET
    return _getaddrinfo(host, port, family, type, proto, flags)


socket.getaddrinfo = _getaddrinfo_ipv4
CACHE_DIR = Path(__file__).resolve().parent / ".cache" / "pncp"
CACHE_TTL = 6 * 60 * 60
_AUSENTE = object()

MENSAGEM_LIMITE = (
    "O PNCP limitou as consultas deste computador. "
    "Espere cerca de um minuto e busque de novo. "
    "O que já tiver sido lido fica guardado e não é pedido outra vez."
)


class ErroPncp(Exception):
    pass


class LimiteAtingido(ErroPncp):
    pass


def _caminho_cache(url: str) -> Path:
    nome = hashlib.sha256(url.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{nome}.json"


def _ler_cache(url: str):
    caminho = _caminho_cache(url)
    if not caminho.is_file():
        return _AUSENTE
    try:
        pacote = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _AUSENTE
    if time.time() - float(pacote.get("quando") or 0) > CACHE_TTL:
        return _AUSENTE
    if pacote.get("vazio"):
        return None
    return pacote.get("corpo")


def _gravar_cache(url: str, corpo) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _caminho_cache(url).write_text(
        json.dumps({"quando": time.time(), "vazio": corpo is None, "corpo": corpo}, ensure_ascii=False),
        encoding="utf-8",
    )


def _espera_limite(erro: HTTPError, tentativa: int) -> float:
    bruto = ""
    if erro.headers:
        bruto = erro.headers.get("Retry-After") or ""
    try:
        espera = float(bruto)
    except (TypeError, ValueError):
        espera = 2 * (2 ** min(tentativa, 2))
    return min(max(espera, 1), 8)


def _aguardar_pausa() -> None:
    while True:
        with _trava:
            falta = _pausa_ate - time.monotonic()
        if falta <= 0:
            return
        time.sleep(min(falta, 1))


def _registrar_pausa(segundos: float) -> None:
    global _pausa_ate
    with _trava:
        _pausa_ate = max(_pausa_ate, time.monotonic() + segundos)


def _pegar_vaga() -> None:
    global _em_voo
    while True:
        _aguardar_pausa()
        with _trava:
            if _em_voo < _teto_vagas:
                _em_voo += 1
                return
        time.sleep(0.02)


def _soltar_vaga(ok: bool) -> None:
    global _em_voo, _teto_vagas, _seguidas
    with _trava:
        _em_voo = max(0, _em_voo - 1)
        if ok:
            _seguidas += 1
            if _seguidas >= 16 and _teto_vagas < 4:
                _teto_vagas += 1
                _seguidas = 0
        else:
            _seguidas = 0
            _teto_vagas = min(_teto_vagas, 2)


def _baixar(url: str):
    req = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "LicitaBusca/1.0 (consulta publica)",
        },
    )
    with urlopen(req, timeout=15) as resposta:
        if resposta.status == 204:
            return None
        texto = resposta.read().decode("utf-8")
        return json.loads(texto) if texto.strip() else None


def _get_json(url: str, tentativas: int = 3):
    guardado = _ler_cache(url)
    if guardado is not _AUSENTE:
        return guardado

    falhas_rede = 0
    pausas = 0
    while True:
        _pegar_vaga()
        try:
            corpo = _baixar(url)
            _soltar_vaga(True)
            break
        except HTTPError as erro:
            if erro.code == 204:
                corpo = None
                _soltar_vaga(True)
                break
            if erro.code == 429:
                pausa = _espera_limite(erro, min(pausas, 2))
                pausas += 1
                print(f"[licitabusca] PNCP pediu pausa de {int(pausa)}s")
                _soltar_vaga(False)
                _registrar_pausa(pausa)
                continue
            _soltar_vaga(False)
            raise ErroPncp("O PNCP não respondeu esta consulta. Tente de novo em instantes.") from erro
        except URLError as erro:
            falhas_rede += 1
            _soltar_vaga(False)
            if falhas_rede < tentativas:
                time.sleep(1)
                continue
            raise ErroPncp("Não foi possível alcançar o PNCP.") from erro
        except json.JSONDecodeError as erro:
            _soltar_vaga(False)
            raise ErroPncp("O PNCP devolveu uma resposta que não é JSON.") from erro
    _gravar_cache(url, corpo)
    return corpo


def _fatiar_datas(inicio: datetime, fim: datetime):
    """Semanas do fim para o começo, sem sobreposição.

    Cada semana é lida por inteiro, página a página. A fatia só existe
    porque o PNCP responde melhor a intervalos curtos.
    """
    cursor = fim
    while cursor >= inicio:
        começo = max(inicio, cursor - timedelta(days=6))
        yield começo, cursor
        cursor = começo - timedelta(days=1)


def _url_publicacao(começo: datetime, ate: datetime, modalidade: int, pagina: int, uf: str) -> str:
    params = {
        "dataInicial": começo.strftime("%Y%m%d"),
        "dataFinal": ate.strftime("%Y%m%d"),
        "codigoModalidadeContratacao": modalidade,
        "pagina": pagina,
        "tamanhoPagina": 50,
    }
    if uf:
        params["uf"] = uf
    return CONSULTA + "?" + urlencode(params)


def _absorver(pacote, vistos, editais) -> list[dict]:
    novos = []
    if not pacote:
        return novos
    for item in pacote.get("data") or []:
        chave = item.get("numeroControlePNCP") or id(item)
        if chave in vistos:
            continue
        vistos.add(chave)
        editais.append(item)
        novos.append(item)
    return novos


def buscar_publicacoes(
    inicio: datetime,
    fim: datetime,
    modalidades: list[int],
    uf: str,
    progresso=None,
    ao_lote=None,
) -> tuple[list[dict], dict]:
    vistos: set[str] = set()
    editais: list[dict] = []
    total_portal = 0
    consultas = 0
    aviso = ""

    for começo, ate in _fatiar_datas(inicio, fim):
        for modalidade in modalidades:
            def avisar(pagina: int, novos: list[dict]) -> None:
                detalhe = f"semana {começo:%d/%m} a {ate:%d/%m}, página {pagina}"
                if ao_lote:
                    ao_lote(novos, len(editais), total_portal, detalhe)
                elif progresso:
                    progresso(len(editais), total_portal, detalhe)

            consultas += 1
            primeiro = _get_json(_url_publicacao(começo, ate, modalidade, 1, uf))
            if not primeiro:
                continue
            total_portal += int(primeiro.get("totalRegistros") or 0)
            avisar(1, _absorver(primeiro, vistos, editais))
            total_paginas = min(int(primeiro.get("totalPaginas") or 1), 2000)
            if total_paginas >= 2000:
                aviso = "Uma semana do PNCP não encerrou a lista. O restante dessa semana ficou de fora."
            if total_paginas <= 1:
                continue
            with ThreadPoolExecutor(max_workers=4) as pool:
                futuros = {
                    pool.submit(_get_json, _url_publicacao(começo, ate, modalidade, pagina, uf)): pagina
                    for pagina in range(2, total_paginas + 1)
                }
                consultas += len(futuros)
                for futuro in as_completed(futuros):
                    avisar(futuros[futuro], _absorver(futuro.result(), vistos, editais))

    if aviso and not editais:
        raise LimiteAtingido(MENSAGEM_LIMITE)

    return editais, {
        "consultas": consultas,
        "lidas": len(editais),
        "totalNoPortal": total_portal,
        "aviso": aviso,
    }


def buscar_itens(cnpj: str, ano: int, sequencial: int) -> list[dict]:
    url = ITENS.format(cnpj=cnpj, ano=ano, sequencial=sequencial) + "?" + urlencode(
        {"pagina": 1, "tamanhoPagina": 80}
    )
    pacote = _get_json(url)
    if not pacote:
        return []
    if isinstance(pacote, list):
        return pacote
    if isinstance(pacote, dict):
        for chave in ("data", "itens", "content"):
            if isinstance(pacote.get(chave), list):
                return pacote[chave]
    return []


def link_pncp(edital: dict) -> str:
    orgao = edital.get("orgaoEntidade") or {}
    cnpj = orgao.get("cnpj") or ""
    ano = edital.get("anoCompra") or ""
    sequencial = edital.get("sequencialCompra") or ""
    if cnpj and ano and sequencial:
        return f"https://pncp.gov.br/app/editais/{cnpj}/{ano}/{sequencial}"
    return "https://pncp.gov.br/app/editais"


def texto_capa(edital: dict) -> str:
    return " ".join(
        str(edital.get(chave) or "")
        for chave in ("objetoCompra", "informacaoComplementar")
    ).strip()
