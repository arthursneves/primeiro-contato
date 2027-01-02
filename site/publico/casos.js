// Os casos ao vivo do visitante. Ficam só neste navegador: nada daqui vai para o servidor.
// As telas Agente e Fila usam este arquivo. Cada conversa é um caso, e ficam os 5 mais recentes.
const CHAVE_DOS_CASOS = "primeiro-contato:casos-ao-vivo";
const CHAVE_ANTIGA = "primeiro-contato:caso-ao-vivo";  // guardava um caso só, sem a conversa
const MAXIMO_DE_CASOS = 5;
const CASO_VALE_POR = 24 * 60 * 60 * 1000;  // 24 horas, igual à memória assinada pelo servidor
const SELO_AO_VIVO = "Ao vivo, só neste navegador";
const SELO_RESPONDIDO = "✓ Respondido";  // responder não é resolver
const SELO_ANDAMENTO = "Em andamento";
const SELO_EQUIPE = "Equipe respondeu";  // não muda o lugar do caso
const SELO_RESOLVIDO = "✓ Resolvido: o cliente confirmou";

const MAXIMO_DA_RESPOSTA = 1000;  // letras em cada resposta do atendente
const NOMES = { cliente: "Cliente", agente: "Agente", atendente: "Atendente" };  // quem fala na conversa

// Texto estragado, formato antigo ou caso vencido: fica de fora, sem dar erro.
function casoValido(c) {
  return Boolean(c) && typeof c.id === "string" && typeof c.conversa === "string" && typeof c.lugar === "string"
    && c.lugar !== "sozinho"  // nome antigo, de antes de separar "Respondidos" e "Em andamento"
    && Date.now() - c.guardado_em < CASO_VALE_POR
    && Boolean(c.ficha) && Array.isArray(c.ficha.mensagens)
    && Array.isArray(c.turnos) && c.turnos.length > 0
    && c.turnos.every((t) => t && typeof t.cliente === "string" && t.r && typeof t.r.resposta === "string" && Array.isArray(t.r.passos) && Array.isArray(t.r.acoes));
}

function lerCasos() {
  try {
    if (localStorage.getItem(CHAVE_ANTIGA) !== null) localStorage.removeItem(CHAVE_ANTIGA);
    const texto = localStorage.getItem(CHAVE_DOS_CASOS);
    if (texto === null) return [];
    let lista = null;
    try { lista = JSON.parse(texto); } catch { /* texto estragado */ }
    const validos = Array.isArray(lista) ? lista.filter(casoValido) : [];
    if (!Array.isArray(lista) || validos.length !== lista.length) gravarCasos(validos);  // apaga de verdade o que venceu
    return validos;
  } catch { return []; }  // navegador sem armazenamento
}

function gravarCasos(lista) {
  if (lista.length) localStorage.setItem(CHAVE_DOS_CASOS, JSON.stringify(lista));
  else localStorage.removeItem(CHAVE_DOS_CASOS);
}

// Guarda ou atualiza um caso. Se passar de 5, sai o que está há mais tempo sem mensagem.
function guardarCaso(caso) {
  const outros = lerCasos().filter((c) => c.id !== caso.id);
  gravarCasos([caso, ...outros].sort((a, b) => b.guardado_em - a.guardado_em).slice(0, MAXIMO_DE_CASOS));
}

// Sem id, apaga todos.
function apagarCasos(id) {
  try { gravarCasos(id ? lerCasos().filter((c) => c.id !== id) : []); } catch { /* nada a apagar */ }
}

// ---------- A resposta do atendente ----------
// Fica junto do caso, só neste navegador: { texto, depois_de }.
// "depois_de" diz quantas mensagens do cliente já tinham resposta do agente. É o que mantém a ordem.
// Casos antigos não têm este campo, e uma resposta estragada fica de fora sem perder o caso.
function respostasDaEquipe(caso) {
  return (Array.isArray(caso.respostas) ? caso.respostas : [])
    .filter((r) => r && typeof r.texto === "string" && r.texto.trim() && r.texto.length <= MAXIMO_DA_RESPOSTA
      && Number.isInteger(r.depois_de) && r.depois_de >= 1 && r.depois_de <= caso.turnos.length);
}

// O que o atendente escreveu depois de uma certa quantidade de mensagens, como [quem, texto].
function respostasDepoisDe(caso, quantas) {
  return respostasDaEquipe(caso).filter((r) => r.depois_de === quantas).map((r) => ["atendente", r.texto]);
}

// Devolve o que deu errado, ou vazio se guardou. Não mexe no lugar, na situação nem no prazo de 24 horas do caso.
function guardarResposta(id, escrito) {
  const texto = escrito.trim();
  if (!texto) return "Escreva a resposta antes de enviar.";
  if (texto.length > MAXIMO_DA_RESPOSTA) return `A resposta pode ter até ${MAXIMO_DA_RESPOSTA} caracteres.`;
  const caso = lerCasos().find((c) => c.id === id);
  if (!caso) return "Este caso não está mais neste navegador. A resposta não foi enviada.";
  try {
    guardarCaso({ ...caso, respostas: [...respostasDaEquipe(caso), { texto, depois_de: caso.turnos.length }] });
    return "";
  } catch { return "O navegador não conseguiu guardar a resposta. Ela não foi enviada."; }
}
