// Tela do agente: exemplos gravados e mensagens ao vivo.
const $ = (id) => document.getElementById(id);
let conversa = null;  // memória assinada pelo servidor; o navegador só guarda e devolve
let exemplos = [];
let ocupado = false;
let avisoDoDia = ""; // cota acabada ou IA desligada
let turnos = [];     // respostas do agente nesta conversa, para mostrar os passos de cada uma
let inicio = 0;       // hora em que esta conversa começou: a Fila usa para saber se é outro caso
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
    ...(p.conferir_pedido || []).map((a) => ["⚠ " + a, ""]),  // as gravações antigas não têm este campo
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
  $("passos").replaceChildren(mostrarPassos(turnos[posicao]));
}

function responder(r) {
  $("conversa").append(fala("agente", r.resposta));
  turnos.push(r);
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
// Junta o que o agente viu em todas as mensagens desta conversa e guarda só neste navegador.
// A tela da Fila lê daqui. Nada vai para o servidor.
const CHAVE_DO_CASO = "primeiro-contato:caso-ao-vivo";

const SELO_RESOLVIDO = "✓ Resolvido: o cliente confirmou";

function guardar(caso) {
  localStorage.setItem(CHAVE_DO_CASO, JSON.stringify({ ...caso, ao_vivo: true, inicio, guardado_em: Date.now() }));
}

function guardarCaso(caso) {
  const juntos = {};
  for (const campo of ["alertas", "entendeu", "consultou", "travas"]) {
    const vistos = new Map(turnos.filter((r) => r.equipe).flatMap((r) => r.equipe.dos_passos[campo]).map((x) => [JSON.stringify(x), x]));
    juntos[campo] = [...vistos.values()];
  }
  guardar({ ...caso, ...juntos });
}

// O selo fica logo abaixo da resposta que fechou o caso. Um "valeu" depois não cria outro.
function mostrarResolvido(resolvido) {
  if (document.querySelector(".fechou")) return;
  const quadro = criar("section", "fechou");
  quadro.setAttribute("role", "status");
  quadro.append(criar("span", "selo fechado", SELO_RESOLVIDO));
  $("conversa").append(quadro);
  if (!resolvido) return;
  guardar({ ...resolvido, resolvido: true });
  const link = criar("a", "", "Ver na Fila");
  link.href = "/fila#ao-vivo";
  link.target = "_blank";  // em outra aba, para a conversa não se perder
  quadro.append(link, criar("p", "menor", "Abre em outra aba. O caso fica só neste navegador, por até 24 horas."));
}

// Se algo falhar aqui, a conversa continua como estava, só sem este quadro ou sem o botão.
function mostrarAgora(r) {
  try {
    document.querySelector(".agora")?.remove();  // só vale o quadro da última mensagem
    const e = r.equipe;
    if (!e) return;
    if (e.lugar === "resolvido") { mostrarResolvido(e.resolvido); return; }
    document.querySelector(".fechou")?.remove();  // o cliente voltou a reclamar: o caso não está mais resolvido
    if (!e.agora) return;
    const quadro = criar("section", "agora");
    quadro.append(criar("h3", "", "O que acontece agora"), criar("p", "", e.agora));
    $("conversa").append(quadro);
    if (!e.caso) return;
    guardarCaso(e.caso);
    const link = criar("a", "botao-comum", "Ver como isso chega à equipe");
    link.href = "/fila#ao-vivo";
    link.target = "_blank";  // em outra aba, para a conversa não se perder
    quadro.append(link, criar("p", "menor", "Abre em outra aba. O caso fica só neste navegador, por até 24 horas, e ninguém da empresa recebe."));
  } catch (erro) {
    console.warn("Não consegui mostrar o caso ao vivo:", erro);
  }
}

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
    responder(r);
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
  conversa = null;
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
    inicio = Date.now();
    limpar("Ao vivo", "vivo");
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
  responder(r);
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
  $("recado").textContent = e.aviso;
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
