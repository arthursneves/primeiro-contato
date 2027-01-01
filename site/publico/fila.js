// Fila da equipe. As decisões ficam só na memória desta página: nada é enviado ao servidor.
const $ = (id) => document.getElementById(id);
let dados = null;
const decisoes = {};  // por caso: { acao, motivo, envio, resposta }

// Cria um elemento. O texto entra sempre como texto, nunca como código HTML.
function criar(tipo, classe, texto) {
  const e = document.createElement(tipo);
  if (classe) e.className = classe;
  if (texto !== undefined) e.textContent = texto;
  return e;
}

function lista(textos) {
  const ul = criar("ul");
  textos.forEach((t) => ul.append(criar("li", "", t)));
  return ul;
}

function botao(texto, classe, aoClicar) {
  const b = criar("button", classe, texto);
  b.type = "button";
  b.addEventListener("click", aoClicar);
  return b;
}

// Busca os dados no servidor. Desiste depois de 20 segundos e trata resposta de erro como falha.
function buscar(endereco) {
  return fetch(endereco, { signal: AbortSignal.timeout(20000) }).then((r) => {
    if (!r.ok) throw new Error("erro " + r.status);
    return r.json();
  });
}

// ---------- O caso ao vivo ----------
// Veio da tela Agente e está guardado só neste navegador, por até 24 horas.
const CHAVE_DO_CASO = "primeiro-contato:caso-ao-vivo";
const SELO_AO_VIVO = "Ao vivo, só neste navegador";
const SELO_RESOLVIDO = "✓ Resolvido: o cliente confirmou";
let vivo = null;

function lerCasoAoVivo() {
  try {
    const caso = JSON.parse(localStorage.getItem(CHAVE_DO_CASO));
    if (caso && Date.now() - caso.guardado_em < 24 * 60 * 60 * 1000) return caso;
    localStorage.removeItem(CHAVE_DO_CASO);
  } catch { /* navegador sem armazenamento ou texto estragado: a fila abre sem ele */ }
  return null;
}

function apagarCasoAoVivo() {
  try { localStorage.removeItem(CHAVE_DO_CASO); } catch { /* nada a apagar */ }
  vivo = null;
  delete decisoes["ao-vivo"];
  if (location.hash) location.hash = "";
  else mostrarCasoAoVivoNaLista();
}

function mostrarCasoAoVivoNaLista() {
  $("secao-ao-vivo").hidden = true;
  $("resolvido-ao-vivo").replaceChildren();
  $("sem-resolvidos").hidden = dados.resolvidos.length > 0;
  if (!vivo) return;
  try {
    if (vivo.resolvido) {
      $("resolvido-ao-vivo").replaceChildren(cartaoResolvido(vivo));
      $("sem-resolvidos").hidden = true;
      return;
    }
    $("lista-ao-vivo").replaceChildren(cartao(vivo, "→"));
    $("secao-ao-vivo").hidden = false;
  } catch { vivo = null; }
}

// O caso que o cliente confirmou: os selos, o assunto e o que ele escreveu, do começo até a confirmação.
function cartaoResolvido(c) {
  const caixa = criar("div", "resolvido");
  const selos = criar("p", "selos");
  selos.append(criar("span", "selo fechado", SELO_RESOLVIDO), criar("span", "selo", SELO_AO_VIVO));
  caixa.append(selos, criar("h3", "", c.titulo), criar("p", "menor", "O cliente escreveu:"),
    ...c.mensagens.map((m) => criar("p", "citacao", m)),
    botao("Apagar este caso do navegador", "", apagarCasoAoVivo));
  return caixa;
}

// A conversa mudou na aba do Agente: esta tela se atualiza sozinha, sem recarregar.
function atualizarCasoAoVivo() {
  const antes = vivo;
  const agora = lerCasoAoVivo();
  if (JSON.stringify(antes) === JSON.stringify(agora)) return;
  vivo = agora;
  // Uma decisão simulada vale só para o mesmo caso e a mesma ação.
  if (!antes || !agora || antes.inicio !== agora.inicio || antes.aprovar !== agora.aprovar) delete decisoes["ao-vivo"];
  mostrarCasoAoVivoNaLista();
  if ($("tela-caso").hidden || location.hash !== "#ao-vivo") return;
  if (!$("tela-caso").querySelector("textarea")) { abrirPeloEndereco(); return; }
  // A pessoa está escrevendo: o texto dela não pode sumir.
  if (!$("mudou")) {
    const aviso = criar("p", "recado", "Este caso mudou na outra aba. Volte para a fila para ver a versão nova.");
    aviso.id = "mudou";
    aviso.setAttribute("role", "status");
    $("tela-caso").querySelector("h1").after(aviso);
  }
}

// ---------- 1. A lista ----------
// Um caso na lista: a marca (como "1º"), o grupo, a mensagem e os selos.
function cartao(c, marca) {
  const li = criar("li");
  const link = criar("a", "caso " + c.grupo);
  link.href = "#" + c.id;
  const texto = criar("span");
  texto.append(criar("b", "", c.grupo_nome), criar("span", "", c.mensagens[0]), criar("small", "", "Por que está aqui: " + c.porque));
  link.append(criar("strong", "", marca), texto);
  const decisao = decisoes[c.id] || {};
  const selos = criar("em");
  if (c.ao_vivo) selos.append(criar("i", "selo", SELO_AO_VIVO));
  c.alertas.forEach(([curto]) => selos.append(criar("i", "selo aviso", curto)));
  [decisao.acao, decisao.envio].filter(Boolean).forEach((d) => selos.append(criar("i", "selo gravado", d + " (simulação)")));
  if (selos.children.length) texto.append(selos);
  li.append(link);
  return li;
}

function mostrarFila() {
  const d = dados;
  if (!d.gravados) {
    $("recado").textContent = `As ${d.total} gravações do agente estão pendentes. A fila aparece aqui quando elas forem feitas, porque não mostro resultado inventado.`;
  } else if (d.pendentes.length) {
    $("recado").textContent = `Fila parcial: ${d.gravados} de ${d.total} casos gravados. Os outros estão no fim da página.`;
  }

  $("ordem-caixa").open = !d.fila.length;
  $("ordem").replaceChildren(...d.ordem.map((o) => {
    const li = criar("li");
    li.append(criar("strong", "", o.nome + ". "), o.porque);
    return li;
  }));

  mostrarCasoAoVivoNaLista();
  $("fila").replaceChildren(...d.fila.map((c, i) => cartao(c, `${i + 1}º`)));
  if (!d.fila.length) {
    $("fila").replaceChildren(criar("li", "menor", d.gravados ? "Nenhum dos casos gravados precisou de uma pessoa." : "Nenhum caso ainda: gravações pendentes."));
  }

  $("titulo-sozinho").textContent = d.gravados
    ? `O agente agiu sozinho em ${d.sozinho.length} de ${d.gravados} ${d.gravados === 1 ? "caso gravado" : "casos gravados"}`
    : "O agente agiu sozinho";
  $("sozinho").replaceChildren(...d.sozinho.map((c) => {
    const caixa = criar("details", "resolvido");
    caixa.append(criar("summary", "", c.titulo), criar("div", "fala agente", c.resposta));
    if (c.acoes.length) caixa.append(criar("p", "menor", "O que ele fez: " + c.acoes.join("; ") + ". Ação simulada."));
    caixa.append(linkDoAgente(c));
    return caixa;
  }));
  if (!d.gravados) $("sozinho").replaceChildren(criar("p", "", "Ainda sem resultado: gravações pendentes."));

  $("resolvidos").replaceChildren(...d.resolvidos.map((t) => criar("li", "", t)));

  $("secao-cliente").hidden = !d.aguarda_cliente.length;
  $("aguarda-cliente").replaceChildren(...d.aguarda_cliente.map((t) => criar("li", "", t)));
  $("secao-pendentes").hidden = !d.pendentes.length;
  $("pendentes").replaceChildren(...d.pendentes.map((t) => criar("li", "", t)));
}

function linkDoAgente(c) {
  const p = criar("p", "menor");
  const a = criar("a", "", "Ver a gravação completa na tela Agente");
  a.href = "/agente?exemplo=" + c.id;
  p.append(a);
  return p;
}

// ---------- 2. Um caso ----------
function parte(titulo, classe, ...conteudo) {
  const caixa = criar("section", "parte-caso " + classe);
  caixa.append(criar("h2", "", titulo), ...conteudo);
  return caixa;
}

function comExplicacao(itens) {
  return itens.map(([texto, porque]) => {
    const p = criar("p", "", texto);
    if (porque) p.append(criar("small", "", porque));
    return p;
  });
}

function mostrarCaso(c) {
  const voltar = criar("a", "voltar", "← Voltar para a fila");
  voltar.href = "#";
  const posicao = dados.fila.indexOf(c) + 1;
  const titulo = criar("h1", "", c.ao_vivo ? `Seu caso: ${c.titulo}` : `${posicao}º da fila: ${c.titulo}`);
  titulo.tabIndex = -1;

  // No topo: os avisos, o que o cliente escreveu e as duas decisões, uma ao lado da outra.
  const avisos = c.alertas.map(([, texto]) => criar("p", "aviso-caso", texto));
  const escreveu = parte("O cliente escreveu", "", ...c.mensagens.map((m) => criar("p", "citacao", m)));
  const acao = parte(c.tarefas.length ? "O que a pessoa precisa fazer" : "Ação sugerida",
    c.grupo === "reacao" ? "alerta" : "", lista(c.tarefas.length ? c.tarefas : c.acoes));
  const mensagem = c.rascunho
    ? parte("Rascunho da IA, confira antes de enviar", "rascunho",
      criar("p", "menor", "O cliente não viu este texto. Nada é enviado sem uma pessoa aprovar."))
    : parte("Sua resposta ao cliente", "", criar("p", "menor", c.sem_rascunho));
  const areaAcao = criar("div");
  const areaMensagem = criar("div");
  acao.append(areaAcao);
  mensagem.append(areaMensagem);
  const decidir = criar("div", "grade-decidir");
  const coluna = criar("div");
  coluna.append(escreveu, acao);
  decidir.append(coluna, mensagem);

  // Embaixo: o que ajuda a conferir.
  const resumo = parte("Resumo", "", criar("p", "menor", "O agente entendeu:"), ...comExplicacao(c.entendeu));
  if (c.ja_tentado.length) resumo.append(criar("p", "menor", "Já foi tentado:"), lista(c.ja_tentado));
  const regra = parte("Regra aplicada", "", ...comExplicacao(c.regras), criar("p", "menor", "Nível: " + c.nivel));
  if (c.travas.length) {
    regra.append(criar("p", "menor", "O que o código garantiu:"), lista(c.travas.map(([t, p]) => (p ? `${t}: ${p}` : t))));
  }
  const recebida = parte("O cliente já recebeu", "", criar("p", "menor", c.ao_vivo ? "Texto fixo, enviado pelo código nesta conversa." : "Texto fixo, enviado pelo código na gravação."),
    criar("div", "fala agente", c.resposta));
  const grade = criar("div", "grade-caso");
  const esquerda = criar("div");
  const direita = criar("div");
  esquerda.append(parte("O que falta", "", lista(c.falta)), recebida);
  direita.append(resumo, parte("O que o agente consultou", "", lista(c.consultou.length ? c.consultou : ["Nada além das regras."])), regra);
  grade.append(esquerda, direita);

  const quando = c.ao_vivo ? `Recebido em ${new Date(c.guardado_em).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })}.` : `Gravado em ${c.gravado_em}.`;
  $("tela-caso").replaceChildren(voltar, ...(c.ao_vivo ? [criar("span", "selo ao-vivo", SELO_AO_VIVO)] : []), titulo,
    criar("p", "menor", `${c.grupo_nome === c.titulo ? "" : c.grupo_nome + ". "}${c.porque} ${quando}`),
    ...avisos, decidir,
    criar("p", "menor", "Simulação: suas decisões ficam só nesta página e somem ao recarregar. Nada é enviado ao cliente."),
    grade, c.ao_vivo ? botao("Apagar este caso do navegador", "", apagarCasoAoVivo) : linkDoAgente(c));
  mostrarAcao(c, areaAcao);
  mostrarMensagem(c, areaMensagem);
}

// ---------- 3. As decisões, todas simuladas ----------
// São duas, separadas: a ação (como o reenvio) e a mensagem ao cliente. Uma nunca decide a outra.
function decisaoDe(c) {
  return decisoes[c.id] || (decisoes[c.id] = { acao: "", motivo: "", envio: "", resposta: c.rascunho ? c.rascunho.texto : "" });
}

// O rascunho com os trechos marcados e, embaixo, o porquê de cada um.
function mostrarRascunho(rascunho) {
  const texto = criar("div", "fala agente");
  const avisos = [];
  rascunho.partes.forEach(([trecho, motivo]) => {
    texto.append(criar(motivo ? "mark" : "span", "", trecho));
    if (motivo) avisos.push(`"${trecho}": ${motivo}.`);
  });
  return avisos.length
    ? [texto, criar("p", "", avisos.length === 1 ? "Confira 1 trecho marcado:" : `Confira ${avisos.length} trechos marcados:`), lista(avisos)]
    : [texto, criar("p", "menor", "O código não marcou nenhum trecho. Mesmo assim, leia antes de enviar.")];
}

// Recado que aparece depois de decidir, com o botão de desfazer.
function decidido(area, frases, desfazer) {
  const aviso = criar("div", "recado decidido");
  aviso.tabIndex = -1;
  aviso.setAttribute("role", "status");
  aviso.append(...frases.map((f) => criar("p", "", f)));
  area.append(aviso, botao("Desfazer", "", desfazer));
}

// Caixa de texto usada para editar a mensagem e para escrever o motivo da recusa.
function abrirCaixa(area, rotulo, valor, confirmar, seVazio, aoConfirmar, refazer) {
  const caixa = criar("div", "caixa-edicao");
  const label = criar("label", "", rotulo);
  label.htmlFor = "caixa-" + area.id;
  const campo = criar("textarea");
  campo.id = label.htmlFor;
  campo.value = valor;
  const erro = criar("p", "recado");
  erro.setAttribute("role", "alert");
  const acoes = criar("div", "botoes");
  acoes.append(botao(confirmar, "principal", () => {
    const escrito = campo.value.trim();
    if (!escrito) { erro.textContent = seVazio; campo.focus(); return; }
    aoConfirmar(escrito);
    refazer();
  }), botao("Cancelar", "", refazer));
  caixa.append(label, campo, erro, acoes);
  area.replaceChildren(caixa);
  campo.focus();
}

// Desenha de novo só um dos blocos e leva o foco do teclado para ele.
function redesenhar(desenho, c, area) {
  desenho(c, area);
  area.querySelector("[tabindex], button")?.focus();
}

function mostrarAcao(c, area) {
  area.id = "area-acao";
  area.replaceChildren();
  const decisao = decisaoDe(c);
  const refazer = () => redesenhar(mostrarAcao, c, area);
  if (c.grupo === "reacao") {
    area.append(criar("p", "menor", "Este caso não pode ser aprovado com um clique: uma pessoa precisa cumprir os passos acima."));
  }
  if (!c.pode_aprovar) return;
  if (decisao.acao) {
    const frases = [`${decisao.acao} (simulação). Nada foi alterado.`];
    if (decisao.motivo) frases.push("Motivo: " + decisao.motivo, "O caso continua com a equipe.");
    if (c.grupo === "volta") frases.push("O caso segue aberto até o cliente confirmar que deu certo.");
    decidido(area, frases, () => { decisao.acao = decisao.motivo = ""; refazer(); });
    return;
  }
  const botoes = criar("div", "botoes");
  botoes.append(
    botao("Aprovar " + c.aprovar, "principal", () => { decisao.acao = "Ação aprovada: " + c.aprovar; refazer(); }),
    botao("Recusar " + c.aprovar, "", () => abrirCaixa(area, "Motivo da recusa", "", "Confirmar recusa",
      "Escreva o motivo para recusar.", (motivo) => { decisao.acao = "Ação recusada: " + c.aprovar; decisao.motivo = motivo; }, refazer)));
  area.append(botoes, criar("p", "menor", "Isto não envia a mensagem ao cliente."));
}

function mostrarMensagem(c, area) {
  area.id = "area-mensagem";
  area.replaceChildren();
  const decisao = decisaoDe(c);
  const refazer = () => redesenhar(mostrarMensagem, c, area);
  const editada = decisao.resposta !== (c.rascunho ? c.rascunho.texto : "");
  if (editada) area.append(criar("div", "fala agente", decisao.resposta), criar("p", "menor", "Texto editado por você nesta simulação."));
  else if (c.rascunho) area.append(...mostrarRascunho(c.rascunho));

  if (decisao.envio) {
    decidido(area, [`${decisao.envio} (simulação). O cliente não recebeu nada.`], () => { decisao.envio = ""; refazer(); });
    return;
  }
  if (!c.pode_editar) return;  // em reação adversa e saúde, a pessoa assume fora desta tela
  const botoes = criar("div", "botoes");
  if (decisao.resposta) {
    botoes.append(botao("Enviar mensagem", "principal", () => { decisao.envio = "Mensagem enviada"; refazer(); }));
  }
  botoes.append(botao(decisao.resposta ? "Editar mensagem" : "Escrever mensagem", "", () => abrirCaixa(area, "Mensagem ao cliente",
    decisao.resposta, "Salvar mensagem", "Escreva a mensagem.", (novo) => { decisao.resposta = novo; }, refazer)));
  area.append(botoes);
  if (c.pode_aprovar) area.append(criar("p", "menor", "Enviar a mensagem não aprova a ação."));
}

// ---------- Troca entre a lista e o caso ----------
// O endereço guarda o caso aberto (/fila#cliente-que-volta). Assim o botão "voltar" do navegador funciona.
function abrirPeloEndereco() {
  const pediuAoVivo = location.hash === "#ao-vivo";
  const resolvido = pediuAoVivo && vivo?.resolvido;  // não há mais o que decidir: ele aparece na própria lista
  let caso = resolvido ? null : pediuAoVivo ? vivo : dados.fila.find((c) => "#" + c.id === location.hash);
  if (caso && pediuAoVivo) {
    try { mostrarCaso(caso); } catch { caso = vivo = null; }  // texto guardado incompleto: volta para a lista
  }
  $("tela-fila").hidden = Boolean(caso);
  $("tela-caso").hidden = !caso;
  if (caso) {
    if (!pediuAoVivo) mostrarCaso(caso);
    $("tela-caso").querySelector("h1").focus({ preventScroll: true });
  } else {
    $("recado").textContent = "";
    mostrarFila();
    if (resolvido && vivo) {
      // Limpa o #ao-vivo do endereço: se o caso reabrir, clicar nele volta a funcionar.
      history.replaceState(null, "", location.pathname);
      $("titulo-resolvidos").focus({ preventScroll: true });
      $("titulo-resolvidos").scrollIntoView({ block: "start" });
      return;
    }
    if (pediuAoVivo) $("recado").textContent = "O caso ao vivo não está mais neste navegador. Os casos gravados continuam abaixo.";
  }
  window.scrollTo(0, 0);
}

buscar("/api/fila").then((d) => {
  dados = d;
  vivo = lerCasoAoVivo();
  $("recado").textContent = "";
  $("conteudo-fila").hidden = false;
  abrirPeloEndereco();
  window.addEventListener("hashchange", abrirPeloEndereco);
  window.addEventListener("storage", atualizarCasoAoVivo);  // o navegador avisa quando outra aba muda o caso
  document.addEventListener("visibilitychange", atualizarCasoAoVivo);  // no celular, a aba parada pode perder o aviso
}).catch(() => {
  $("conteudo-fila").hidden = true;
  $("recado").className = "aviso-caso";
  $("recado").textContent = "Não consegui carregar os casos. Confira a internet e recarregue a página.";
});
