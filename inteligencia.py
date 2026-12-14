"""Motor de intenção do LicitaBusca.

Não basta a palavra aparecer. O motor lê o objeto e os itens e decide
qual é o assunto principal. "Software" aceita desenvolvimento, licença,
sustentação e SaaS. Recusa computador, mouse, teclado e periférico,
mesmo quando o edital menciona Windows ou Office.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


STOPWORDS = {
    "de", "da", "do", "das", "dos", "em", "para", "com", "um", "uma",
    "uns", "umas", "que", "na", "no", "nas", "nos", "por", "ao", "aos",
    "as", "os", "e", "ou", "a", "o", "se", "sua", "seu", "suas", "seus",
    "via", "sob", "sem", "mais", "menos", "entre", "como", "pela", "pelo",
    "ate", "sobre", "apos", "nao",
}


def normalizar(texto: str) -> str:
    if not texto:
        return ""
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = texto.lower().replace("–", " ").replace("—", " ")
    texto = re.sub(r"[^a-z0-9]+", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def _padrao(frase: str) -> re.Pattern[str]:
    return re.compile(r"(?<![a-z0-9])" + re.escape(frase) + r"(?![a-z0-9])")


def mascarar(texto: str, frases: list[str]) -> tuple[str, list[str]]:
    pares: list[tuple[str, str]] = []
    vistos: set[str] = set()
    for frase in frases:
        chave = normalizar(frase)
        if chave and chave not in vistos:
            vistos.add(chave)
            pares.append((chave, frase))
    achados: list[str] = []
    for chave, original in sorted(pares, key=lambda par: len(par[0]), reverse=True):
        padrao = _padrao(chave)
        if padrao.search(texto):
            achados.append(original)
            texto = padrao.sub(" ", texto)
    return re.sub(r"\s+", " ", texto).strip(), achados


@dataclass
class Sinais:
    fortes: list[str] = field(default_factory=list)
    fracas: list[str] = field(default_factory=list)
    duras: list[str] = field(default_factory=list)
    leves: list[str] = field(default_factory=list)
    incidentais: list[str] = field(default_factory=list)

    @property
    def pegadinha(self) -> bool:
        """Citou o tema de um jeito que parece certo, mas o objeto é outro."""
        return bool(self.duras) and (bool(self.incidentais) or bool(self.fracas) or bool(self.fortes))


def ler_sinais(texto: str, perfil: "Perfil") -> Sinais:
    base = normalizar(texto)
    sinais = Sinais()
    base, sinais.incidentais = mascarar(base, perfil.incidentais)
    base, sinais.fortes = mascarar(base, perfil.fortes)
    base, sinais.duras = mascarar(base, perfil.duras)
    base, sinais.leves = mascarar(base, perfil.leves)
    _, sinais.fracas = mascarar(base, perfil.fracas)
    return sinais


def julgar(sinais: Sinais) -> str:
    """relevante | irrelevante | ambiguo."""
    if sinais.duras and not sinais.fortes:
        return "irrelevante"
    if sinais.duras and sinais.fortes:
        return "ambiguo"
    if sinais.fortes and not sinais.duras:
        return "relevante"
    if sinais.leves and sinais.fracas and not sinais.duras:
        return "relevante"
    if sinais.leves and not sinais.fortes and not sinais.fracas:
        return "irrelevante"
    if sinais.fracas and not sinais.duras:
        return "ambiguo"
    return "irrelevante"


def termos_especificos(texto: str, perfil: "Perfil | None") -> list[str]:
    genericos = set()
    if perfil is not None:
        for lista in (perfil.fortes, perfil.fracas, perfil.incidentais, perfil.duras, perfil.leves):
            for frase in lista:
                genericos.update(frase.split())
        genericos.update(perfil.apelidos)
    termos = []
    for palavra in normalizar(texto).split():
        if len(palavra) < 4 or palavra in STOPWORDS or palavra in genericos:
            continue
        if palavra not in termos:
            termos.append(palavra)
    return termos


@dataclass
class Perfil:
    id: str
    nome: str
    resumo: str
    fortes: list[str]
    fracas: list[str]
    duras: list[str]
    leves: list[str]
    incidentais: list[str]
    apelidos: set[str]


def _perfil(**kwargs) -> Perfil:
    kwargs.setdefault("leves", [])
    kwargs.setdefault("incidentais", [])
    kwargs.setdefault("apelidos", set())
    return Perfil(**kwargs)


PERFIS: dict[str, Perfil] = {
    "software": _perfil(
        id="software",
        nome="Software e sistemas",
        resumo="Desenvolvimento, licença, sustentação e SaaS. Não entra computador, mouse, teclado nem periférico.",
        apelidos={"software", "sistema", "sistemas", "aplicativo", "aplicativos", "saas", "ti", "informatica"},
        fortes=[
            "desenvolvimento de software",
            "desenvolvimento de sistema",
            "desenvolvimento de sistemas",
            "desenvolvimento de aplicativo",
            "desenvolvimento e sustentacao",
            "fabrica de software",
            "licenciamento de software",
            "licenca de software",
            "licencas de software",
            "cessão de direito de uso de software",
            "cessão de direito de uso de softwares",
            "programa de computador",
            "programas de computador",
            "programas de computadores",
            "licenciamento de direitos",
            "software as a service",
            "saas",
            "sustentacao de sistema",
            "sustentacao de software",
            "manutencao evolutiva",
            "manutencao corretiva de sistema",
            "sistema de informacao",
            "sistemas de informacao",
            "sistema informatizado",
            "sistemas informatizados",
            "sistema web",
            "aplicativo mobile",
            "aplicativo movel",
            "aplicacao web",
            "customizacao de sistema",
            "implantacao de software",
            "locacao de software",
            "locacao de softwares",
            "assinatura de software",
            "solucao de software",
            "solucao em software",
            "software de gestao",
            "sistema de gestao",
            "sistema de gerenciamento",
            "portal web",
            "hospedagem de sistema",
            "aquisicao de software",
            "contratacao de software",
            "fornecimento de software",
            "subscrição de software",
            "subscricao de software",
            "plataforma digital",
        ],
        fracas=[
            "software",
            "softwares",
            "aplicativo",
            "plataforma",
            "saas",
        ],
        incidentais=[
            "sistemas operacionais",
            "sistema operacional",
            "microsoft windows",
            "windows 11",
            "windows 10",
            "windows",
            "microsoft office",
            "pacote office",
            "office 365",
            "office365",
            "software embarcado",
            "software pre instalado",
            "software preinstalado",
            "software incluso",
            "softwares inclusos",
            "software de fabrica",
            "softwares basicos",
            "software basico",
            "com software",
        ],
        duras=[
            "equipamentos",
            "equipamento",
            "hardware",
            "aquisicao de computadores",
            "aquisicao de microcomputadores",
            "fornecimento de equipamentos de informatica",
            "equipamentos de informatica",
            "suprimentos de informatica",
            "perifericos de informatica",
            "perifericos",
            "locacao de computadores",
            "locacao de notebooks",
            "microcomputador",
            "microcomputadores",
            "computador",
            "computadores",
            "notebook",
            "notebooks",
            "desktop",
            "workstation",
            "all in one",
            "mouse",
            "mouses",
            "teclado",
            "teclados",
            "monitor",
            "monitores",
            "impressora",
            "impressoras",
            "multifuncional",
            "toner",
            "cartucho",
            "webcam",
            "headset",
            "fone de ouvido",
            "nobreak",
            "no break",
            "estabilizador",
            "pen drive",
            "pendrive",
            "hd externo",
            "memoria ram",
            "projetor",
            "datashow",
            "scanner",
            "gabinete",
            "servidor de rack",
            "servidor fisico",
            "servidor blade",
            "cftv",
        ],
        leves=["celular", "celulares", "smartphone", "smartphones", "tablet", "tablets"],
    ),
    "obras": _perfil(
        id="obras",
        nome="Obras e engenharia",
        resumo="Execução de obra, reforma, pavimentação e engenharia. Não entra material solto nem mão de obra de outro serviço.",
        apelidos={"obra", "obras", "engenharia", "reforma", "construcao", "pavimentacao"},
        fortes=[
            "execucao de obra",
            "execucao de obras",
            "construcao civil",
            "obra de engenharia",
            "servicos de engenharia",
            "servico de engenharia",
            "pavimentacao",
            "edificacao",
            "ampliacao de predio",
            "reforma de predio",
            "reforma do predio",
            "reforma da unidade",
            "reforma predial",
        ],
        fracas=["construcao", "reforma", "engenharia", "edificacao"],
        incidentais=["mao de obra"],
        duras=[
            "obra de arte",
            "obras de arte",
            "software",
            "medicamento",
            "genero alimenticio",
            "computador",
            "notebook",
            "mouse",
            "teclado",
        ],
    ),
    "saude": _perfil(
        id="saude",
        nome="Saúde",
        resumo="Medicamento, insumo, equipamento médico e serviço de saúde.",
        apelidos={"saude", "medicamento", "hospitalar", "hospital"},
        fortes=[
            "medicamento",
            "medicamentos",
            "material hospitalar",
            "equipamento medico",
            "equipamentos medicos",
            "insumo hospitalar",
            "servico de saude",
            "servicos de saude",
            "produto para saude",
        ],
        fracas=["hospitalar", "ambulatorial", "farmaceutico", "opme"],
        duras=[
            "execucao de obra",
            "genero alimenticio",
            "merenda",
            "computador",
            "notebook",
            "software",
            "mouse",
            "teclado",
        ],
    ),
    "alimentacao": _perfil(
        id="alimentacao",
        nome="Alimentação",
        resumo="Gênero alimentício, refeição e merenda. Não entra medicamento nem obra.",
        apelidos={"alimentacao", "alimento", "alimentos", "merenda", "refeicao"},
        fortes=[
            "genero alimenticio",
            "generos alimenticios",
            "merenda escolar",
            "refeicao",
            "refeicoes",
            "alimento",
            "alimentos",
            "kit lanche",
        ],
        fracas=["alimentacao", "mercearia", "hortifruti", "pao", "leite"],
        duras=["medicamento", "execucao de obra", "software", "computador", "mouse", "teclado"],
    ),
    "limpeza": _perfil(
        id="limpeza",
        nome="Limpeza e conservação",
        resumo="Serviço contínuo de limpeza e conservação. Compra avulsa de produto de limpeza fica de fora.",
        apelidos={"limpeza", "conservacao", "asseio", "zeladoria"},
        fortes=[
            "servico de limpeza",
            "servicos de limpeza",
            "limpeza e conservacao",
            "conservacao e limpeza",
            "servico de asseio",
            "servicos de asseio",
            "zeladoria",
        ],
        fracas=["limpeza", "conservacao", "asseio"],
        duras=[
            "material de limpeza",
            "produto de limpeza",
            "detergente",
            "agua sanitaria",
            "medicamento",
            "genero alimenticio",
            "execucao de obra",
            "computador",
            "software",
        ],
    ),
    "consultoria": _perfil(
        id="consultoria",
        nome="Consultoria",
        resumo="Consultoria, assessoria e estudo técnico. Fornecimento de material não entra.",
        apelidos={"consultoria", "assessoria", "estudo"},
        fortes=[
            "servico de consultoria",
            "servicos de consultoria",
            "consultoria especializada",
            "assessoria tecnica",
            "assessoria juridica",
            "elaboracao de estudo",
            "estudo de viabilidade",
        ],
        fracas=["consultoria", "assessoria"],
        duras=[
            "fornecimento de material",
            "aquisicao de material",
            "medicamento",
            "genero alimenticio",
            "computador",
            "notebook",
            "mouse",
            "teclado",
            "execucao de obra",
        ],
    ),
    "veiculos": _perfil(
        id="veiculos",
        nome="Veículos",
        resumo="Compra ou locação do veículo. Peça, pneu e óleo ficam de fora.",
        apelidos={"veiculo", "veiculos", "automovel", "caminhao", "onibus"},
        fortes=[
            "locacao de veiculos",
            "locacao de veiculo",
            "aquisicao de veiculos",
            "aquisicao de veiculo",
            "caminhao",
            "caminhoes",
            "onibus",
            "automovel",
            "automoveis",
            "ambulancia",
            "motocicleta",
        ],
        fracas=["veiculo", "veiculos", "frota"],
        duras=["pneu", "pneus", "oleo lubrificante", "pecas e acessorios", "filtro de oleo", "software", "medicamento"],
    ),
    "mobiliario": _perfil(
        id="mobiliario",
        nome="Mobiliário",
        resumo="Cadeira, mesa, armário e mobiliário. Equipamento de informática não entra.",
        apelidos={"mobiliario", "cadeira", "mesa", "armario"},
        fortes=["mobiliario", "cadeira", "cadeiras", "mesa de escritorio", "armario", "estante", "arquivo de aco"],
        fracas=["mesa", "movel", "moveis"],
        duras=["computador", "notebook", "mouse", "teclado", "software", "medicamento", "genero alimenticio"],
    ),
}


def perfis_publicos() -> list[dict[str, str]]:
    return [{"id": p.id, "nome": p.nome, "resumo": p.resumo} for p in PERFIS.values()]


def inferir_perfil(texto: str) -> str | None:
    bruto = normalizar(texto)
    if not bruto:
        return None
    melhor = None
    pontos = 0
    for perfil in PERFIS.values():
        score = 0
        for palavra in perfil.apelidos:
            if _padrao(palavra).search(bruto):
                score += 2
        for frase in perfil.fortes:
            if _padrao(frase).search(bruto):
                score += 3
        if score > pontos:
            pontos = score
            melhor = perfil.id
    return melhor if pontos else None


@dataclass
class ItemLido:
    descricao: str
    valor: float
    tipo: str
    julgamento: str
    sinais: Sinais


@dataclass
class Leitura:
    decisao: str
    explicacao: str
    confianca: str
    sinais_capa: Sinais
    itens_relevantes: list[ItemLido]
    itens_fora: list[ItemLido]
    termos_ausentes: list[str]
    leu_itens: bool


def _peso(item: dict) -> float:
    try:
        valor = float(item.get("valorTotal") or 0)
    except (TypeError, ValueError):
        valor = 0
    return valor if valor > 0 else 1.0


def _texto_item(item: dict) -> str:
    return " ".join(
        str(item.get(chave) or "")
        for chave in ("descricao", "informacaoComplementar", "ncmNbsDescricao")
    )


def triagem(texto_capa: str, perfil_id: str, texto_livre: str = "") -> tuple[str, Sinais]:
    """relevante, irrelevante ou ambiguo, antes de abrir os itens."""
    perfil = PERFIS[perfil_id]
    sinais = ler_sinais(texto_capa, perfil)
    decisao = julgar(sinais)
    capa_norm = normalizar(texto_capa)
    faltando = [
        termo for termo in termos_especificos(texto_livre, perfil)
        if not _padrao(termo).search(capa_norm)
    ]
    if faltando and decisao in ("relevante", "ambiguo"):
        return "ambiguo", sinais
    return decisao, sinais


def classificar(texto_capa: str, itens: list[dict] | None, perfil_id: str, texto_livre: str = "") -> Leitura:
    perfil = PERFIS[perfil_id]
    sinais = ler_sinais(texto_capa, perfil)
    termos = termos_especificos(texto_livre, perfil)
    capa_norm = normalizar(texto_capa)
    ausentes_capa = [t for t in termos if not _padrao(t).search(capa_norm)]

    if not itens:
        decisao = julgar(sinais)
        confianca = "media" if decisao == "relevante" else "alta"
        motivo_termos: list[str] = []
        if decisao == "ambiguo":
            decisao = "irrelevante"
            confianca = "baixa"
        elif decisao == "relevante" and ausentes_capa:
            decisao = "irrelevante"
            motivo_termos = ausentes_capa
            confianca = "alta"
        return Leitura(
            decisao=decisao,
            explicacao=_explicar(decisao, perfil, sinais, [], [], False, motivo_termos),
            confianca=confianca,
            sinais_capa=sinais,
            itens_relevantes=[],
            itens_fora=[],
            termos_ausentes=motivo_termos,
            leu_itens=False,
        )

    lidos: list[ItemLido] = []
    for item in itens:
        texto = _texto_item(item)
        s = ler_sinais(texto, perfil)
        lidos.append(
            ItemLido(
                descricao=texto.strip(),
                valor=_peso(item),
                tipo=str(item.get("materialOuServico") or ""),
                julgamento=julgar(s),
                sinais=s,
            )
        )

    relevantes = [i for i in lidos if _papel(i) == "relevante"]
    fora = [i for i in lidos if _papel(i) == "irrelevante"]
    peso_rel = sum(i.valor for i in relevantes)
    peso_fora = sum(i.valor for i in fora)
    total = peso_rel + peso_fora
    capa = julgar(sinais)

    if total == 0:
        capa_confirma = capa == "ambiguo" and _confirma(sinais) and not sinais.duras
        decisao = "relevante" if capa == "relevante" or capa_confirma else "irrelevante"
        share = 1.0 if decisao == "relevante" else 0.0
    else:
        share = peso_rel / total
        if share >= 0.6:
            decisao = "relevante"
        elif share <= 0.35:
            decisao = "irrelevante"
        elif capa == "relevante" and share >= 0.45:
            decisao = "relevante"
        else:
            decisao = "irrelevante"

    texto_relevante = " ".join([capa_norm] + [normalizar(i.descricao) for i in relevantes])
    motivo_termos = []
    if decisao == "relevante":
        motivo_termos = [t for t in termos if not _padrao(t).search(texto_relevante)]
        if motivo_termos:
            decisao = "irrelevante"

    confianca = "alta" if (share >= 0.75 or share <= 0.2) else "media"
    return Leitura(
        decisao=decisao,
        explicacao=_explicar(decisao, perfil, sinais, relevantes, fora, True, motivo_termos),
        confianca=confianca,
        sinais_capa=sinais,
        itens_relevantes=relevantes,
        itens_fora=fora,
        termos_ausentes=motivo_termos,
        leu_itens=True,
    )


CONFIRMA_FRACA = {"software", "softwares", "aplicativo", "saas"}


def _confirma(sinais: Sinais) -> bool:
    if sinais.fortes:
        return True
    return any(frase in CONFIRMA_FRACA for frase in sinais.fracas)


def _papel(item: ItemLido) -> str:
    """Item genérico não empurra a licitação para fora. Mouse e teclado empurram."""
    if item.julgamento == "relevante" and _confirma(item.sinais):
        return "relevante"
    if item.julgamento == "irrelevante":
        if not item.sinais.duras and not item.sinais.leves:
            return "neutro"
        return "irrelevante"
    if item.tipo == "M" and item.sinais.duras:
        return "irrelevante"
    if _confirma(item.sinais):
        return "relevante"
    return "neutro"


def _cortar(texto: str, limite: int = 110) -> str:
    texto = re.sub(r"\s+", " ", texto).strip()
    if len(texto) <= limite:
        return texto
    return texto[: limite - 1].rstrip() + "…"


def _lista_natural(itens: list[str]) -> str:
    unicos = []
    for item in itens:
        if item not in unicos:
            unicos.append(item)
    unicos = unicos[:4]
    if not unicos:
        return ""
    if len(unicos) == 1:
        return unicos[0]
    return ", ".join(unicos[:-1]) + " e " + unicos[-1]


def _explicar(
    decisao: str,
    perfil: Perfil,
    sinais: Sinais,
    relevantes: list[ItemLido],
    fora: list[ItemLido],
    leu_itens: bool,
    ausentes: list[str],
) -> str:
    if decisao == "relevante":
        frases = [f"O objeto principal é {perfil.nome.lower()}."]
        if sinais.fortes:
            frases.append(f"Encontrei “{_lista_natural(sinais.fortes)}”.")
        if relevantes:
            frases.append(f"Nos itens, pesa “{_cortar(relevantes[0].descricao, 90)}”.")
        if fora:
            frases.append(
                f"Deixei de lado {_lista_natural([_cortar(i.descricao, 40) for i in fora[:2]])}, porque não é o núcleo do contrato."
            )
        if sinais.incidentais:
            frases.append("Menção acessória, como sistema operacional ou pacote de escritório, não contou.")
        return " ".join(frases)

    if ausentes:
        return (
            f"Não achei “{_lista_natural(ausentes)}” no objeto nem nos itens que combinam com {perfil.nome.lower()}."
        )

    duras = list(sinais.duras)
    for item in fora:
        duras.extend(item.sinais.duras)
    nomes = _lista_natural(duras)
    if nomes and (sinais.incidentais or sinais.fortes):
        return (
            f"O contrato gira em torno de {nomes}, não de {perfil.nome.lower()}. "
            "Uma licença, um sistema operacional ou um software de fábrica citado no meio não muda o objeto."
        )
    if nomes:
        return f"O contrato gira em torno de {nomes}, não de {perfil.nome.lower()}."
    if leu_itens and fora and not relevantes:
        return f"Os itens descrevem outra coisa: “{_cortar(fora[0].descricao, 100)}”."
    return f"O texto não descreve {perfil.nome.lower()} como objeto da contratação."
