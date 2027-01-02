// Os casos ao vivo do visitante. Ficam só neste navegador: nada daqui vai para o servidor.
// As telas Agente e Fila usam este arquivo. Cada conversa é um caso, e ficam os 5 mais recentes.
const CHAVE_DOS_CASOS = "primeiro-contato:casos-ao-vivo";
const CHAVE_ANTIGA = "primeiro-contato:caso-ao-vivo";  // guardava um caso só, sem a conversa
const MAXIMO_DE_CASOS = 5;
const CASO_VALE_POR = 24 * 60 * 60 * 1000;  // 24 horas, igual à memória assinada pelo servidor
const SELO_AO_VIVO = "Ao vivo, só neste navegador";
const SELO_RESPONDIDO = "✓ Respondido";  // responder não é resolver
const SELO_ANDAMENTO = "Em andamento";
const SELO_RESOLVIDO = "✓ Resolvido: o cliente confirmou";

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
