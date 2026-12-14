"""Casos da leitura de intenção. Rode com: python3 test_inteligencia.py"""

from inteligencia import classificar, ler_sinais, PERFIS

SOFTWARE = "software"


def espera(texto, itens, decisao, texto_livre=""):
    leitura = classificar(texto, itens, SOFTWARE, texto_livre)
    if leitura.decisao != decisao:
        raise SystemExit(
            f"Esperava {decisao} e veio {leitura.decisao}.\n"
            f"Texto: {texto}\n"
            f"Explicação: {leitura.explicacao}"
        )


def main() -> None:
    espera(
        "Aquisição de computadores, monitores, mouses e teclados com sistema operacional Windows e pacote Office.",
        None,
        "irrelevante",
    )
    espera(
        "Registro de preços para fornecimento de mouse óptico e teclado USB.",
        None,
        "irrelevante",
    )
    espera(
        "Fornecimento de notebooks para a secretaria de educação, com software de fábrica.",
        None,
        "irrelevante",
    )
    espera(
        "Contratação de empresa para desenvolvimento, implantação e sustentação de sistema de gestão escolar.",
        None,
        "relevante",
    )
    espera(
        "Licenciamento de software de gestão hospitalar, na modalidade SaaS, pelo período de 12 meses.",
        None,
        "relevante",
    )
    espera(
        "Desenvolvimento de aplicativo móvel de fiscalização e fornecimento de 1 notebook para homologação.",
        [
            {
                "descricao": "Desenvolvimento, implantação e sustentação de aplicativo móvel de fiscalização",
                "valorTotal": 180000,
                "materialOuServico": "S",
            },
            {
                "descricao": "Notebook 8GB para homologação",
                "valorTotal": 5000,
                "materialOuServico": "M",
            },
        ],
        "relevante",
    )
    espera(
        "Aquisição de notebooks, mouses e teclados",
        [
            {"descricao": "Notebook com sistema operacional Windows", "valorTotal": 8000, "materialOuServico": "M"},
            {"descricao": "Mouse óptico USB", "valorTotal": 50, "materialOuServico": "M"},
            {"descricao": "Teclado USB", "valorTotal": 80, "materialOuServico": "M"},
        ],
        "irrelevante",
    )
    espera(
        "Contratação de serviço de monitoramento eletrônico das unidades.",
        None,
        "irrelevante",
    )
    hospital = ler_sinais("Aquisição de equipamentos hospitalares para o posto médico.", PERFIS[SOFTWARE])
    if hospital.pegadinha:
        raise SystemExit("Equipamento hospitalar não é pegadinha de software.")
    windows = ler_sinais("Notebook com sistema operacional Windows e pacote Office.", PERFIS[SOFTWARE])
    if not windows.pegadinha:
        raise SystemExit("Notebook com Windows deveria ser pegadinha.")

    sinais = ler_sinais("serviço de monitoramento por câmeras e monitores de vídeo", PERFIS[SOFTWARE])
    if "monitor" in sinais.duras or "monitores" not in sinais.duras:
        raise SystemExit(f"A palavra monitor vazou ou monitores não entrou: {sinais.duras}")

    leitura = classificar(
        "Desenvolvimento de sistema de ponto eletrônico para a prefeitura.",
        None,
        SOFTWARE,
        "ponto eletrônico",
    )
    if leitura.decisao != "relevante":
        raise SystemExit(leitura.explicacao)
    leitura = classificar(
        "Desenvolvimento de sistema de gestão escolar.",
        None,
        SOFTWARE,
        "ponto eletrônico",
    )
    if leitura.decisao != "irrelevante":
        raise SystemExit("Aceitou sistema escolar quando o detalhe pedia ponto eletrônico.")

    espera(
        "Extensão de garantia da plataforma, com licenciamento de direitos permanentes de uso de programas de computador.",
        [{
            "descricao": "Licenciamento de Direitos Permanentes de Uso de Outros Softwares / Programas de Computador",
            "valorTotal": 644067,
            "materialOuServico": "S",
        }],
        "relevante",
    )
    sinais_programa = ler_sinais("programas de computador", PERFIS[SOFTWARE])
    if "computador" in sinais_programa.duras or "programas de computador" not in sinais_programa.fortes:
        raise SystemExit(f"Programa de computador foi lido como máquina: {sinais_programa}")
    espera(
        "Solução de controle de acesso, com fornecimento de equipamentos e licenças de software, instalação e manutenção.",
        [{"descricao": "Sistema de Controle de Acesso", "valorTotal": 11462795, "materialOuServico": "M"}],
        "irrelevante",
    )

    espera(
        "Implantação de sistema de iluminação pública na rodovia municipal.",
        [{"descricao": "Serviço de engenharia para implantação de sistema de iluminação pública", "valorTotal": 800000, "materialOuServico": "S"}],
        "irrelevante",
    )
    espera(
        "Fornecimento, instalação e implantação de sistema de geração de energia solar fotovoltaica.",
        None,
        "irrelevante",
    )
    espera(
        "Locação de sistemas informatizados de softwares de contabilidade pública e gestão de folha de pagamento.",
        [{"descricao": "Item conforme termo de referência", "valorTotal": 89400, "materialOuServico": "S"}],
        "relevante",
    )
    espera(
        "Contratação de softwares de contabilidade pública.",
        [{"descricao": "Item conforme termo de referência", "valorTotal": 1000, "materialOuServico": "S"}],
        "relevante",
    )
    espera(
        "Contratação para cessão de direito de uso de softwares integrados de contabilidade.",
        [{"descricao": "Licença de uso de software de planejamento e contabilidade pública", "valorTotal": 200000, "materialOuServico": "S"}],
        "relevante",
    )
    espera(
        "Execução de obra pública de pavimentação asfáltica com aplicação de concreto betuminoso usinado a quente.",
        [{"descricao": "Aplicação de concreto betuminoso usinado a quente sobre vias pavimentadas", "valorTotal": 1000000, "materialOuServico": "M"}],
        "irrelevante",
    )

    limpeza = classificar(
        "Aquisição de material de limpeza, detergente e água sanitária.",
        None,
        "limpeza",
    )
    if limpeza.decisao != "irrelevante":
        raise SystemExit(limpeza.explicacao)
    servico = classificar(
        "Contratação de serviço de limpeza e conservação predial.",
        None,
        "limpeza",
    )
    if servico.decisao != "relevante":
        raise SystemExit(servico.explicacao)

    print("leitura ok")


if __name__ == "__main__":
    main()
