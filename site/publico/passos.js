// O desenho dos passos do agente. As telas Agente e Fila usam este arquivo.

// Cria um elemento. O texto entra sempre como texto, nunca como código HTML.
function criar(tipo, classe, texto) {
  const e = document.createElement(tipo);
  if (classe) e.className = classe;
  if (texto !== undefined) e.textContent = texto;
  return e;
}

// Uma linha dos passos: o título e os itens, cada um com o porquê embaixo.
function linhaDoPasso(titulo, itens) {
  const li = criar("li");
  const conteudo = criar("div");
  for (const [texto, porque] of itens) {
    const p = criar("p", "", texto);
    if (porque) p.append(criar("small", "", porque));
    conteudo.append(p);
  }
  li.append(criar("strong", "", titulo), conteudo);
  return li;
}

function listaDePassos(linhas) {
  const lista = criar("ol", "passos");
  lista.append(...linhas);
  return lista;
}

function ouNada(itens, texto) {
  return itens.length ? itens : [[texto, ""]];
}

// Os passos de um tipo ("entendeu", "consultou" ou "trava"), como [texto, porquê].
function passosDoTipo(r, tipo) {
  return r.passos.filter((p) => p.tipo === tipo).map((p) => [p.texto, p.porque]);
}

// ---------- As linhas que as duas telas mostram ----------
function linhaEntendeu(r) {
  return linhaDoPasso("Entendeu", ouNada(passosDoTipo(r, "entendeu"), "Nenhum assunto novo nesta mensagem"));
}

function linhaConsultou(itens) {
  return linhaDoPasso("Consultou", ouNada(itens, "Nada nesta mensagem"));
}

function linhaFez(r) {
  const fez = r.acoes.map((a) => [
    `${a.acao}${a.pedido ? ` (${a.pedido})` : ""}: ${a.status} (simulada)`,
    [a.conferir && "Uma pessoa precisa conferir: " + a.conferir, a.anterior && "Registrada em mensagem anterior"]
      .filter(Boolean).join(". ")]);
  return linhaDoPasso("Fez", ouNada(fez, "Nenhuma ação"));
}

function linhaPessoa(r) {
  let pessoa;
  if (r.encaminhamento) {
    pessoa = [`Sim, com prioridade ${r.encaminhamento.prioridade}`, "Por quê: " + r.encaminhamento.motivo];
  } else if (r.acoes.some((a) => a.status === "aguardando aprovação")) {
    pessoa = ["Só para aprovar", "O agente preparou a ação, mas uma pessoa precisa aprovar antes de qualquer mudança."];
  } else {
    pessoa = ["Não nesta mensagem", r.para_a_pessoa ? "O caso foi enviado para a equipe analisar, com a mensagem do cliente." : ""];
  }
  return linhaDoPasso("Chamou uma pessoa?", [pessoa]);
}

function linhaTravas(r, titulo) {
  return linhaDoPasso(titulo, ouNada(passosDoTipo(r, "trava"), "Nenhuma trava foi acionada"));
}
