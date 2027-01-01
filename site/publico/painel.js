// Desenha as barras e as tabelas do painel com os totais de numeros.json.
const CANAIS = ["WhatsApp", "E-mail", "Reclame Aqui"];
const reais = (v) => "R$ " + Math.round(v).toLocaleString("pt-BR");
const porcento = (v) => Math.round(v * 100) + "%";
const somar = (lista) => lista.reduce((a, b) => a + b, 0);

// Cria um elemento. O texto entra sempre como texto, nunca como código HTML.
function criar(tipo, classe, texto) {
  const e = document.createElement(tipo);
  if (classe) e.className = classe;
  if (texto !== undefined) e.textContent = texto;
  return e;
}

// ---------- Quadro que aparece ao passar o mouse ou tocar ----------
const dica = criar("div", "dica");
dica.hidden = true;
document.body.append(dica);

function comDica(elemento, texto) {
  elemento.addEventListener("pointermove", (e) => {
    dica.textContent = texto;
    dica.hidden = false;
    dica.style.left = Math.max(8, Math.min(e.clientX + 14, innerWidth - dica.offsetWidth - 8)) + "px";
    dica.style.top = Math.max(8, Math.min(e.clientY + 16, innerHeight - dica.offsetHeight - 8)) + "px";
  });
  elemento.addEventListener("pointerleave", () => { dica.hidden = true; });
}
addEventListener("scroll", () => { dica.hidden = true; }, { passive: true });

// Uma linha do gráfico: nome, barra (com uma ou mais partes) e valor.
function linhaBarra(nome, partes, maior, valor, explicacao) {
  const linha = criar("div", "linha-barra");
  const trilho = criar("div", "trilho");
  const barra = criar("div", "barra");
  barra.style.width = (somar(partes.map((p) => p.valor)) / maior) * 78 + "%"; // sobra lugar para o valor
  for (const p of partes.filter((p) => p.valor > 0)) {
    const pedaco = criar("i", p.cor);
    pedaco.style.flex = p.valor + " 1 0";
    barra.append(pedaco);
  }
  trilho.append(barra, criar("span", "valor", valor));
  linha.append(criar("span", "", nome), trilho);
  comDica(linha, explicacao);
  return linha;
}

function linhaTabela(celulas) {
  const tr = criar("tr");
  celulas.forEach((c, i) => tr.append(criar("td", i ? "num" : "", c)));
  return tr;
}

function desenhar(n) {
  // Custo da operação em 90 dias = conversas x custo do canal x 3
  const custos = (conversas) => conversas.map((q, i) => q * n.custo_por_conversa[i] * n.fator);
  const motivos = n.motivos.map((m) => ({ ...m, custos: custos(m.conversas), total: somar(custos(m.conversas)) }));
  const conversasCanal = CANAIS.map((_, i) => somar(motivos.map((m) => m.conversas[i])));
  const custoCanal = custos(conversasCanal);

  // 1. Custo por canal: duas barras de 100%
  for (const [id, valores, formato] of [
    ["canal-conversas", conversasCanal, (v) => v.toLocaleString("pt-BR") + " conversas na amostra"],
    ["canal-custo", custoCanal, (v) => reais(v) + " em 90 dias (estimativa)"],
  ]) {
    const alvo = document.getElementById(id);
    const total = somar(valores);
    valores.forEach((v, i) => {
      const pedaco = criar("i", "cor-" + i, porcento(v / total));
      pedaco.style.flex = v + " 1 0";
      comDica(pedaco, `${CANAIS[i]}\n${formato(v)}\n${porcento(v / total)} do total`);
      alvo.append(pedaco);
    });
    alvo.setAttribute("aria-label", CANAIS.map((c, i) => `${c}: ${porcento(valores[i] / total)}`).join(", "));
  }

  // 2. Custo por motivo, dividido por canal
  const grafico = document.getElementById("custo-motivo");
  const maior = Math.max(...motivos.map((m) => m.total));
  const tabela = document.getElementById("tabela-motivo");
  for (const m of motivos) {
    const partes = m.custos.map((valor, i) => ({ valor, cor: "cor-" + i }));
    const texto = m.nome + "\n" + CANAIS.map((c, i) => `${c}: ${reais(m.custos[i])}`).join("\n");
    grafico.append(linhaBarra(m.nome, partes, maior, reais(m.total), texto));
    tabela.append(linhaTabela([m.nome, somar(m.conversas).toLocaleString("pt-BR"), ...m.custos.map(reais), reais(m.total)]));
  }
  tabela.append(linhaTabela(["Total", somar(conversasCanal).toLocaleString("pt-BR"), ...custoCanal.map(reais), reais(somar(custoCanal))]));

  // 3. Voltas por motivo
  const totalVoltas = somar(n.voltas.map((v) => v.conversas));
  for (const v of n.voltas) {
    const entrega = ["Rastreio", "Atraso na entrega"].includes(v.nome);
    document.getElementById("voltas-motivo").append(linhaBarra(
      v.nome, [{ valor: v.conversas, cor: entrega ? "cor-entrega" : "cor-cinza" }], n.voltas[0].conversas,
      String(v.conversas), `${v.nome}\n${v.conversas} de ${totalVoltas} voltas (${porcento(v.conversas / totalVoltas)})`));
  }
}

fetch("/numeros.json").then((r) => r.json()).then(desenhar).catch(() => {
  document.getElementById("custo-motivo").textContent = "Não consegui carregar os gráficos. Recarregue a página.";
});
