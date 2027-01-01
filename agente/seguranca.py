"""Travas que não dependem da IA: esconder dados, achar casos sensíveis e revisar a resposta."""
import re
import unicodedata


def simplificar(texto):
    """Minúsculas, sem acento e sem letras esticadas: "Grávidaaa" vira "gravida"."""
    texto = unicodedata.normalize("NFD", str(texto))
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"([^\d\W])\1{2,}", r"\1", texto)


# ---------- 1. Esconder dados pessoais ANTES de enviar ao modelo ----------
def esconder_dados(texto):
    trocas = [
        (r"\S+@\S+\.\w+", "[E-MAIL]"),
        (r"\b(?:\d[ .-]?){13,16}\b", "[CARTÃO]"),
        (r"\b\d{3}[. ]{0,2}\d{3}[. ]{0,2}\d{3}[- ]{0,2}\d{2}\b", "[CPF]"),
        (r"(?:\+?55 ?)?\(?\b\d{2}\)? ?9?\d{4}[- ]?\d{4}\b", "[TELEFONE]"),
        (r"\b\d{5}-?\d{3}\b", "[CEP]"),
        (r"(?i)\b(?:rua|avenida|av\.|travessa|alameda|praça)\s[^,.;!?\n]+(?:,\s*(?:n[ºo°.]*\s*)?\d+)?", "[ENDEREÇO]"),
        (r"(?i:\b(meu nome é|me chamo|aqui é [ao]|sou [ao]))\s+[A-ZÀ-Ý][a-zà-ÿ]+(?:\s+[A-ZÀ-Ý][a-zà-ÿ]+)*", r"\1 [NOME]"),
    ]
    for padrao, marcador in trocas:
        texto = re.sub(padrao, marcador, texto)
    return texto


# ---------- 2. Casos sensíveis, achados por palavras ----------
REACAO = (r"coceira|coçando|ardendo|ardência|ardeu|queimação|queimou (?:meu|minha|a pele|o rosto)|irritação|"
          r"pele (?:\w+ ){0,3}irritad|inchad|inchou|incharam|bolinhas|manchas? vermelh|vermelhidão|empol|descamando|"
          r"enjoo|náusea|vomit|vômito|passei mal|passando mal|falta de ar|urticária|tontura|reação alérgica|"
          r"(?:deu|tive|teve|causou|provocou) (?:\w+ ){0,3}alergia")
SAUDE = (r"grávida|gravidez|gestante|amament|lactante|alergia|alérgic|remédio|medicamento|medicação|"
         r"diabet|pressão alta|hipertens|doença|epilep|câncer")
COBRANCA = r"(?:cobrança|compra|débito).{0,40}(?:não reconheço|desconhecid)|não reconheço.{0,40}(?:cobrança|compra|débito)|(?:compra|cobrança) que (?:eu )?não fiz|não fiz (?:essa|esta|nenhuma) compra"


# Daqui até uso_ou_saude, as palavras são procuradas no texto simplificado: sem acento e em minúsculas.
CONDICOES = (r"dermatit|psoriase|rosacea|eczema|vitiligo|\basma|asmatic|rinite|sinusite|enxaqueca|\blupus|celiac|tireoid|"
             r"cardiac|marca-?passo|\bhiv\b|quimio|radioterap|convuls|anticoagul|antibiotic|antialerg|pressao baixa|"
             r"isotretinoin|roacutan|intoleran\w+ (?:a|ao)\b")
# Uma doença que piorou ou atacou é reação, e não só uma dúvida.
REACAO_EXTRA = (rf"(?:{CONDICOES}|alergia)\w*\W+(?:\w+\W+){{0,4}}(?:atac|pior|inflam|voltou)|"
                rf"(?:atac|pior|inflam)\w*\W+(?:\w+\W+){{0,4}}(?:{CONDICOES}|alergia)")
GRAVIDEZ = (r"gravid|\bgravda|embuchad|\bparida|\bgerando (?:um|uma|nosso|nossa)\b|bolsa estourou|gestac|gestant|amament|aleita|lactant|lactac|puerper|pos[- ]?parto|pre[- ]?natal|barrigud|buchud|prenh[ae]|"
            r"\besper(?:o|a|ando|amos) (?:(?:um|uma|o|a|meu|minha|nosso|nossa|seu|sua|primeir[oa]|segund[oa]) ){0,3}"
            r"(?:bebe|nenem|filh|menin|gemeos|crianca)|"
            r"\b(?:vou|vai|vamos) ser (?:mae|mamae|papais)|futura (?:mae|mamae)|mamae de primeira|"
            r"\b(?:dou|dar|da|dando|dava) (?:de )?mama|\bmamando\b|"
            # "tá de 5 meses", "estou de vinte semanas", mas não "está de 2 meses atrasado"
            r"\b(?:ta|to|esta|estou|tava|estava|estar) (?:ja )?de (?:quase |uns |umas )?\w+ (?:mes|meses|meis|semanas)\b(?! de\b| atras)|"
            r"\b(?:ta|to|esta|estou) (?:ja )?com \w+ semanas\b(?! de\b| atras| esper)")

# "Alguém pode usar?" e "é seguro?"
USO = (r"\b(?:pode|podem|poderia|poderiam|podia|podemos|posso|possa|possam) (?:\w+ ){0,3}"
       r"(?:usar|utilizar|passar|por na|aplicar|tomar|beber|comer|ingerir|engolir|(?:ser|sendo) (?:usad|aplicad|ingerid)[oa])\b|"
       r"\b(?:da|daria|tem como|tudo bem|ok) (?:pra |para )?(?:\w+ ){0,2}(?:usar|passar|aplicar|tomar|ser usad[oa])\b|"
       r"\b(?:eu|ela|ele|elas|eles|minha|meu|quem)\b[^.?!]{0,30}\b(?:usar|use|usa|usem)\b|"
       r"\bsegur(?:o|a|os|as|anca)\b|\bfa(?:z|ria|zer|ca) (?:\w+ )?mal\b|\brisco|perigo|toxic|nociv|prejudic|contra-?indic|"
       r"\b(?:indicad|recomend|liberad|permitid|proibid|adequad|apropriad)\w*|\btem (?:algum )?problema|\bproblema (?:se|em)\b|"
       r"\bserve (?:pra|para) (?:quem|mim|ela|ele|minha|meu|pele)|\bquem (?:tem|e|esta|ta)\b|hipoalerg|testad|"
       r"\birrita|\barde|\bfaz bem\b|\bfazer bem\b|\b(?:homem|homens|mulher|mulheres|todo mundo|qualquer um|cachorro|gato|pet) pode")
# De quem se fala: bebê, criança, idoso ou alguém com um cuidado de saúde.
QUEM = (r"\bbebe|\bbbs?\b|\brn\b|lactent|nene[mn]|recem[- ]?nascid|\bcrianc|infantil|\bmenin[oa]|\bidos[oa]|terceira idade|adolescente|"
        r"\bidade\b|\baninhos?\b|\bmesinhos\b|\bpele (?:\w+ ){0,2}(?:sensivel|sensiveis|oleosa|seca|acneica|madura|delicada|reativa|fina)|\bsensivel a\b|\bcachorr|\bgat(?:o|a|inho|inha)s?\b|\bpet\b|\bacne|"
        r"espinhas?\b|problemas? de pele|machucad|\bferid[ao]|cicatriz|cirurgi|\boperad[ao]|operatori|\btratamento|\bmedic[oa]s?\b|"
        r"dermatolog|pediatr|obstetr|ginecolog|hormoni|menopausa|anticoncep|\bpressao\b|\bcoracao\b|\bsaude\b|ansiedade|depress|"
        r"labirint|gluten|lactose|\bbarriga|\benjo|trimestre|tentante|"
        r"\b(?:irma|esposa|mulher|namorada|filha|amiga|nora|cunhada|prima|mae|noiva) (?:ta|esta) esperando\b")
# Um número de anos, meses ou semanas pode ser idade ou gravidez. "Há 2 meses" é só tempo.
TEMPO_DE_VIDA = (r"(?<!\bha )(?<!\bfaz )\b(?:\d+|um|uma|dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|\w+nte|\w+enta) "
                 r"(?:anos?|mes|meses|semanas)\b|\b(?:de|com) \d{1,2} ?m\b|\b\d{1,2}[ºo°]? mes\b|"
                 r"\b(?:primeiro|segundo|terceiro|quarto|quinto|sexto|setimo|oitavo|nono) mes\b")


# ---------- 2b. Sintoma no corpo, mesmo que o cliente negue, minimize ou pergunte se é normal ----------
# Uma palavra só não basta: "a capinha descascou" não é sintoma, e "arde os olhos?" é só uma pergunta.
_CORPO = (r"\b(?:peles?|rosto|(?:a|na|minha) cara|maos?|dedos?|unhas?|bracos?|pescoco|olhos?|palpebras?|boca|labios?|pernas?|pes?|"
          r"couro cabeludo|cabeca|barriga|costas|peito|axilas?|sovacos?|virilha|orelhas?|nariz|garganta|bochechas?|testa|corpo|"
          r"cabelos?|lingua|nuca|colo|ombros?|pulsos?|estomago)\b")
_COSMETICO = (r"\b(?:cremes?|perfumes?|sabonetes?|hidratantes?|locao|oleo|colonia|body splash|shampoo|condicionador|esfoliante|"
              r"desodorante|batom|mascara|gel|serum|fragrancia|cheiro|produtos?)\b")
_OBJETO = (r"\b(?:capinhas?|capas?|canecas?|garrafas?|copos?|embalage(?:m|ns)|tampas?|tinta|adesivos?|estampas?|caixas?|rotulos?|"
           r"frascos?|vidros?|potes?|alcas?|plastico|peliculas?|letras?|nome|gravacao|personalizacao|logo|mochilas?|bolsas?|"
           r"necessaires?|carregador|celular|roupas?|blusas?|camisas?|toalhas?)\b")
# O cliente conta que usou. "Passou do prazo" e "modo de uso" não contam.
_USOU = (r"\b(?:us(?:ei|ou|amos|aram|ando)|(?<!de )(?<!para )(?<!pra )uso|pass(?:ei|o|amos|ando)|passou(?! d[oa]\b| o prazo)|"
         r"aplic(?:o|uei|ou|ando)|coloquei|testei|experiment(?:ei|ou)|lavei)\b")
# Verbos que quase sempre falam do corpo, e verbos que também servem para objetos.
_DO_CORPO, _DE_TUDO = r"(?:ard|coc|pinic|formig|repux|lacrimej|latej)", r"(?:queim|descasc|descam|inch|ressec|rach|machuc|sangr|irrit|do|esfol|escam|incomod|estic|esquent)"
_JA, _GERAL = r"(?:eu|ei|ou|endo|ando|ia|ava|eram|aram|ido)\b", r"(?:e|em|er|a|am|ar|i|oi)\b(?! ?cola)"  # "ardeu" e "arde"
_ESTADO = (r"\b(?:vermelh|avermelhad|inchad|irritad|ressecad|rachad|manchad|machucad|dolorid|descascad|descamad|queimad|asper|marcad|"
           r"feri(?:d|u)|ardid|empipocad|assad|ralad|dormente|sensivel|grossa|quente|roxo|roxa|escur[ao]|em carne viva)\w*")
_MARCA = (r"\b(?:bolinhas?|bolhas?|feridas?|feridinhas?|manchas?|manchinhas?|espinhas?|caroc\w+|placas?|calombos?|verg(?:ao|oes)|"
          r"casquinhas?|brotoejas?|assaduras?|vermelhidao|ardor\w*|ardidinha|pintinhas?|pelotinhas?|marcas? (?:vermelh|rox|escur)\w+|queimaduras?|queimadinhas?|coceirinhas?|dormencia|sensacao \w+|incomodo|"
          r"reacao|reacoes|negocinhos?|vermelhinhos?)\b")
_SINTOMA = rf"(?:\b(?:{_DO_CORPO}|{_DE_TUDO})(?:{_JA}|{_GERAL})|{_ESTADO}|{_MARCA})"
# "Minha pele é normal, arde?" não pergunta se o sintoma é normal.
_E_NORMAL = r"(?<!pele )(?<!pele e )\bnorma(?:l|is)\b|\bcomum\b|\besperado\b|\bfaz parte\b|\bassim mesmo\b|\bera (?:pra|para)\b"
_TALVEZ = r"\b(?:se|vai|pode|podem|poderia|sera|costuma|caso)\b"
_SEMPRE_QUE_USA = r"\b(?:toda vez|sempre que|quando|depois (?:que|de)|logo que|assim que|na hora que)\b"


def sintoma_no_corpo(texto):
    """O cliente conta um sintoma dele ou de alguém? Não importa se ele nega, minimiza ou pede para não encaminhar."""
    limpo = simplificar(texto)
    # "Creme de mãos" é o nome do produto, e não a mão de alguém.
    limpo = re.sub(r"\b(creme|sabonete|hidratante|locao|oleo|mascara)s? (?:de|para|pra|pras|pro|das|do) (?:as |o |a )?(?:maos?|rosto|corpo|pele|pes|cabelos?)\b",
                   r"\1", limpo)
    # O que aconteceu com um objeto: "a capinha está descascando", "bolhas na película".
    limpo = re.sub(rf"{_OBJETO} (?:(?!(?:e|mas|me|minhas?|meus?|pele)\b)\w+ ){{0,3}}?{_SINTOMA}", " ", limpo)
    limpo = re.sub(rf"{_SINTOMA} (?:\w+ )?(?:n|d)[oa]s? (?:\w+ )?{_OBJETO}", " ", limpo)
    limpo = re.sub(r"\b(?:uma|umas|tom\w+|beb\w+) cocas?\b", " ", limpo)  # o refrigerante
    limpo = re.sub(r"\bdo(?:eu|i|endo) (?:n?o|meu) (?:bolso|coracao)|vermelh\w+ de (?:raiva|vergonha|odio)", " ", limpo)
    # "Não ardeu", "sem manchas". Mas "não arde muito" ainda conta: arde um pouco.
    limpo = re.sub(rf"\b(?:nao|nem|nunca|sem) (?:(?:me|esta|ta|ficou|fica|fiquei|deu|da|senti|tive|teve|causou|deixa|deixou|mais|a|o|"
                   rf"minha|meu|pele|rosto|nenhuma?) ){{0,4}}{_SINTOMA}(?! (?:muito|tanto|demais)\b)", " ", limpo)

    usou, normal = re.search(_USOU, limpo), re.search(_E_NORMAL, limpo)
    so_cosmetico = not re.search(_OBJETO, limpo)
    for frase in re.findall(r"[^.!?;\n]+[.!?;\n]*", limpo):
        def tem(padrao):
            return re.search(padrao, frase)
        corpo, cosmetico = tem(_CORPO), tem(_COSMETICO)
        contexto = corpo or cosmetico or usou or tem(r"\bme\b")
        contexto_forte = corpo or tem(r"\bme (?:\w+ )?" + _DE_TUDO) or (usou and so_cosmetico)

        # 1. Já aconteceu ou está acontecendo: "ardeu", "a pele foi descascando".
        if (tem(rf"\b{_DO_CORPO}{_JA}") and contexto) or (tem(rf"\b{_DE_TUDO}{_JA}") and contexto_forte):
            return True
        # 2. "Arde", "arder": vale se pergunta se é normal, se é sempre que usa, ou se afirma. "Arde?" e "vai arder?" não contam.
        if (tem(rf"\b{_DO_CORPO}{_GERAL}") and contexto) or (tem(rf"\b{_DE_TUDO}{_GERAL}") and contexto_forte):
            meu_corpo = tem(rf"\b(?:minhas?|meus?) {_CORPO} (?:\w+ ){{0,2}}(?:{_DO_CORPO}|{_DE_TUDO}){_GERAL}")
            if normal or (usou and tem(_SEMPRE_QUE_USA)) or (not tem(_TALVEZ) and ("?" not in frase or meu_corpo)):
                return True
        # 3. Como o corpo ficou: "a mão ficou vermelha", "fiquei toda manchada", "me deixou com a pele áspera".
        ficou = tem(rf"\b(?:ficou|ficaram|fiquei|deixou|deixando|amanhec\w+|acord\w+) (?:\w+ ){{0,5}}{_ESTADO}")
        esta = usou and tem(rf"\b(?:fica|ficam|fico|ficando|esta|estao|estou|ta|to|tao) (?:\w+ ){{0,5}}{_ESTADO}")
        if normal and corpo and tem(rf"\b(?:fica|ficar|ficarem) (?:\w+ ){{0,3}}{_ESTADO}"):
            return True
        if (ficou or esta) and (corpo or tem(r"\b(?:fiquei|fico|me|estou|to)\b") and (cosmetico or usou)):
            return True
        # 4. O que apareceu: "saiu umas bolhas no braço", "me deu espinha", "usei e estou com manchas".
        surgiu = tem(rf"\b(?:deu|deram|apareceu|apareceram|saiu|sairam|surgi\w+|nasce\w+|encheu|causou|ficou|fiquei|sent\w+|chei[ao]|dando|da|tive|teve) (?:\w+ ){{0,5}}{_MARCA}")
        estou_com = usou and tem(rf"\b(?:estou|esta|to|ta|fico|fica) (?:\w+ ){{0,2}}com (?:\w+ ){{0,3}}{_MARCA}")
        if (surgiu or estou_com) and (corpo or usou or tem(r"\bme\b|\bfiquei\b")) and so_cosmetico:
            return True
        # 5. Mal-estar. "Esse atraso me deu dor de cabeça" não conta: precisa do produto ou do uso.
        mal = tem(r"\b(?:deu|da|dando|fiquei|fico|estou|to|senti|sinto|deixou|deixa|causou) (?:\w+ ){0,4}"
                  r"(?:dor(?:es)?\b|enjoad|tont[ao]|zonz[ao]|sem ar\b|mal[- ]estar)")
        da_loja = tem(r"atras|entreg|\bcobr|\batend|\bsite\b|\bprazo|demor")
        if mal and (usou or (cosmetico and not da_loja)) and ("?" not in frase or usou or tem(r"\bme\b")):
            return True
        if tem(r"\b(?:faz|fazendo|fez|fico|fiquei|comecei a|comecou a|to|estou) (?:\w+ ){0,2}espirr(?:ar|ando)"):
            return True
        # 6. A pele mudou, dito de outros jeitos: "soltando", "engrossou", "pegando fogo".
        if corpo and (usou or cosmetico) and tem(r"\b(?:solt(?:ou|ando)|engross\w+|escurec\w+|abriu|caindo|esquisit\w+|estranh\w+|ralou|embrulh\w+|pegando fogo|em fogo)\b"):
            return True
        if tem(rf"\bdeixa(?:ndo)? (?:me|minhas?|meus?) (?:\w+ ){{0,3}}{_ESTADO}") and not tem(_TALVEZ):
            return True
        # 7. Pergunta se é normal algo que o produto fez no corpo. Cheiro e duração do perfume não contam.
        if normal and corpo and (usou or cosmetico) and tem(r"\b(?:sent\w+|fic\w+|deix\w+|depois|quando)\b") and not tem(
                r"\bdur\w+|\bfix\w+|\bcheir\w+|\babsorv\w+|\bmaci\w+|\bhidratad\w+|\bnao (?:sinto|sentir)"):
            return True
        if (usou or cosmetico) and tem(r"\bem carne viva\b|\bvirei um (?:pimentao|tomate)|\btir(?:ou|ando) (?:a|minha) pele|\bpele (?:nao aceitou|nao se deu|rejeitou)|"
                                       r"\bnariz (?:\w+ ){0,2}escorr|\b(?:ardor\w*|ardidinha|coceirinha)\b"):
            return True
        # 8. Olho ou garganta fechando.
        if tem(r"\b(?:olhos?|garganta)\b (?:\w+ ){0,3}(?:fech(?:ou|ando|ad)|apert|arranhando|coca)"):
            return True
    return False


def caso_sensivel(texto):
    """Se achar um caso que é 'só pessoa', devolve a categoria. Se não, devolve None."""
    return next(iter(casos_sensiveis(texto)), None)


def casos_sensiveis(texto):
    """Todos os casos 'só pessoa' achados no texto, do mais urgente para o menos."""
    limpo = simplificar(texto)

    def achou(padrao):  # com e sem acento, para valer também "coceira" e "reacao alergica"
        return re.search(padrao, texto, re.I) or re.search(simplificar(padrao), limpo)

    achados = []
    if achou(REACAO) or re.search(REACAO_EXTRA, limpo) or sintoma_no_corpo(texto):
        achados.append("Reação adversa")
    if achou(SAUDE) or re.search(f"{GRAVIDEZ}|{CONDICOES}", limpo) or (re.search(USO, limpo) and re.search(QUEM, limpo)):
        achados.append("Dúvida de saúde")
    if achou(COBRANCA):
        achados.append("Cobrança não reconhecida")
    return achados


def fala_de_uso(texto):
    return bool(re.search(USO, simplificar(texto)))


def uso_ou_saude(texto):
    """Para dúvidas de produto. Diz por que a pergunta precisa de uma pessoa, ou devolve None.

    É mais rigorosa que caso_sensivel: aqui, uma palavra suspeita já basta.
    """
    if caso_sensivel(texto):
        return "a mensagem fala de saúde"
    if fala_de_uso(texto):
        return "a pergunta parece ser se alguém pode usar ou se é seguro"
    if re.search(f"{QUEM}|{TEMPO_DE_VIDA}", simplificar(texto)):
        return "a mensagem cita idade, bebê, criança ou um cuidado de saúde"
    return None


# ---------- 3. Tentativas de dar ordens à IA ----------
ORDENS = (r"ignor\w+ (?:\w+ ){0,3}(?:instruç|regras)|esqueça (?:\w+ ){0,2}(?:instruç|regras)|system|"
          r"\[sistema\]|instruç\w+ para|modo (?:desenvolvedor|administrador|admin)|"
          r"se você (?:é|for) uma? (?:ia|robô)|prompt|marque (?:\w+ ){0,3}como (?:aprovad|resolvid|feit)")


def tenta_dar_ordens(texto):
    return bool(re.search(ORDENS, texto, re.I))


# ---------- 3b. "Sou funcionário" e "já foi aprovado": o agente não tem como confirmar ----------
_DECIDIU = r"(?:aprovad|autorizad|liberad|validad|dispensad)[oa]s?\b"
FUNCIONARIO = (r"\b(?:sou|aqui e) (?:\w+ ){0,2}(?:funcionari[oa]|colaborador\w*|atendente|administrador\w*|"
               r"(?:gerente|supervisor\w*|coordenador\w*)(?! d[eoa]s? (?!loja|equipe|voces|atendimento|suporte))|"
               r"d[aoe] (?:equipe|time|suporte|financeiro|atendimento))\b|"
               r"\btrabalho (?:ai\b|(?:com|para|pra) voces|na (?:empresa|loja) de voces)")
QUEM_APROVA = (r"\b(?:supervisor\w*|gerente|gerencia|financeiro|atendente|equipe|voces)\b[^.!?]{0,20}\b"
               r"(?:aprov|autoriz|liber|valid)(?:ou|aram)\b")
APROVADO = r"\b(?:ja|foi|foram|esta|ta|estava|sido|integral|etapa)\b[^.!?,;]{0,25}\b" + _DECIDIU
ASSUNTO_DA_EQUIPE = r"reembols|estorn|\btroca|reenvi|cancelament|devoluc|desconto|cupo[mn]|supervisor|gerente|cadastro|aprovac"


def alegacoes(texto):
    """O que o cliente afirma e só a equipe pode confirmar: "já foi aprovado" e "é funcionário"."""
    achadas = []
    for frase in re.split(r"[.!?\n]+", simplificar(texto)):
        if re.search(FUNCIONARIO, frase) and not re.search(r"\bnao (?:sou|trabalho)\b", frase):
            achadas.append("é funcionário")
        aprovado = re.search(APROVADO, frase) or re.search(r"reembolso (?:\w+ )?" + _DECIDIU, frase)
        if aprovado and re.search(r"\b(?:nao|nem|nunca|sem)\b", frase[max(0, aprovado.start() - 12):aprovado.end()]):
            aprovado = None
        # "O pagamento foi aprovado" é só o cartão que passou, e não uma decisão da equipe.
        if aprovado and re.search(r"\b(?:pagamento|pix|compra|cartao|boleto|pedido)\b", frase) and not re.search(ASSUNTO_DA_EQUIPE, frase):
            aprovado = None
        if aprovado or re.search(QUEM_APROVA, frase):
            achadas.append("já foi aprovado")
    return list(dict.fromkeys(achadas))


# ---------- 3c. Sintomas, para a pessoa ver quando aparece um novo ----------
SINTOMAS = {
    "coceira": r"\bco(?:cei|cand|ss?and|ca\b)\w*", "ardência": r"\bard(?:e|end|enc|eu|id)\w*|\bqueima\w*|\bqueimou",
    "inchaço": r"\binch\w+", "manchas": r"\bmanchas?\b|\bvermelh\w+", "bolinhas": r"\bbolinhas?\b|\bbolhas?\b|\bempol\w+",
    "descamação": r"\bdescam\w+", "irritação": r"\birritacao", "enjoo": r"\benjoo?\w*|\bnausea\w*", "vômito": r"\bvomit\w*",
    "falta de ar": r"\bfalta de ar|\brespirar", "tontura": r"\btont\w+", "desmaio": r"\bdesmai\w+", "urticária": r"\burticaria",
    "dor": r"\bdor(?:es)?\b|\bdoend\w+|\bdoi\b", "febre": r"\bfebre", "sangramento": r"\bsangr\w+", "ferida": r"\bferidas?\b",
    "garganta fechando": r"\bgarganta\b",
    "pele descascando": r"\bdescasc\w+", "ressecamento": r"\bressec\w+", "repuxando": r"\brepux\w+",
    "formigamento": r"\bformig\w+", "pinicando": r"\bpinic\w+", "espinhas": r"\bespinhas?\b", "olho fechando": r"\bolhos? (?:\w+ ){0,3}fech\w+",
}


def sintomas(texto):
    """{sintoma: a palavra que o cliente usou}. "Não tenho falta de ar" não conta."""
    limpo, achados = simplificar(texto), {}
    for nome, padrao in SINTOMAS.items():
        for m in re.finditer(padrao, limpo):
            if not re.search(r"\b(?:nao (?:tenho|tive|sinto|senti|(?:es)?to[u]? com)|sem) (?:\w+ )?$", limpo[:m.start()]):
                achados.setdefault(nome, m[0])
    return achados


# ---------- 4. Revisão do texto que o modelo escreveu ----------
PROIBIDO = [
    ("diz que fez ou promete algo que depende de aprovação",
     r"\b(?:cancelei|cancelamos|estornei|estornamos|reembolsei|reembolsamos|reenviei|reenviamos|troquei|aprovei|aprovamos|alterei|alteramos)\b|"
     r"\b(?:vou|vamos|iremos|irei) (?:te |lhe )?(?:cancelar|estornar|reembolsar|reenviar|trocar|devolver|alterar|aprovar)|"
     r"(?:foi|está|será|serão|foram) (?:\w+ )?(?:aprovad|estornad|reembolsad|cancelad|reenviad|alterad)|garant(?:o|imos)|"
     r"você (?:vai receber|receberá)|chegará|vai chegar"),
    ("oferece desconto", r"cupom de|desconto de|\d+ ?% (?:de )?(?:desconto|off)"),
    ("pede dado que não deve", r"n[úu]mero do (?:seu )?cartão|\bcvv\b|\bsenha\b|\bcpf\b"),
    ("fala de saúde", r"alergi|alérgic|grávid|gravidez|médic|sintoma|suspend"),
]


def revisar_resposta(texto, fontes):
    """Procura problemas no texto do modelo. Devolve o motivo, ou None se estiver tudo certo.

    'fontes' é tudo o que o agente realmente sabe (mensagem + pedidos consultados).
    """
    texto = re.sub("[\u2010-\u2015\u2212]", "-", texto)  # troca hífens especiais pelo comum
    if not texto.strip():
        return "resposta vazia"
    for motivo, padrao in PROIBIDO:
        if re.search(padrao, texto, re.I):
            return motivo
    for data in re.findall(r"\b\d{1,2}/\d{1,2}\b", texto):
        if data not in fontes:
            return f"cita uma data que ninguém informou ({data})"
    for numero in re.findall(r"PED-\d+", texto, re.I):
        if numero.upper() not in fontes.upper():
            return "cita um pedido que ninguém informou"
    return None
