# -*- coding: utf-8 -*-
"""
Banco Relacional — MeuBarbeiro.com
Agenda Conectada em Tempo Real + Login por CPF + Pré-Agendamento Inteligente por Frequência
"""
import os
import sqlite3
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "meubarbeiro.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS barbeiros (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    apelido TEXT NOT NULL,
    foto TEXT NOT NULL,
    anos_experiencia INTEGER NOT NULL,
    nota_media REAL DEFAULT 4.9,
    total_avaliacoes INTEGER DEFAULT 120,
    resumo_experiencia TEXT NOT NULL,
    estilos_corte TEXT NOT NULL,          -- Separado por '|'
    dias_atendimento TEXT NOT NULL,       -- Ex: '1,2,3,4,5,6' (0=Dom..6=Sab)
    horario_inicio TEXT DEFAULT '09:00',
    horario_fim TEXT DEFAULT '20:00',
    cor_destaque TEXT DEFAULT '#c26d2d',
    ativo INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS servicos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    descricao TEXT NOT NULL,
    duracao_min INTEGER NOT NULL,
    preco REAL NOT NULL,
    icone TEXT DEFAULT 'fa-scissors'
);

CREATE TABLE IF NOT EXISTS clientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    cpf TEXT NOT NULL UNIQUE,             -- Armazenado apenas dígitos (11 chars)
    cpf_formatado TEXT NOT NULL,
    email TEXT NOT NULL,
    celular TEXT NOT NULL,
    barbeiro_preferido_id INTEGER,
    servico_preferido_id INTEGER DEFAULT 3,
    frequencia_dias INTEGER DEFAULT 15,   -- 0=Manual, 7=Semanal, 15=Quinzenal, 21=3 Semanas, 30=Mensal
    dia_semana_preferido INTEGER DEFAULT 5, -- 0=Seg..6=Dom (Python weekday: 4=Sex, 5=Sab)
    horario_preferido TEXT DEFAULT '18:00',
    auto_pre_agendar INTEGER DEFAULT 1,
    criado_em TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(barbeiro_preferido_id) REFERENCES barbeiros(id),
    FOREIGN KEY(servico_preferido_id) REFERENCES servicos(id)
);

CREATE TABLE IF NOT EXISTS agendamentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    cliente_id INTEGER NOT NULL,
    barbeiro_id INTEGER NOT NULL,
    servico_id INTEGER NOT NULL,
    data_agenda TEXT NOT NULL,            -- YYYY-MM-DD
    hora_agenda TEXT NOT NULL,            -- HH:MM
    valor REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'CONFIRMADO', -- CONFIRMADO | PRE_AGENDADO | CONCLUIDO | CANCELADO
    origem TEXT NOT NULL DEFAULT 'CLIENTE_APP', -- CLIENTE_APP | AUTO_FREQUENCIA | BARBEIRO
    observacoes TEXT,
    criado_em TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(cliente_id) REFERENCES clientes(id),
    FOREIGN KEY(barbeiro_id) REFERENCES barbeiros(id),
    FOREIGN KEY(servico_id) REFERENCES servicos(id)
);

CREATE TABLE IF NOT EXISTS bloqueios_agenda (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    barbeiro_id INTEGER NOT NULL,
    data_bloqueio TEXT NOT NULL,          -- YYYY-MM-DD
    hora_bloqueio TEXT NOT NULL,          -- HH:MM ou 'DIA_TODO'
    motivo TEXT DEFAULT 'Intervalo / Almoço',
    FOREIGN KEY(barbeiro_id) REFERENCES barbeiros(id)
);
"""


def init_db(reset=False):
    if reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.executescript(SCHEMA_SQL)

    if c.execute("SELECT COUNT(*) FROM barbeiros").fetchone()[0] > 0:
        conn.commit()
        conn.close()
        return

    # 1. Os 5 Barbeiros com retratos editoriais exclusivos
    barbeiros = [
        (
            "Lucas Andrade", "Lucas", "/static/img/barbeiro_1.jpg", 9, 4.9, 318,
            "Especialista em degradês ultra-limpos e transições suaves. Formado em barbearia moderna em São Paulo, conhecido pela precisão na navalha e pontualidade.",
            "Low Fade|Mid Fade Navalhado|Corte Americano|Barba Alinhada",
            "0,1,2,3,4,5", "09:00", "20:00", "#c26d2d"
        ),
        (
            "Rafael Moura", "Rafa", "/static/img/barbeiro_2.jpg", 12, 5.0, 412,
            "Mestre em barboterapia com toalha quente, óleos essenciais e visagismo masculino. Transforma o cuidado com a barba em um ritual relaxante e impecável.",
            "Barboterapia Toalha Quente|Visagismo|Barba Lenhador|Corte Clássico",
            "0,1,2,3,4,5", "10:00", "20:00", "#92400e"
        ),
        (
            "Diego Santana", "Diego", "/static/img/barbeiro_3.jpg", 8, 4.9, 265,
            "Referência em corte executivo na tesoura, acabamento geométrico e cabelos crespos ou ondulados. Atendimento leve, consultivo e sob medida.",
            "Tesoura & Social|Taper Fade|Nudred / Crespo|Pompadour Moderno",
            "0,1,2,3,4,5", "09:00", "19:00", "#15803d"
        ),
        (
            "Camila Duarte", "Camila", "/static/img/barbeiro_4.jpg", 7, 5.0, 294,
            "Especialista em texturização, cortes desconectados, cabelo cacheado masculino e desenho de barba com acabamento natural. Olhar estético diferenciado.",
            "Texturizado & Cacheado|Freestyle Discreto|Corte na Tesoura|Barba Desenhada",
            "1,2,3,4,5", "09:00", "19:00", "#9d174d"
        ),
        (
            "Henrique Tavares", "Henrique", "/static/img/barbeiro_5.jpg", 14, 4.8, 520,
            "Mais de 14 anos de tesoura e navalha tradicional. Preferido para cortes clássicos, executivos, barbas tradicionais e atendimento Pai & Filho.",
            "Old School Navalha|Social Clássico|Pai & Filho|Barba Tradicional",
            "0,1,2,3,4,5", "08:30", "18:30", "#1e3a8a"
        ),
    ]
    c.executemany("""
        INSERT INTO barbeiros (
            nome, apelido, foto, anos_experiencia, nota_media, total_avaliacoes,
            resumo_experiencia, estilos_corte, dias_atendimento, horario_inicio, horario_fim, cor_destaque
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, barbeiros)

    # 2. Serviços
    servicos = [
        ("Corte de Cabelo", "Lavagem relaxante, corte personalizado (máquina ou tesoura) e finalização.", 40, 55.00, "fa-scissors"),
        ("Barba & Toalha Quente", "Alinhamento na navalha, toalha quente com eucalipto e balm hidratante.", 30, 45.00, "fa-spa"),
        ("Combo Corte + Barba", "Experiência completa: corte sob medida + barboterapia completa.", 60, 90.00, "fa-crown"),
        ("Acabamento (Pezinho)", "Contorno na navalha de nuca, costeletas e acabamento da barba.", 20, 28.00, "fa-wand-magic-sparkles"),
        ("Corte + Sobrancelha", "Corte completo com alinhamento natural da sobrancelha na navalha.", 45, 65.00, "fa-face-smile"),
    ]
    c.executemany("INSERT INTO servicos (nome, descricao, duracao_min, preco, icone) VALUES (?, ?, ?, ?, ?)", servicos)

    # 3. Clientes Demo (para teste instantâneo de login por CPF!)
    clientes = [
        ("Antonio Carlos de Mello", "12345678900", "123.456.789-00", "antonio.mello@email.com", "(11) 99812-3400", 1, 3, 15, 4, "18:00", 1),
        ("Bruno Henrique Costa", "22233344455", "222.333.444-55", "bruno.costa@email.com", "(11) 98765-1122", 2, 2, 7, 5, "11:00", 1),
        ("Gabriel Oliveira", "33344455566", "333.444.555-66", "gabriel.oli@email.com", "(11) 97441-8890", 3, 1, 30, 3, "16:00", 1),
    ]
    c.executemany("""
        INSERT INTO clientes (
            nome, cpf, cpf_formatado, email, celular, barbeiro_preferido_id,
            servico_preferido_id, frequencia_dias, dia_semana_preferido, horario_preferido, auto_pre_agendar
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, clientes)

    hoje = datetime.now().date()
    d0 = hoje.strftime("%Y-%m-%d")
    d1 = (hoje + timedelta(days=1)).strftime("%Y-%m-%d")
    d2 = (hoje + timedelta(days=2)).strftime("%Y-%m-%d")
    d_prev = (hoje - timedelta(days=14)).strftime("%Y-%m-%d")
    d_auto = (hoje + timedelta(days=15)).strftime("%Y-%m-%d")

    # 4. Agendamentos conectados (inclui histórico, confirmados hoje/amanhã e 1 pré-agendamento automático!)
    agendamentos = [
        ("MB-2026-001", 1, 1, 3, d_prev, "18:00", 90.00, "CONCLUIDO", "CLIENTE_APP", "Low fade + barba alinhada"),
        ("MB-2026-002", 1, 1, 3, d1, "18:00", 90.00, "CONFIRMADO", "CLIENTE_APP", "Combo mensal com Lucas"),
        ("MB-2026-003", 1, 1, 3, d_auto, "18:00", 90.00, "PRE_AGENDADO", "AUTO_FREQUENCIA", "Pré-agendamento automático (Frequência a cada 15 dias)"),
        ("MB-2026-004", 2, 2, 2, d0, "14:00", 45.00, "CONFIRMADO", "CLIENTE_APP", "Toalha quente com Rafa"),
        ("MB-2026-005", 3, 3, 1, d0, "15:00", 55.00, "CONFIRMADO", "CLIENTE_APP", "Corte social na tesoura"),
        ("MB-2026-006", 2, 1, 1, d0, "11:00", 55.00, "CONFIRMADO", "CLIENTE_APP", "Degradê navalhado"),
        ("MB-2026-007", 3, 4, 5, d2, "16:00", 65.00, "CONFIRMADO", "CLIENTE_APP", "Texturizado com Camila"),
    ]
    c.executemany("""
        INSERT INTO agendamentos (
            codigo, cliente_id, barbeiro_id, servico_id, data_agenda, hora_agenda, valor, status, origem, observacoes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, agendamentos)

    # 5. Bloqueios de almoço conectados
    bloqueios = [
        (1, d0, "13:00", "Horário de Almoço"),
        (2, d0, "13:00", "Horário de Almoço"),
        (3, d1, "12:00", "Horário de Almoço"),
    ]
    c.executemany("INSERT INTO bloqueios_agenda (barbeiro_id, data_bloqueio, hora_bloqueio, motivo) VALUES (?, ?, ?, ?)", bloqueios)

    conn.commit()
    conn.close()
    print(f"[OK] Banco MeuBarbeiro.com criado em: {DB_PATH}")


if __name__ == "__main__":
    init_db(reset=False)
