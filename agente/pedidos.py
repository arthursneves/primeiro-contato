"""Pedidos FICTÍCIOS, inventados para os testes. Nenhum foi copiado da base."""
from datetime import date

# "Hoje" é fixo para os testes darem sempre o mesmo resultado.
HOJE = date(2026, 10, 10)

# Note que não existe data de recebimento: os dados da empresa também não têm.
# Por isso o agente precisa perguntar.
PEDIDOS = {
    "PED-1001": {
        "produto": "Creme de Mãos Jardim 50g", "transportadora": "Transportadora Azul",
        "data_pedido": date(2026, 10, 5), "prazo_entrega": date(2026, 10, 15),
        "status": "em trânsito", "parado": False, "contatos_anteriores": [],
        "ficha": {"vegano": "sim", "tipo de pele": "todos os tipos"},
    },
    "PED-1002": {
        "produto": "Capinha Personalizada Nuvem", "transportadora": "Transportadora Verde",
        "data_pedido": date(2026, 9, 20), "prazo_entrega": date(2026, 10, 2),
        "status": "em trânsito", "parado": False, "contatos_anteriores": [],
        "ficha": {"material": "silicone", "carregamento por indução": "compatível"},
    },
    "PED-1003": {
        "produto": "Perfume Brisa 100ml", "transportadora": "Transportadora Azul",
        "data_pedido": date(2026, 9, 28), "prazo_entrega": date(2026, 10, 8),
        "status": "entregue", "parado": False, "contatos_anteriores": [],
        "ficha": {"fragrância": "cítrica", "vegano": "sim"},
    },
    "PED-1004": {
        "produto": "Garrafa Térmica Lua 500ml", "transportadora": "Transportadora Verde",
        "data_pedido": date(2026, 10, 9), "prazo_entrega": date(2026, 10, 20),
        "status": "aguardando separação", "parado": False, "contatos_anteriores": [],
        "ficha": {"capacidade": "500 ml"},
    },
    "PED-1005": {
        "produto": "Sabonete Líquido Campo 200ml", "transportadora": "Transportadora Azul",
        "data_pedido": date(2026, 9, 15), "prazo_entrega": date(2026, 9, 28),
        "status": "em trânsito", "parado": True, "contatos_anteriores": ["Rastreio"],
        "ficha": {"vegano": "sim"},
    },
    "PED-1006": {
        "produto": "Caneca Térmica Sol 350ml", "transportadora": "Transportadora Verde",
        "data_pedido": date(2026, 9, 24), "prazo_entrega": date(2026, 10, 6),
        "status": "entregue", "parado": False, "contatos_anteriores": ["Avaria ou vazamento"],
        "ficha": {"capacidade": "350 ml"},
    },
}

# Contatos anteriores, também FICTÍCIOS. Cada um guarda o que uma pessoa precisa para não recomeçar do zero.
HISTORICOS = {
    "PED-1005": [{
        "categoria": "Rastreio", "data": date(2026, 10, 2), "canal": "WhatsApp",
        "marcado_como_resolvido": True, "cliente_confirmou": False,
        "ja_informado": {},
        "ja_tentado": "A situação do pedido foi informada ao cliente",
        "falta": "Descobrir por que o pedido está sem atualização",
        "proxima_acao": "Cobrar a transportadora e levar a resposta ao cliente",
    }],
    "PED-1006": [{
        "categoria": "Avaria ou vazamento", "data": date(2026, 10, 5), "canal": "WhatsApp",
        "marcado_como_resolvido": True, "cliente_confirmou": False,
        "ja_informado": {"data de recebimento": "04/10", "foto do problema": "enviada em 05/10"},
        "ja_tentado": "Um pedido de reenvio foi anotado, mas não há registro de envio",
        "falta": "Confirmar se o reenvio foi aprovado",
        "proxima_acao": "Conferir a foto já enviada, decidir o reenvio e avisar o cliente",
    }],
}


def buscar(numero):
    """Devolve o pedido, ou None se ele não existir."""
    return PEDIDOS.get(str(numero).strip().upper())


def historico(numero):
    """Os contatos anteriores sobre o pedido. Lista vazia se não houver nenhum."""
    return HISTORICOS.get(str(numero).strip().upper(), [])


def resumo(numero, pedido):
    """Só o que o modelo pode ver. Não há nome, endereço nem outro dado pessoal."""
    return {
        "encontrado": True,
        "numero_pedido": numero,
        "produto": pedido["produto"],
        "status": pedido["status"],
        "transportadora": pedido["transportadora"],
        "data_pedido": pedido["data_pedido"].strftime("%d/%m/%Y"),
        "prazo_entrega": pedido["prazo_entrega"].strftime("%d/%m/%Y"),
        # A conta do prazo é feita aqui, no código, e não pelo modelo.
        "prazo_venceu": pedido["status"] != "entregue" and HOJE > pedido["prazo_entrega"],
        "sem_atualizacao": pedido["parado"],
        "ficha_do_produto": pedido["ficha"],
        "data_recebimento": "não informada no sistema",
    }
