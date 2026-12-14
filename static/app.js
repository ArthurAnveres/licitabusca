const UFS = ["AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO"];
const PADRAO_MODALIDADE = new Set([4, 6]);

const estado = document.querySelector("#estado");
const saida = document.querySelector("#saida");
const botao = document.querySelector("#buscar");
const caixaPerfis = document.querySelector("#perfis");
const caixaModalidades = document.querySelector("#modalidades");
const seletorUf = document.querySelector("#uf");

let perfilAtual = "software";

function iso(data) {
  const dois = (n) => String(n).padStart(2, "0");
  return `${data.getFullYear()}-${dois(data.getMonth() + 1)}-${dois(data.getDate())}`;
}

function escapar(texto) {
  return String(texto ?? "").replace(/[&<>"']/g, (s) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[s]));
}

function dinheiro(valor, informado) {
  if (!informado) return "Orçamento não informado";
  return new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(valor);
}

function prazo(dias) {
  if (dias == null) return "Prazo não informado";
  if (dias < 0) return "Proposta encerrada";
  if (dias < 1) return "Encerra hoje";
  const n = Math.ceil(dias);
  return n === 1 ? "Encerra em 1 dia" : `Encerra em ${n} dias`;
}

function rotuloCompeticao(faixa) {
  return { baixa: "Baixa", media: "Média", alta: "Alta" }[faixa] || faixa;
}

function rotuloDificuldade(faixa) {
  return { facil: "Mais fácil", media: "Média", dificil: "Difícil" }[faixa] || faixa;
}

function dataLegivel(valor) {
  if (!valor) return "";
  const texto = String(valor);
  const comFuso = /([zZ]|[+-]\d{2}:\d{2})$/.test(texto) ? texto : `${texto}-03:00`;
  const data = new Date(comFuso);
  if (Number.isNaN(data.getTime())) return "";
  return new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" }).format(data);
}

function prepararDatas() {
  const fim = new Date();
  const inicio = new Date();
  inicio.setDate(fim.getDate() - 6);
  document.querySelector("#dataFinal").value = iso(fim);
  document.querySelector("#dataInicial").value = iso(inicio);
}

function preencherUfs() {
  for (const uf of UFS) {
    const opcao = document.createElement("option");
    opcao.value = uf;
    opcao.textContent = uf;
    seletorUf.append(opcao);
  }
}

function escolherPerfil(id) {
  perfilAtual = id;
  for (const botaoPerfil of caixaPerfis.querySelectorAll("button")) {
    botaoPerfil.setAttribute("aria-pressed", String(botaoPerfil.dataset.id === id));
  }
}

async function carregarOpcoes() {
  const resposta = await fetch("/api/perfis");
  const dados = await resposta.json();
  caixaPerfis.innerHTML = "";
  for (const perfil of dados.perfis) {
    const botaoPerfil = document.createElement("button");
    botaoPerfil.type = "button";
    botaoPerfil.dataset.id = perfil.id;
    botaoPerfil.textContent = perfil.nome;
    botaoPerfil.title = perfil.resumo;
    botaoPerfil.setAttribute("aria-pressed", String(perfil.id === perfilAtual));
    botaoPerfil.addEventListener("click", () => escolherPerfil(perfil.id));
    caixaPerfis.append(botaoPerfil);
  }
  caixaModalidades.innerHTML = "";
  for (const modalidade of dados.modalidades) {
    const rotulo = document.createElement("label");
    const marcado = PADRAO_MODALIDADE.has(modalidade.id) ? "checked" : "";
    rotulo.innerHTML = `<input type="checkbox" name="modalidade" value="${modalidade.id}" ${marcado}> ${escapar(modalidade.nome)}`;
    caixaModalidades.append(rotulo);
  }
}

function listaItens(itens, titulo) {
  if (!itens || !itens.length) return "";
  const linhas = itens.map((item) => `<li>${escapar(item.descricao)}</li>`).join("");
  return `<p class="itens"><strong>${titulo}</strong></p><ul class="itens">${linhas}</ul>`;
}

function faixaLucro(item) {
  if (!item.lucroInformado) return "Sem estimativa";
  const minimo = dinheiro(item.lucroMin, true);
  const maximo = dinheiro(item.lucroMax, true);
  return minimo === maximo ? minimo : `${minimo} – ${maximo}`;
}

function cartao(item) {
  const valorExtra = item.srp ? "Registro de preços. A compra sai sob demanda." : "Valor publicado no edital.";
  const lucroExtra = !item.lucroInformado
    ? "O edital não publica o valor."
    : item.srp
      ? "Faixa sobre uma parte do registro, depois de desconto e custo."
      : "Faixa depois de desconto, imposto e custo de entrega.";
  const origem = item.linkOrigem
    ? `<a href="${escapar(item.linkOrigem)}" target="_blank" rel="noreferrer">Portal de origem</a>`
    : "";
  const exclusivo = item.exclusivoMe ? " · exclusiva ME/EPP" : "";
  return `<article class="cartao">
    <p class="meta">${escapar(item.modalidade || "Licitação")} · ${escapar(item.uf || "UF")}${exclusivo} · ${escapar(prazo(item.diasRestantes))}</p>
    <h3>${escapar(item.objeto)}</h3>
    <p class="orgao">${escapar(item.orgao)}${item.municipio ? " · " + escapar(item.municipio) : ""}</p>
    <div class="medidas">
      <div class="medida">
        <span>Valor do edital</span>
        <strong>${escapar(dinheiro(item.valor, item.valorInformado))}</strong>
        <small>${valorExtra}</small>
      </div>
      <div class="medida">
        <span>Lucro estimado</span>
        <strong>${escapar(faixaLucro(item))}</strong>
        <small>${lucroExtra}</small>
      </div>
      <div class="medida ${escapar(item.competicaoFaixa)}">
        <span>Competição</span>
        <strong>${rotuloCompeticao(item.competicaoFaixa)}</strong>
      </div>
      <div class="medida ${escapar(item.dificuldadeFaixa)}">
        <span>Dificuldade</span>
        <strong>${rotuloDificuldade(item.dificuldadeFaixa)}</strong>
      </div>
    </div>
    <p class="leitura">${escapar(item.explicacao)}</p>
    <p class="disputa">${escapar(item.explicacaoDisputa || "")}</p>
    ${listaItens(item.itensNoPerfil, "Itens do edital")}
    <div class="links">
      <a href="${escapar(item.linkPncp)}" target="_blank" rel="noreferrer">Abrir no PNCP</a>
      ${origem}
    </div>
  </article>`;
}

function desenhar(dados) {
  const cartas = dados.resultados.map(cartao).join("");
  const vazio = dados.resultados.length
    ? ""
    : dados.emAndamento
      ? `<div class="vazio"><h2>Nenhum edital do filtro até agora</h2><p>A leitura continua. Os compatíveis aparecem aqui sem esperar o fim do período.</p></div>`
      : `<div class="vazio"><h2>Nada passou nos filtros</h2><p>Alargue o período ou relaxe valor, competição e dificuldade.</p></div>`;
  const cortes = dados.descartes.length
    ? `<section class="descartes">
        <h2>Ficaram de fora</h2>
        <p>Editais parecidos com o filtro, que não entraram na lista.</p>
        <div class="descarte">
          ${dados.descartes.map((item) => `<article>
            <h3>${escapar(item.objeto)}</h3>
            <p>${escapar(item.motivo)}</p>
            <p>${escapar([item.orgao, item.municipio, item.uf].filter(Boolean).join(" · "))}</p>
          </article>`).join("")}
        </div>
      </section>`
    : "";
  const tempo = dados.segundos ? ` Consulta em ${dados.segundos}s.` : "";
  saida.innerHTML = `<p class="resumo">${escapar(dados.resumo)}${escapar(tempo)}</p><div class="lista">${cartas}</div>${vazio}${cortes}`;
}

function pedido() {
  const modalidades = [...document.querySelectorAll("input[name=modalidade]:checked")].map((campo) => Number(campo.value));
  const minimo = document.querySelector("#valorMin").value;
  const maximo = document.querySelector("#valorMax").value;
  return {
    perfil: perfilAtual,
    texto: document.querySelector("#texto").value.trim(),
    dataInicial: document.querySelector("#dataInicial").value,
    dataFinal: document.querySelector("#dataFinal").value,
    uf: seletorUf.value,
    valorMin: minimo === "" ? null : Number(minimo),
    valorMax: maximo === "" ? null : Number(maximo),
    competicaoMax: document.querySelector("#competicaoMax").value,
    dificuldadeMax: document.querySelector("#dificuldadeMax").value,
    modalidades,
    somenteAbertas: document.querySelector("#somenteAbertas").checked,
  };
}

document.querySelector("#filtros").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const corpo = pedido();
  if (!corpo.modalidades.length) {
    estado.textContent = "Escolha ao menos uma modalidade.";
    return;
  }
  botao.disabled = true;
  estado.textContent = "Lendo todas as publicações do período. Pode demorar.";
  saida.innerHTML = "";
  try {
    const resposta = await fetch("/api/buscar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corpo),
    });
    let dados = await resposta.json();
    if (!resposta.ok) {
      const mensagem = String(dados.erro || "A busca não completou.").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
      saida.innerHTML = `<p class="erro">${escapar(mensagem)}</p>`;
      estado.textContent = "";
      return;
    }
    const buscaId = dados.id;
    let cartoesNaTela = -1;
    while (!dados.pronto) {
      await new Promise((resolver) => setTimeout(resolver, 1000));
      const andamento = await fetch(`/api/andamento?id=${encodeURIComponent(buscaId)}`);
      dados = await andamento.json();
      if (!andamento.ok) {
        const mensagem = String(dados.erro || "A busca não completou.").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
        saida.innerHTML = `<p class="erro">${escapar(mensagem)}</p>`;
        estado.textContent = "";
        return;
      }
      if (dados.parcial && dados.parcial.resultados) {
        const quantidade = dados.parcial.resultados.length;
        if (quantidade !== cartoesNaTela) {
          desenhar(dados.parcial);
          cartoesNaTela = quantidade;
        } else {
          const resumo = saida.querySelector(".resumo");
          if (resumo) resumo.textContent = dados.parcial.resumo || "";
        }
      }
      if (!dados.pronto) estado.textContent = dados.mensagem || "Lendo todas as publicações do período.";
    }
    if (dados.erro) {
      saida.innerHTML = `<p class="erro">${escapar(String(dados.erro))}</p>`;
      estado.textContent = "";
      return;
    }
    const resultado = dados.resultado;
    desenhar(resultado);
    const achados = resultado.compativeis === 1 ? "1 compatível" : `${resultado.compativeis} compatíveis`;
    estado.textContent = `${achados} de ${resultado.lidas} lidas.`;
  } catch (erro) {
    saida.innerHTML = `<p class="erro">Não consegui falar com o LicitaBusca. Confira se o servidor ainda está no ar.</p>`;
    estado.textContent = "";
  } finally {
    botao.disabled = false;
  }
});

prepararDatas();
preencherUfs();
carregarOpcoes().catch(() => {
  estado.textContent = "Não carreguei os filtros. Recarregue a página.";
});
