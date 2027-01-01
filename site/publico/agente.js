// Tela do agente: exemplos gravados e mensagens ao vivo.
const $ = (id) => document.getElementById(id);
let conversa = null;  // memória assinada pelo servidor; o navegador só guarda e devolve
let exemplos = [];
let ocupado = false;
let avisoDoDia = ""; // cota acabada ou IA desligada
let turnos = [];     // { cliente, r }: cada mensagem e a resposta do agente, com os passos
let atual = null;     // o caso desta conversa: { id, inicio, guardado_em }
let semCaso = false;  // o endereço pediu um caso que não está mais aqui
let vez = 0;          // evita que uma resposta atrasada apareça na conversa errada

// Cria um elemento. O texto entra sempre como texto, nunca como código HTML.
function criar(tipo, classe, texto) {
  const e = document.createElement(tipo);
  if (classe) e.className = classe;
  if (texto !== undefined) e.textContent = texto;
  return e;
}

// Busca os dados no servidor. Desiste depois de 20 segundos e trata resposta de erro como falha.
function buscar(endereco) {
  return fetch(endereco, { signal: AbortSignal.timeout(20000) }).then((r) => {
    if (!r.ok) throw new Error("erro " + r.status);
    return r.json();
  });
}

function fala(quem, texto) {
  const caixa = criar("div", "fala " + quem);
  caixa.append(criar("b", "", quem === "cliente" ? "Cliente" : "Agente"), criar("span", "", texto));
  return caixa;
}

// ---------- Os passos do atendimento ----------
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

function mostrarPassos(r) {
  const doTipo = (tipo) => r.passos.filter((p) => p.tipo === tipo).map((p) => [p.texto, p.porque]);
  const ouNada = (itens, texto) => (itens.length ? itens : [[texto, ""]]);

  const fez = r.acoes.map((a) => [
    `${a.acao}${a.pedido ? ` (${a.pedido})` : ""}: ${a.status} (simulada)`,
    [a.conferir && "Uma pessoa precisa conferir: " + a.conferir, a.anterior && "Registrada em mensagem anterior"]
      .filter(Boolean).join(". ")]);

  let pessoa;
  if (r.encaminhamento) {
    pessoa = [[`Sim, com prioridade ${r.encaminhamento.prioridade}`, "Por quê: " + r.encaminhamento.motivo]];
  } else if (r.acoes.some((a) => a.status === "aguardando aprovação")) {
    pessoa = [["Só para aprovar", "O agente preparou a ação, mas uma pessoa precisa aprovar antes de qualquer mudança."]];
  } else {
    pessoa = [["Não nesta mensagem", r.para_a_pessoa ? "O caso foi enviado para a equipe analisar, com a mensagem do cliente." : ""]];
  }

  const p = r.para_a_pessoa;
  const recebe = p ? [linhaDoPasso("O que a pessoa recebe", [
    ...[...(p.conferir_acao || []), ...(p.conferir_pedido || [])].map((a) => ["⚠ " + a, ""]),  // as gravações antigas não têm este campo
    ["Mensagem do cliente, com os dados pessoais reconhecidos escondidos", p.mensagens.join(" / ")],
    ["Assuntos", p.assuntos.join(", ")],
    ...p.avisos.map((a) => ["⚠ " + a, ""]),
    ...(p.outros_assuntos.length ? [["Conferir se também fala de", p.outros_assuntos.join(", ")]] : []),
  ])] : [];
  const h = r.encaminhamento && r.encaminhamento.historico;
  const resumo = h ? [linhaDoPasso("Resumo para a pessoa", [
    ["Já tentado", h.ja_tentado.join(". ")],
    ["O que falta", h.falta.join(". ")],
    ["Próxima ação sugerida", h.proxima_acao],
    ...(Object.keys(h.ja_informado).length
      ? [["O cliente já informou", Object.entries(h.ja_informado).map(([o, q]) => `${o}: ${q}`).join(". ")]] : []),
  ])] : [];
  const caso = r.caso ? [linhaDoPasso("Situação do caso", [r.caso === "resolvido"
    ? ["Resolvido", "O cliente confirmou."]
    : ["Aberto", "Só fecha quando o cliente confirmar que deu certo."]])]
    : r.acoes.some((a) => a.status === "feita") && !r.encaminhamento
      ? [linhaDoPasso("Situação do caso", [["O agente agiu sozinho", "Isso não quer dizer que o caso foi resolvido: só o cliente pode confirmar."]])] : [];

  const lista = criar("ol", "passos");
  lista.append(
    linhaDoPasso("Entendeu", ouNada(doTipo("entendeu"), "Nenhum assunto novo nesta mensagem")),
    linhaDoPasso("Consultou", ouNada(doTipo("consultou"), "Nada nesta mensagem")),
    linhaDoPasso("Fez", ouNada(fez, "Nenhuma ação")),
    linhaDoPasso("Chamou uma pessoa?", pessoa),
    ...recebe,
    ...resumo,
    ...caso,
    linhaDoPasso("Travas do código", ouNada(doTipo("trava"), "Nenhuma trava foi acionada")),
    linhaDoPasso("Nível", [[r.nivel + (r.encaminhamento && r.nivel === "sozinho" ? " pelo assunto, mas uma pessoa assumiu" : ""), `Chamadas à IA nesta mensagem: ${r.chamadas_ao_modelo}`]]));
  return lista;
}

// Os passos ficam ao lado da conversa no computador e abaixo dela no celular.
// Com mais de uma mensagem, há um botão para ver os passos de cada uma.
function mostrarTurno(posicao) {
  $("painel-passos").hidden = false;
  $("abas").replaceChildren(...(turnos.length < 2 ? [] : turnos.map((_, i) => {
    const b = criar("button", "", "Mensagem " + (i + 1));
    b.type = "button";
    b.setAttribute("aria-pressed", i === posicao);
    b.addEventListener("click", () => { mostrarTurno(i); $("abas").children[i].focus(); });
    return b;
  })));
  $("passos").replaceChildren(mostrarPassos(turnos[posicao].r));
}

function responder(r, cliente) {
  $("conversa").append(fala("agente", r.resposta));
  turnos.push({ cliente, r });
  mostrarTurno(turnos.length - 1);
}

function limpar(selo, classe) {
  turnos = [];
  $("painel-passos").hidden = true;
  $("resultado").hidden = false;
  $("selo").className = "selo " + classe;
  $("selo").textContent = selo;
  $("conversa").replaceChildren();
}

// ---------- O que acontece agora ----------
// Guarda a conversa inteira só neste navegador (casos.js). A tela da Fila lê daqui. Nada vai para o servidor.
function guardarConversa(r) {
  // O que fica guardado é o texto sem os dados pessoais, como o servidor devolveu.
  // Se um dado estava partido em duas mensagens, o servidor juntou as anteriores em uma só.
  const juntas = turnos.length - r.mensagens.length;
  turnos.forEach((t, i) => { t.cliente = i < juntas ? "[mensagem com dados pessoais escondidos]" : r.mensagens[i - juntas]; });

  const e = r.equipe;
  const ficha = { ...(e.caso || e.resolvido || e.resumo) };
  if (!e.resolvido) {  // junta o que o agente viu em todas as mensagens
    for (const campo of e.caso ? ["alertas", "entendeu", "consultou", "travas"] : ["alertas"]) {
      const vistos = new Map(turnos.filter((t) => t.r.equipe).flatMap((t) => t.r.equipe.dos_passos[campo]).map((x) => [JSON.stringify(x), x]));
      ficha[campo] = [...vistos.values()];
    }
  }
  atual.guardado_em = Date.now();
  guardarCaso({ ...atual, conversa: r.conversa, lugar: e.lugar, ordem: e.ordem, ficha,
    // A memória assinada vai uma vez só. Dos passos, fica o que a tela precisa para mostrar de novo.
    turnos: turnos.map(({ cliente, r: cada }) => ({ cliente, r: { ...cada, conversa: undefined, mensagens: undefined,
      equipe: cada.equipe && { lugar: cada.equipe.lugar, agora: cada.equipe.agora, dos_passos: cada.equipe.dos_passos } } })) });
  // Com o caso no endereço, recarregar ou voltar para esta tela não perde a conversa.
  history.replaceState(null, "", "/agente?caso=" + atual.id);
}

function bastidores() {
  return criar("p", "visao", "Bastidores: o cliente não vê");
}

function linkDaFila(texto, classe) {
  const link = criar("a", classe, texto);
  link.href = "/fila#" + atual.id;
  return link;
}

// O selo fica logo abaixo da resposta que fechou o caso. Um "valeu" depois não cria outro.
function mostrarResolvido(guardado) {
  if (document.querySelector(".fechou")) return;
  const quadro = criar("section", "fechou");
  quadro.setAttribute("role", "status");
  quadro.append(bastidores(), criar("span", "selo fechado", SELO_RESOLVIDO));
  if (guardado) quadro.append(linkDaFila("Ver na Fila", ""));
  $("conversa").append(quadro);
}

// novo = false quando a tela só está mostrando de novo uma conversa já guardada.
// Se algo falhar aqui, a conversa continua como estava, só sem este quadro ou sem o link.
function mostrarAgora(r, novo = true) {
  const e = r.equipe;
  document.querySelector(".agora")?.remove();  // só vale o quadro da última mensagem
  if (!e) return;
  let guardado = true;
  if (novo) {
    try { guardarConversa(r); } catch (erro) { guardado = false; console.warn("Não consegui guardar o caso:", erro); }
  }
  if (e.lugar === "resolvido") { mostrarResolvido(guardado); return; }
  document.querySelector(".fechou")?.remove();  // o cliente voltou a escrever: o caso não está mais resolvido
  if (!e.agora && !guardado) return;
  const quadro = criar("section", "agora");
  quadro.append(bastidores());
  if (e.agora) quadro.append(criar("h3", "", "O que acontece agora"), criar("p", "", e.agora));
  const comPessoa = !["sozinho", "aguarda_cliente"].includes(e.lugar);
  if (guardado) {
    quadro.append(linkDaFila(comPessoa ? "Ver como isso chega à equipe" : "Ver este caso na Fila", comPessoa ? "botao-comum" : ""),
      criar("p", "menor", "O caso fica só neste navegador, por até 24 horas, e ninguém da empresa recebe. Na Fila, um botão traz você de volta para esta conversa."));
  }
  $("conversa").append(quadro);
}

// ---------- Continuar um caso guardado ----------
function abrirCaso(caso) {
  novaConversa();
  limpar("Ao vivo", "vivo");
  atual = { id: caso.id, inicio: caso.inicio, guardado_em: caso.guardado_em };
  for (const t of caso.turnos) {
    $("conversa").append(fala("cliente", t.cliente));
    responder(t.r, t.cliente);
    mostrarAgora(t.r, false);
  }
  conversa = caso.conversa;  // continua assinada: o servidor confere antes de usar
  $("rotulo").textContent = "Continue a conversa";
  $("nova").hidden = false;
  history.replaceState(null, "", "/agente?caso=" + caso.id);
}

// O mesmo caso pode estar aberto em duas abas. Esta mostra sempre a conversa mais nova.
function sincronizar() {
  if (!atual || ocupado) return;
  const caso = lerCasos().find((c) => c.id === atual.id);
  if (caso && caso.guardado_em > atual.guardado_em) abrirCaso(caso);
}
window.addEventListener("storage", sincronizar);
window.addEventListener("pageshow", sincronizar);
document.addEventListener("visibilitychange", sincronizar);

// ---------- 1. Exemplos gravados ----------
function abrirExemplo(posicao, rolar = true) {
  novaConversa();
  const ex = exemplos[posicao];
  [...$("exemplos").children].forEach((b, i) => b.setAttribute("aria-pressed", i === posicao));
  limpar(ex.gravado_em ? `Exemplo gravado em ${ex.gravado_em}` : "Gravação pendente", ex.gravado_em ? "gravado" : "pendente");
  if (!ex.gravado_em) {
    ex.mensagens.forEach((m) => $("conversa").append(fala("cliente", m)));
    $("conversa").append(criar("p", "recado", "Este exemplo ainda não foi gravado. A resposta e os passos do agente vão aparecer aqui."));
  }
  ex.turnos.forEach((r, i) => {
    $("conversa").append(fala("cliente", ex.mensagens[i]));
    responder(r, ex.mensagens[i]);
  });
  // No computador, a conversa já está ao lado dos exemplos. No celular, é preciso descer até ela.
  if (rolar && matchMedia("(max-width: 900px)").matches) $("resultado").scrollIntoView({ behavior: "smooth", block: "start" });
}

// Ao entrar na tela: abre o exemplo pedido no endereço ou, se não houver, o primeiro já gravado.
function abrirSozinho() {
  if (conversa || ocupado) return;  // a pessoa já começou a escrever para o agente
  const pedido = new URLSearchParams(location.search).get("exemplo");
  const escolhido = exemplos.findIndex((ex) => pedido && ex.id === pedido);
  const gravado = exemplos.findIndex((ex) => ex.gravado_em);
  if (escolhido >= 0) abrirExemplo(escolhido);
  else if (gravado >= 0) abrirExemplo(gravado, false);
  if (semCaso) $("recado").textContent = CASO_SUMIU;
}

// Veio do botão "Continuar como cliente" da Fila, ou recarregou a tela: reabre a conversa, pronta para escrever.
const CASO_SUMIU = "Este caso não está mais neste navegador. Você pode começar uma conversa nova.";
const pedidoDeCaso = new URLSearchParams(location.search).get("caso");
if (pedidoDeCaso) {
  const caso = lerCasos().find((c) => c.id === pedidoDeCaso);
  try {
    semCaso = !caso;
    if (caso) { abrirCaso(caso); $("mensagem").focus(); }
  } catch { semCaso = true; novaConversa(); }  // texto guardado estragado: a tela abre sem ele
}

buscar("/exemplos.json").then((lista) => {
  $("recado-exemplos").textContent = "";
  exemplos = lista;
  lista.forEach((ex, i) => {
    const botao = criar("button", "", ex.titulo);
    botao.type = "button";
    botao.setAttribute("aria-pressed", "false");
    botao.append(criar("small", "", ex.gravado_em ? "Gravado em " + ex.gravado_em : "Gravação pendente"));
    botao.addEventListener("click", () => abrirExemplo(i));
    $("exemplos").append(botao);
  });
  abrirSozinho();
}).catch(() => {
  $("recado-exemplos").className = "aviso-caso";
  $("recado-exemplos").textContent = "Não consegui carregar os exemplos. Confira a internet e recarregue a página.";
});

// ---------- 2. Mensagem ao vivo ----------
function novaConversa() {
  vez += 1;
  conversa = atual = null;
  if (location.search.includes("caso=")) history.replaceState(null, "", "/agente");
  $("nova").hidden = true;
  $("resultado").hidden = true;
  $("painel-passos").hidden = true;
  $("recado").textContent = avisoDoDia;
  $("rotulo").textContent = "Sua mensagem";
  [...$("exemplos").children].forEach((b) => b.setAttribute("aria-pressed", "false"));
}

function mostrarRestantes(n) {
  if (n === null) { $("restantes").textContent = ""; return; } // o servidor não conseguiu contar
  $("restantes").textContent = n === 1 ? "Resta 1 mensagem hoje" : `Restam ${n} mensagens hoje`;
}

async function enviar(evento) {
  evento.preventDefault();
  const mensagem = $("mensagem").value.trim();
  if (ocupado) return;
  if (!mensagem) { $("recado").textContent = "Escreva uma mensagem."; return; }
  if (!conversa) {
    novaConversa();
    limpar("Ao vivo", "vivo");
    const agora = Date.now();
    atual = { id: `vivo-${agora}-${Math.floor(Math.random() * 1000)}`, inicio: agora, guardado_em: agora };
  }
  const minhaVez = vez;
  ocupado = true;
  $("enviar").disabled = true;
  $("enviar").textContent = "Atendendo…";
  $("recado").textContent = "";
  const falaCliente = fala("cliente", mensagem);
  const espera = criar("p", "menor", "O agente está trabalhando. Pode levar até um minuto.");
  $("conversa").append(falaCliente, espera);

  let r;
  try {
    const resposta = await fetch("/api/mensagem", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mensagem, conversa }),
    });
    r = await resposta.json();
  } catch {
    r = { aviso: "Não consegui falar com o servidor. Confira se ele está aberto e tente de novo." };
  }
  ocupado = false;
  $("enviar").disabled = false;
  $("enviar").textContent = "Enviar";
  if (r.mensagens_restantes !== undefined) mostrarRestantes(r.mensagens_restantes);
  if (minhaVez !== vez) return; // a pessoa já abriu outra coisa

  espera.remove();
  if (r.aviso) {
    falaCliente.remove();  // o texto continua na caixa, para tentar de novo
    if (r.motivo === "conversa") novaConversa();
    else if (!conversa) $("resultado").hidden = true;
    $("recado").textContent = r.aviso;
    return;
  }
  conversa = r.conversa;
  responder(r, mensagem);
  mostrarAgora(r);
  falaCliente.scrollIntoView({ behavior: "smooth", block: "start" });
  $("mensagem").value = "";
  $("rotulo").textContent = "Continue a conversa";
  $("nova").hidden = false;
}

$("formulario").addEventListener("submit", enviar);
$("nova").addEventListener("click", () => { novaConversa(); $("mensagem").focus(); });

buscar("/api/estado").then((e) => {
  avisoDoDia = e.aviso;
  $("recado").textContent = e.aviso || (semCaso ? CASO_SUMIU : "");
  mostrarRestantes(e.mensagens_restantes);
  $("pedidos").replaceChildren();
  for (const p of e.pedidos) {
    const tr = criar("tr");
    [p.numero, p.produto, p.status, p.prazo].forEach((c) => tr.append(criar("td", "", c)));
    $("pedidos").append(tr);
  }
}).catch(() => {
  $("recado").textContent = "Não consegui falar com o servidor. Recarregue a página.";
  $("pedidos").firstElementChild.firstElementChild.textContent = "Não consegui carregar os pedidos.";
});
