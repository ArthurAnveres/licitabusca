"""Estima competição e dificuldade a partir do que o PNCP publica.

O portal não informa quantas empresas vão disputar um edital ainda aberto.
A nota é uma leitura da modalidade, do modo de disputa, do valor, do prazo
e de benefício para ME/EPP. Não é previsão de resultado.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Sao_Paulo")


def _faixa(nota: int, teto_baixo: int = 35, teto_medio: int = 65) -> str:
    if nota <= teto_baixo:
        return "baixa"
    if nota <= teto_medio:
        return "media"
    return "alta"


def _limitar(nota: int) -> int:
    return max(5, min(95, nota))


def _parse(data: str | None) -> datetime | None:
    if not data:
        return None
    texto = str(data).replace("Z", "+00:00")
    try:
        momento = datetime.fromisoformat(texto)
    except ValueError:
        return None
    if momento.tzinfo is None:
        return momento.replace(tzinfo=FUSO)
    return momento.astimezone(FUSO)


def exclusivo_me(itens: list[dict]) -> bool:
    if not itens:
        return False
    exclusivos = 0
    for item in itens:
        beneficio = item.get("tipoBeneficio")
        if beneficio is None:
            beneficio = item.get("tipoBeneficioId")
        if beneficio == 1:
            exclusivos += 1
    return exclusivos >= max(1, len(itens) / 2)


def avaliar(edital: dict, itens: list[dict], leitura) -> dict:
    competicao = 28
    dificuldade = 30
    motivos_c: list[str] = []
    motivos_d: list[str] = []

    modalidade = edital.get("modalidadeId")
    modo = edital.get("modoDisputaId")
    valor = float(edital.get("valorTotalEstimado") or 0)
    agora = datetime.now(FUSO)
    encerra = _parse(edital.get("dataEncerramentoProposta"))
    dias = None
    if encerra is not None:
        dias = (encerra - agora).total_seconds() / 86400

    if modalidade == 6:
        competicao += 22
        dificuldade += 8
        motivos_c.append("Pregão eletrônico costuma atrair muitos licitantes.")
    elif modalidade == 4:
        competicao += 12
        dificuldade += 16
        motivos_c.append("Concorrência tem menos participantes que o pregão.")
        motivos_d.append("Concorrência pede habilitação técnica mais pesada.")
    elif modalidade == 8:
        competicao -= 14
        dificuldade -= 12
        motivos_c.append("Dispensa tem disputa menor que um pregão aberto.")
    elif modalidade == 9:
        competicao -= 20
        dificuldade -= 16
        motivos_c.append("Inexigibilidade não é uma disputa aberta entre muitos.")
    elif modalidade in (5, 7):
        competicao -= 6
        motivos_c.append("Sessão presencial reduz quem consegue participar.")

    if modo == 1:
        competicao += 12
        dificuldade += 6
        motivos_c.append("Modo aberto deixa a disputa visível até o fim.")
    elif modo == 2:
        competicao += 2
        dificuldade -= 2
    elif modo in (3, 6):
        competicao += 8
        dificuldade += 6

    if edital.get("srp"):
        competicao += 8
        motivos_c.append("Registro de preços amplia o interesse, mas o valor não é pedido firme.")

    if valor >= 5_000_000:
        competicao += 14
        dificuldade += 10
        motivos_d.append("Contrato alto atrai empresa grande e mais exigência.")
    elif valor >= 1_000_000:
        competicao += 10
        dificuldade += 6
    elif valor >= 200_000:
        competicao += 4
    elif 0 < valor < 30_000:
        competicao -= 6
        dificuldade -= 4

    if exclusivo_me(itens):
        competicao -= 16
        dificuldade -= 12
        motivos_c.append("Participação exclusiva de ME/EPP afasta empresa de grande porte.")
        motivos_d.append("O benefício de ME/EPP deixa a disputa mais acessível.")

    if dias is not None:
        if dias < 0:
            dificuldade += 4
            motivos_d.append("O prazo de proposta já encerrou.")
        elif dias <= 3:
            competicao -= 10
            dificuldade += 14
            motivos_d.append("Prazo muito curto para montar proposta com calma.")
        elif dias <= 7:
            competicao -= 4
            dificuldade += 6
        elif dias >= 20:
            competicao += 5

    if leitura is not None and getattr(leitura, "sinais_capa", None):
        fortes = " ".join(leitura.sinais_capa.fortes)
        if any(chave in fortes for chave in ("desenvolvimento", "fabrica de software", "customizacao", "sustentacao")):
            competicao -= 8
            dificuldade += 12
            motivos_d.append("Software sob medida exige atestado e equipe, então sobra menos concorrente e sobra mais dificuldade.")
        if leitura.sinais_capa.duras and not leitura.sinais_capa.fortes:
            competicao += 10
            dificuldade += 4

    criterios = {item.get("criterioJulgamentoId") for item in itens if item.get("criterioJulgamentoId")}
    if criterios == {1}:
        dificuldade += 6
        motivos_d.append("Julgamento por menor preço vira disputa de margem.")

    competicao_n = _limitar(competicao)
    dificuldade_n = _limitar(dificuldade)
    faixa_c = _faixa(competicao_n)
    faixa_d = "facil" if dificuldade_n <= 35 else "media" if dificuldade_n <= 65 else "dificil"

    rotulo_c = {"baixa": "baixa", "media": "média", "alta": "alta"}[faixa_c]
    rotulo_d = {"facil": "mais fácil", "media": "média", "dificil": "difícil"}[faixa_d]

    return {
        "competicao": competicao_n,
        "competicaoFaixa": faixa_c,
        "dificuldade": dificuldade_n,
        "dificuldadeFaixa": faixa_d,
        "diasRestantes": None if dias is None else round(dias, 1),
        "exclusivoMe": exclusivo_me(itens),
        "explicacaoDisputa": " ".join((motivos_c + motivos_d)[:3]) or f"Competição {rotulo_c} e dificuldade {rotulo_d}, pela modalidade e pelo valor.",
    }
