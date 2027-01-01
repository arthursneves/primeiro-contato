// Fila da equipe. As decisões ficam só na memória desta página: nada é enviado ao servidor.
const $ = (id) => document.getElementById(id);
let dados = null;
const decisoes = {};  // por caso: { acao, motivo, envio, resposta }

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

// ---------- Os casos ao vivo ----------
// Vêm da tela Agente e ficam só neste navegador (casos.js).
let vivos = [];

function lerVivos() {
  return lerCasos().map((c) => ({ ...c.ficha, id: c.id, ao_vivo: true, lugar: c.lugar, ordem: c.ordem,
    inicio: c.inicio, guardado_em: c.guardado_em, turnos: c.turnos }));
}

function apagarVivos(id) {
  apagarCasos(id);
  vivos.filter((c) => !id || c.id === id).forEach((c) => delete decisoes[c.id]);
  vivos = lerVivos();
  if (location.hash) location.hash = "";
  else mostrarVivos();
  ($("secao-ao-vivo").hidden ? $("titulo-resolvidos") : $("titulo-vivos")).focus({ preventScroll: true });
}

// Os botões de cada caso ao vivo.
function acoesDoCaso(c) {
  const acoes = criar("div", "botoes");
  const continuar = criar("a", "botao-comum", "Continuar como cliente");
  continuar.href = "/agente?caso=" + c.id;
  acoes.append(continuar, botao("Apagar este caso", "", () => apagarVivos(c.id)));
  return acoes;
}

function conversaInteira(c) {
  return c.turnos.flatMap((t) => [["cliente", "Cliente", t.cliente], ["agente", "Agente", t.r.resposta]]).map(([classe, nome, texto]) => {
    const fala = criar("div", "fala " + classe);
    fala.append(criar("b", "", nome), criar("span", "", texto));
    return fala;
  });
}

// O que o agente fez em cada mensagem, com os passos guardados no caso. O desenho é o da tela Agente (passos.js).
// Na tela Agente, a regra aparece dentro de "Consultou". Aqui ela tem uma linha própria.
function passosDaMensagem(r) {
  const REGRAS = "Regras: ";
  const consultou = passosDoTipo(r, "consultou");
  const regras = consultou.filter(([texto]) => texto.startsWith(REGRAS)).map(([texto]) => [texto.slice(REGRAS.length), "Nível do caso: " + r.nivel]);
  return listaDePassos([
    linhaEntendeu(r),
    linhaConsultou(consultou.filter(([texto]) => !texto.startsWith(REGRAS))),
    linhaDoPasso("Regra aplicada", ouNada(regras, "Nenhuma regra nova nesta mensagem")),
    linhaFez(r),
    ...(r.encaminhamento ? [linhaPessoa(r)] : []),  // sem isto, pareceria que o agente não fez nada
    linhaTravas(r, "O que o código garantiu")]);
}

function oQueOAgenteFez(c) {
  try {
    return c.turnos.flatMap((t, i) => [
      ...(c.turnos.length > 1 ? [criar("p", "qual-mensagem", `Mensagem ${i + 1}: "${t.cliente}"`)] : []),
      passosDaMensagem(t.r)]);
  } catch {  // passos estragados no navegador: o resto do caso continua aparecendo
    return [criar("p", "menor", "Não consegui mostrar os passos deste caso.")];
  }
}

// Um caso estragado não pode impedir os outros de aparecer.
function desenhar(casos, comoDesenhar) {
  return casos.flatMap((c, i) => {
    try { return [comoDesenhar(c, i)]; } catch { return []; }
  });
}

function mostrarVivos() {
  // A mesma ordem dos casos gravados. Dentro do mesmo grupo, o mais antigo vem primeiro.
  const abertos = vivos.filter((c) => c.lugar !== "resolvido").sort((a, b) => a.ordem - b.ordem || a.inicio - b.inicio);
  const resolvidos = vivos.filter((c) => c.lugar === "resolvido").sort((a, b) => b.guardado_em - a.guardado_em);
  $("secao-ao-vivo").hidden = !vivos.length;
  $("lista-ao-vivo").replaceChildren(...desenhar(abertos, (c, i) => cartao(c, `${i + 1}º`)));
  $("so-resolvidos").hidden = abertos.length > 0;
  $("apagar-todos").textContent = "Apagar todos";
  $("resolvido-ao-vivo").replaceChildren(...desenhar(resolvidos, cartaoResolvido));
  $("sem-resolvidos").hidden = dados.resolvidos.length + resolvidos.length > 0;
}

// Apagar todos pede um segundo clique, porque não dá para desfazer.
$("apagar-todos").addEventListener("click", () => {
  const confirmar = `Confirmar: apagar ${vivos.length === 1 ? "1 caso" : vivos.length + " casos"}`;
  if ($("apagar-todos").textContent === confirmar) apagarVivos();
  else $("apagar-todos").textContent = confirmar;
});

// O caso que o cliente confirmou: os selos, o assunto, a conversa e o que o agente fez.
function cartaoResolvido(c) {
  const caixa = criar("div", "resolvido");
  caixa.id = "caso-" + c.id;
  const selos = criar("p", "selos");
  selos.append(criar("span", "selo fechado", SELO_RESOLVIDO), criar("span", "selo", SELO_AO_VIVO));
  const conversa = criar("details");
  conversa.append(criar("summary", "", "Ver a conversa inteira"), ...conversaInteira(c));
  const fez = criar("details");
  fez.append(criar("summary", "", "Ver o que o agente fez"), ...oQueOAgenteFez(c));
  caixa.append(selos, criar("h3", "", c.titulo), ...c.alertas.map(([, texto]) => criar("p", "aviso-caso", texto)),
    criar("p", "menor", "O cliente escreveu:"), ...c.mensagens.map((m) => criar("p", "citacao", m)), conversa, fez, acoesDoCaso(c));
  return caixa;
}

// A conversa mudou na tela do Agente: esta se atualiza sozinha, sem recarregar.
function atualizarVivos() {
  const antes = vivos;
  const novos = lerVivos();
  if (JSON.stringify(antes) === JSON.stringify(novos)) return;
  const igual = (c) => novos.find((n) => n.id === c.id);
  // Uma decisão simulada vale só para a mesma ação.
  antes.forEach((c) => { if (igual(c)?.aprovar !== c.aprovar || !igual(c)) delete decisoes[c.id]; });
  const aberto = antes.find((c) => "#" + c.id === location.hash);
  vivos = novos;
  mostrarVivos();
  if ($("tela-caso").hidden || !aberto || JSON.stringify(igual(aberto)) === JSON.stringify(aberto)) return;
  if (!$("tela-caso").querySelector("textarea")) { abrirPeloEndereco(); return; }
  // A pessoa está escrevendo: o texto dela não pode sumir.
  if (!$("mudou")) {
    const aviso = criar("p", "recado", "Este caso mudou em outra aba. Volte para a fila para ver a versão nova.");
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
  if (c.ao_vivo) li.append(acoesDoCaso(c));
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

  mostrarVivos();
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

// Um caso ao vivo que não precisa de uma pessoa: a conversa e o que o agente fez, lado a lado no computador.
function mostrarCasoSimples(c, voltar) {
  const titulo = criar("h1", "", `Seu caso: ${c.titulo}`);
  titulo.tabIndex = -1;
  const grade = criar("div", "grade-caso");
  const esquerda = criar("div");
  const direita = criar("div");
  esquerda.append(parte("A conversa inteira", "", ...conversaInteira(c)));
  direita.append(parte("O que o agente fez", "", ...oQueOAgenteFez(c)));
  grade.append(esquerda, direita);
  $("tela-caso").replaceChildren(criar("p", "visao", "O que o atendente vê"), voltar, criar("span", "selo ao-vivo", SELO_AO_VIVO), titulo,
    criar("p", "menor", c.porque), acoesDoCaso(c), grade);
}

function mostrarCaso(c) {
  const voltar = criar("a", "voltar", "← Voltar para a fila");
  voltar.href = "#";
  if (!c.regras) { mostrarCasoSimples(c, voltar); return; }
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
  $("tela-caso").replaceChildren(criar("p", "visao", "O que o atendente vê"), voltar, ...(c.ao_vivo ? [criar("span", "selo ao-vivo", SELO_AO_VIVO)] : []), titulo,
    criar("p", "menor", `${c.grupo_nome === c.titulo ? "" : c.grupo_nome + ". "}${c.porque} ${quando}`),
    ...(c.ao_vivo ? [acoesDoCaso(c)] : []), ...avisos, decidir,
    criar("p", "menor", "Simulação: suas decisões ficam só nesta página e somem ao recarregar. Nada é enviado ao cliente."),
    grade, c.ao_vivo ? parte("A conversa inteira", "", ...conversaInteira(c)) : linkDoAgente(c));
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
  const id = location.hash.slice(1);
  const vivo = vivos.find((c) => c.id === id);
  const resolvido = vivo?.lugar === "resolvido";  // não há mais o que decidir: ele aparece na própria lista
  let caso = resolvido ? null : vivo || dados.fila.find((c) => c.id === id);
  if (caso) {
    try { mostrarCaso(caso); } catch (erro) {  // texto guardado incompleto: volta para a lista
      if (!caso.ao_vivo) throw erro;
      caso = null;
    }
  }
  $("tela-fila").hidden = Boolean(caso);
  $("tela-caso").hidden = !caso;
  if (caso) {
    $("tela-caso").querySelector("h1").focus({ preventScroll: true });
  } else {
    $("recado").textContent = "";
    mostrarFila();
    if (resolvido) {
      // Limpa o endereço: se o caso reabrir, clicar nele volta a funcionar.
      history.replaceState(null, "", location.pathname);
      $("titulo-resolvidos").focus({ preventScroll: true });
      ($("caso-" + id) || $("titulo-resolvidos")).scrollIntoView({ block: "start" });
      return;
    }
    if (/^(ao-vivo|vivo-)/.test(id)) $("recado").textContent = "Este caso ao vivo não está mais neste navegador. Os casos gravados continuam abaixo.";
  }
  window.scrollTo(0, 0);
}

buscar("/api/fila").then((d) => {
  dados = d;
  vivos = lerVivos();
  $("recado").textContent = "";
  $("conteudo-fila").hidden = false;
  abrirPeloEndereco();
  window.addEventListener("hashchange", abrirPeloEndereco);
  window.addEventListener("storage", atualizarVivos);  // o navegador avisa quando outra aba muda um caso
  window.addEventListener("pageshow", atualizarVivos);  // ao voltar para esta tela pelo botão do navegador
  document.addEventListener("visibilitychange", atualizarVivos);  // no celular, a aba parada pode perder o aviso
}).catch(() => {
  $("conteudo-fila").hidden = true;
  $("recado").className = "aviso-caso";
  $("recado").textContent = "Não consegui carregar os casos. Confira a internet e recarregue a página.";
});
