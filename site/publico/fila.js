// Fila da equipe. As decisões ficam só na memória desta página, e a resposta ao vivo fica junto do caso (casos.js).
// Nada é enviado ao servidor.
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
    inicio: c.inicio, guardado_em: c.guardado_em, turnos: c.turnos, respostas: respostasDaEquipe(c) }));
}

function apagarVivos(id) {
  apagarCasos(id);
  vivos.filter((c) => !id || c.id === id).forEach((c) => delete decisoes[c.id]);
  vivos = lerVivos();
  if (location.hash) location.hash = "";
  else mostrarVivos();
  ($("secao-ao-vivo").hidden ? $("titulo-respondidos") : $("titulo-vivos")).focus({ preventScroll: true });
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
  return c.turnos.flatMap((t, i) => [["cliente", t.cliente], ["agente", t.r.resposta], ...respostasDepoisDe(c, i + 1)]).map(([quem, texto]) => {
    const fala = criar("div", "fala " + quem);
    fala.append(criar("b", "", NOMES[quem]), criar("span", "", texto));
    return fala;
  });
}

// Os selos de um caso ao vivo. "Equipe respondeu" não diz que a ação foi aprovada nem que o caso fechou.
function selosAoVivo(c) {
  return [SELO_AO_VIVO, ...(c.respostas.length ? [SELO_EQUIPE] : [])].map((texto) => criar("span", "selo", texto));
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

// Estes casos não esperam o cliente nem uma pessoa da equipe. Cada um aparece inteiro na sua parte da lista.
const PARTES = {
  andamento: { titulo: "titulo-andamento", ao_vivo: "andamento-ao-vivo", selo: SELO_ANDAMENTO, classe: "selo" },
  respondido: { titulo: "titulo-respondidos", ao_vivo: "respondidos-ao-vivo", selo: SELO_RESPONDIDO, classe: "selo respondido" },
  resolvido: { titulo: "titulo-resolvidos", ao_vivo: "resolvido-ao-vivo", selo: SELO_RESOLVIDO, classe: "selo fechado" },
};

function mostrarVivos() {
  // A mesma ordem dos casos gravados. Dentro do mesmo grupo, o mais antigo vem primeiro.
  const abertos = vivos.filter((c) => !PARTES[c.lugar]).sort((a, b) => a.ordem - b.ordem || a.inicio - b.inicio);
  const daParte = (lugar) => vivos.filter((c) => c.lugar === lugar).sort((a, b) => b.guardado_em - a.guardado_em);
  $("secao-ao-vivo").hidden = !vivos.length;
  $("lista-ao-vivo").replaceChildren(...desenhar(abertos, (c, i) => cartao(c, `${i + 1}º`)));
  $("so-resolvidos").hidden = abertos.length > 0;
  $("apagar-todos").textContent = "Apagar todos";
  for (const [lugar, p] of Object.entries(PARTES)) $(p.ao_vivo).replaceChildren(...desenhar(daParte(lugar), cartaoDaParte));
  $("sem-resolvidos").hidden = dados.resolvidos.length + daParte("resolvido").length > 0;
  $("sem-andamento").hidden = dados.andamento.length + daParte("andamento").length > 0;
}

// Apagar todos pede um segundo clique, porque não dá para desfazer.
$("apagar-todos").addEventListener("click", () => {
  const confirmar = `Confirmar: apagar ${vivos.length === 1 ? "1 caso" : vivos.length + " casos"}`;
  if ($("apagar-todos").textContent === confirmar) apagarVivos();
  else $("apagar-todos").textContent = confirmar;
});

// A pergunta do cliente e a resposta do agente, para ver rápido o que foi atendido.
function perguntaEResposta(pergunta, resposta) {
  return [criar("p", "menor", "O cliente escreveu:"), criar("p", "citacao", pergunta),
    criar("p", "menor", "O agente respondeu:"), criar("div", "fala agente", resposta)];
}

// A última mensagem em que o agente fez algo. Assim, um "ok, obrigado" não esconde a resposta.
function mensagemAtendida(c) {
  return [...c.turnos].reverse().find((t) => t.r.passos.some((p) => p.tipo === "fez")) || c.turnos[0];
}

// Um caso ao vivo em andamento, respondido ou resolvido: os selos, o assunto, a conversa e o que o agente fez.
function cartaoDaParte(c) {
  const { selo, classe } = PARTES[c.lugar];
  const caixa = criar("div", "resolvido");
  caixa.id = "caso-" + c.id;
  const selos = criar("p", "selos");
  selos.append(criar("span", classe, selo), ...selosAoVivo(c));
  const conversa = criar("details");
  conversa.append(criar("summary", "", "Ver a conversa inteira"), ...conversaInteira(c));
  const fez = criar("details");
  fez.append(criar("summary", "", "Ver o que o agente fez"), ...oQueOAgenteFez(c));
  const atendida = mensagemAtendida(c);
  const resumo = c.lugar === "resolvido"
    ? [criar("p", "menor", "O cliente escreveu:"), ...c.mensagens.map((m) => criar("p", "citacao", m))]
    : perguntaEResposta(atendida.cliente, atendida.r.resposta);
  caixa.append(selos, criar("h3", "", c.titulo), ...c.alertas.map(([, texto]) => criar("p", "aviso-caso", texto)),
    ...(c.lugar === "andamento" ? [criar("p", "", c.porque)] : []), ...resumo, conversa, fez, acoesDoCaso(c));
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
  if (![...$("tela-caso").querySelectorAll("textarea")].some((campo) => campo.value.trim())) { abrirPeloEndereco(); return; }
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
  if (c.ao_vivo) selos.append(...selosAoVivo(c));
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

  $("quantos-respondidos").textContent = d.gravados
    ? `Nos casos gravados: ${d.respondidos.length} de ${d.gravados}.` : "Ainda sem resultado: gravações pendentes.";
  $("respondidos").replaceChildren(...d.respondidos.map((c) => cartaoGravado(c, "respondido")));
  $("andamento").replaceChildren(...d.andamento.map((c) => cartaoGravado(c, "andamento")));

  $("resolvidos").replaceChildren(...d.resolvidos.map((t) => criar("li", "", t)));

  $("secao-cliente").hidden = !d.aguarda_cliente.length;
  $("aguarda-cliente").replaceChildren(...d.aguarda_cliente.map((t) => criar("li", "", t)));
  $("secao-pendentes").hidden = !d.pendentes.length;
  $("pendentes").replaceChildren(...d.pendentes.map((t) => criar("li", "", t)));
}

// Um caso gravado que o agente atendeu sozinho.
function cartaoGravado(c, lugar) {
  const caixa = criar("div", "resolvido");
  const selos = criar("p", "selos");
  selos.append(criar("span", PARTES[lugar].classe, PARTES[lugar].selo), criar("span", "selo", "Gravado"));
  caixa.append(selos, criar("h3", "", c.titulo), ...(c.porque ? [criar("p", "", c.porque)] : []), ...perguntaEResposta(c.pergunta, c.resposta));
  if (c.acoes.length) caixa.append(criar("p", "menor", "O que ele fez: " + c.acoes.join("; ") + ". Ação simulada."));
  caixa.append(linkDoAgente(c));
  return caixa;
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
  const selos = criar("p", "selos");
  selos.append(...selosAoVivo(c));
  $("tela-caso").replaceChildren(criar("p", "visao", "O que o atendente vê"), voltar, selos, titulo,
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
    : parte("Sua resposta ao cliente", "", ...(c.ao_vivo ? comoResponder(c) : [criar("p", "menor", c.sem_rascunho)]));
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

  // Ao vivo, os selos e a conversa mudam quando o atendente responde.
  const selos = criar("p", "selos");
  const conversa = criar("div");
  const mostrarConversa = (caso) => {
    selos.replaceChildren(...selosAoVivo(caso));
    conversa.replaceChildren(...conversaInteira(caso));
  };
  if (c.ao_vivo) mostrarConversa(c);

  const quando = c.ao_vivo ? `Recebido em ${new Date(c.guardado_em).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })}.` : `Gravado em ${c.gravado_em}.`;
  $("tela-caso").replaceChildren(criar("p", "visao", "O que o atendente vê"), voltar, ...(c.ao_vivo ? [selos] : []), titulo,
    criar("p", "menor", `${c.grupo_nome === c.titulo ? "" : c.grupo_nome + ". "}${c.porque} ${quando}`),
    ...(c.ao_vivo ? [acoesDoCaso(c)] : []), ...avisos, decidir,
    criar("p", "menor", c.ao_vivo
      ? "Simulação: nenhuma ação é feita de verdade, e a decisão sobre ela some ao recarregar. Sua resposta fica na conversa enquanto o caso existir neste navegador."
      : "Simulação: suas decisões ficam só nesta página e somem ao recarregar. Nada é enviado ao cliente."),
    grade, c.ao_vivo ? parte("A conversa inteira", "", conversa) : linkDoAgente(c));
  mostrarAcao(c, areaAcao);
  if (c.ao_vivo) mostrarResposta(c, areaMensagem, mostrarConversa);
  else mostrarMensagem(c, areaMensagem);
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

// Ao vivo: o que aparece acima da caixa de resposta.
function comoResponder(c) {
  return [
    ...(/a IA não escreve resposta/.test(c.sem_rascunho) ? [criar("p", "menor", c.sem_rascunho)] : []),  // reação adversa e saúde
    criar("p", "", "Escreva como atendente. O cliente vai ver sua resposta na conversa."),
    criar("p", "menor", "É uma simulação, só neste navegador. Não escreva dados pessoais."),
  ];
}

// Ao vivo: a resposta entra na conversa do caso. Não aprova a ação, não fecha o caso e não muda o lugar dele.
function mostrarResposta(c, area, aoEnviar) {
  const label = criar("label", "", "Mensagem ao cliente");
  const campo = criar("textarea");
  label.htmlFor = campo.id = "resposta-da-equipe";
  campo.maxLength = MAXIMO_DA_RESPOSTA;
  const recado = criar("div", "recado");
  recado.setAttribute("role", "status");
  const botoes = criar("div", "botoes");
  botoes.append(botao("Enviar resposta", "principal", () => {
    const erro = guardarResposta(c.id, campo.value);
    if (erro) { recado.replaceChildren(erro); campo.focus(); return; }
    campo.value = "";
    vivos = lerVivos();
    aoEnviar(vivos.find((v) => v.id === c.id));
    const ver = criar("a", "", "Ver como cliente");
    ver.href = "/agente?caso=" + c.id;
    recado.replaceChildren("Resposta enviada. Ela já está na conversa do cliente. ", ver);
  }), criar("span", "menor", `Até ${MAXIMO_DA_RESPOSTA} caracteres`));
  area.append(label, campo, recado, botoes);
  if (c.pode_aprovar) area.append(criar("p", "menor", "Responder não aprova a ação nem encerra o caso."));
  else area.append(criar("p", "menor", "Responder não encerra o caso."));
}

// Nos exemplos gravados: a mensagem é só uma simulação desta página.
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
  const naLista = PARTES[vivo?.lugar];  // não há o que decidir: ele aparece na própria lista
  let caso = naLista ? null : vivo || dados.fila.find((c) => c.id === id);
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
    if (naLista) {
      // Limpa o endereço: se o caso reabrir, clicar nele volta a funcionar.
      history.replaceState(null, "", location.pathname);
      $(naLista.titulo).focus({ preventScroll: true });
      ($("caso-" + id) || $(naLista.titulo)).scrollIntoView({ block: "start" });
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
