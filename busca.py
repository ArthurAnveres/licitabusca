"""Junta a consulta ao PNCP, a leitura de intenção e a nota de disputa."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from inteligencia import PERFIS, classificar, triagem
from pncp import ErroPncp, LimiteAtingido, buscar_itens, buscar_publicacoes, link_pncp, texto_capa
from scoring import avaliar

SITUACOES_FORA = ("anul", "revog", "suspens")


def _numero(valor) -> float:
    try:
        return float(valor or 0)
    except (TypeError, ValueError):
        return 0.0


def _situacao_util(edital: dict) -> bool:
    nome = str(edital.get("situacaoCompraNome") or "").lower()
    return not any(trecho in nome for trecho in SITUACOES_FORA)


def _passa_valor(valor: float, minimo: float | None, maximo: float | None) -> bool:
    if minimo is None and maximo is None:
        return True
    if valor <= 0:
        return False
    if minimo is not None and valor < minimo:
        return False
    if maximo is not None and valor > maximo:
        return False
    return True


def _passa_faixa(faixa: str, teto: str, ordem: list[str]) -> bool:
    return ordem.index(faixa) <= ordem.index(teto)


def _amostra_item(item: dict) -> dict:
    return {
        "descricao": " ".join(str(item.descricao or "").split())[:220],
        "valor": round(item.valor, 2),
    }


def _resumir_descarte(edital: dict, leitura) -> dict:
    orgao = edital.get("orgaoEntidade") or {}
    unidade = edital.get("unidadeOrgao") or {}
    return {
        "objeto": str(edital.get("objetoCompra") or "").strip(),
        "orgao": orgao.get("razaoSocial") or "",
        "municipio": unidade.get("municipioNome") or "",
        "uf": unidade.get("ufSigla") or "",
        "valor": _numero(edital.get("valorTotalEstimado")),
        "motivo": leitura.explicacao,
        "pegadinha": bool(leitura.sinais_capa.pegadinha or leitura.sinais_capa.incidentais),
    }


def executar(pedido: dict, progresso=None) -> dict:
    perfil_id = pedido["perfil"]
    if perfil_id not in PERFIS:
        raise ValueError("Escolha um tipo de licitação.")
    perfil = PERFIS[perfil_id]

    confirmados: list[dict] = []
    descartes: list[dict] = []
    ambiguos: list[tuple] = []
    puladas = 0

    def foto(lidas: int, total: int, aviso: str, em_andamento: bool) -> dict:
        ordenados = sorted(confirmados, key=lambda item: (item["dificuldade"], -item["aderencia"], -item["valor"]))
        cortes = sorted(descartes, key=lambda item: (not item["pegadinha"], item["objeto"]))
        pegadinhas = sum(1 for item in cortes if item["pegadinha"])
        if em_andamento:
            if ordenados:
                texto = (
                    f"{len(ordenados)} de {perfil.nome.lower()} já estão na tela. "
                    "A leitura de todas as publicações continua."
                )
            else:
                texto = "Nenhum edital do filtro até agora. A leitura de todas as publicações continua."
        else:
            texto = _resumo(lidas, len(ordenados), pegadinhas, perfil.nome, total, aviso)
        return {
            "perfil": {"id": perfil.id, "nome": perfil.nome},
            "lidas": lidas,
            "totalNoPortal": total,
            "compativeis": len(ordenados),
            "cortadas": len(cortes),
            "pegadinhas": pegadinhas,
            "foraDoRecorte": puladas,
            "resumo": texto,
            "aviso": aviso,
            "resultados": ordenados,
            "descartes": cortes[:8],
            "emAndamento": em_andamento,
            "geradoEm": datetime.now().isoformat(timespec="seconds"),
        }

    def publicar(lidas: int, total: int, detalhe: str, aviso: str) -> None:
        if progresso:
            progresso(lidas, total, detalhe, foto(lidas, total, aviso, True))

    def ao_lote(novos: list[dict], lidas: int, total: int, detalhe: str) -> None:
        nonlocal puladas
        for edital in novos:
            if not _situacao_util(edital):
                puladas += 1
                continue
            if not _passa_valor(_numero(edital.get("valorTotalEstimado")), pedido["valor_min"], pedido["valor_max"]):
                puladas += 1
                continue
            capa = texto_capa(edital)
            decisao, _sinais = triagem(capa, perfil_id, pedido["texto"])
            if decisao == "irrelevante":
                leitura = classificar(capa, None, perfil_id, pedido["texto"])
                if leitura.sinais_capa.pegadinha:
                    descartes.append(_resumir_descarte(edital, leitura))
                else:
                    puladas += 1
                continue
            if decisao == "relevante":
                if not _aceitar(edital, capa, None, pedido, perfil_id, confirmados, descartes):
                    puladas += 1
                continue
            ambiguos.append((edital, capa))
        publicar(lidas, total, detalhe, "")

    _editais, meta = buscar_publicacoes(
        inicio=pedido["inicio"],
        fim=pedido["fim"],
        modalidades=pedido["modalidades"],
        uf=pedido["uf"],
        ao_lote=ao_lote,
    )

    aviso = meta.get("aviso") or ""

    def ler_itens(par):
        edital, capa = par
        orgao = edital.get("orgaoEntidade") or {}
        cnpj = orgao.get("cnpj")
        ano = edital.get("anoCompra")
        sequencial = edital.get("sequencialCompra")
        itens: list[dict] = []
        if cnpj and ano and sequencial:
            try:
                itens = buscar_itens(str(cnpj), int(ano), int(sequencial))
            except (LimiteAtingido, ErroPncp):
                itens = []
        return edital, capa, itens

    if ambiguos:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for indice, (edital, capa, itens) in enumerate(pool.map(ler_itens, ambiguos), start=1):
                if not _aceitar(edital, capa, itens or None, pedido, perfil_id, confirmados, descartes):
                    puladas += 1
                publicar(
                    meta["lidas"],
                    meta["totalNoPortal"],
                    f"conferindo itens {indice + 1} de {len(ambiguos)}",
                    aviso,
                )

    return foto(meta["lidas"], meta["totalNoPortal"], aviso, False)


def _aceitar(edital, capa, itens, pedido, perfil_id, confirmados, descartes) -> bool:
    leitura = classificar(capa, itens, perfil_id, pedido["texto"])
    if leitura.decisao != "relevante":
        descartes.append(_resumir_descarte(edital, leitura))
        return True
    nota = avaliar(edital, itens or [], leitura, perfil_id)
    if pedido["somente_abertas"] and nota["diasRestantes"] is not None and nota["diasRestantes"] < 0:
        return False
    if not _passa_faixa(nota["competicaoFaixa"], pedido["competicao_max"], ["baixa", "media", "alta"]):
        return False
    if not _passa_faixa(nota["dificuldadeFaixa"], pedido["dificuldade_max"], ["facil", "media", "dificil"]):
        return False
    confirmados.append(_montar(edital, leitura, nota, itens or []))
    return True


def _aderencia(leitura) -> int:
    base = 70 if leitura.sinais_capa.fortes else 48
    if leitura.leu_itens and leitura.itens_relevantes:
        base += 15
    if leitura.itens_fora:
        base -= min(20, 4 * len(leitura.itens_fora))
    if leitura.confianca == "alta":
        base += 8
    return max(20, min(98, base))


def _montar(edital: dict, leitura, nota: dict, itens: list[dict]) -> dict:
    orgao = edital.get("orgaoEntidade") or {}
    unidade = edital.get("unidadeOrgao") or {}
    valor = _numero(edital.get("valorTotalEstimado"))
    return {
        "controle": edital.get("numeroControlePNCP"),
        "objeto": str(edital.get("objetoCompra") or "").strip(),
        "orgao": orgao.get("razaoSocial") or "",
        "municipio": unidade.get("municipioNome") or "",
        "uf": unidade.get("ufSigla") or "",
        "modalidade": edital.get("modalidadeNome") or "",
        "modo": edital.get("modoDisputaNome") or "",
        "situacao": edital.get("situacaoCompraNome") or "",
        "srp": bool(edital.get("srp")),
        "valor": valor,
        "valorInformado": valor > 0,
        "publicacao": edital.get("dataPublicacaoPncp"),
        "encerramento": edital.get("dataEncerramentoProposta"),
        "processo": edital.get("processo") or "",
        "linkPncp": link_pncp(edital),
        "linkOrigem": edital.get("linkSistemaOrigem") or "",
        "explicacao": leitura.explicacao,
        "confianca": leitura.confianca,
        "aderencia": _aderencia(leitura),
        "itensNoPerfil": [_amostra_item(item) for item in leitura.itens_relevantes[:3]],
        "itensFora": [_amostra_item(item) for item in leitura.itens_fora[:3]],
        "leuItens": leitura.leu_itens or bool(itens),
        **nota,
    }


def _resumo(lidas: int, compativeis: int, pegadinhas: int, perfil: str, total: int, aviso: str = "") -> str:
    if aviso:
        texto = f"Li {lidas} de cerca de {total or lidas} publicações do período"
    else:
        texto = f"Li todas as {lidas} publicações do período"
    if compativeis == 1:
        texto += f". 1 combina com {perfil.lower()}."
    else:
        texto += f". {compativeis} combinam com {perfil.lower()}."
    if pegadinhas == 1:
        texto += " 1 edital parecido ficou de fora."
    elif pegadinhas:
        texto += f" {pegadinhas} editais parecidos ficaram de fora."
    if aviso:
        texto += " " + aviso
    return texto
