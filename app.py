# -*- coding: utf-8 -*-
"""
MEUBARBEIRO.COM — Plataforma Moderna e Amigável de Agendamento de Barbearia
Porta: 5850 | Mobile-First PWA + Desktop Editorial
Recursos:
- Perfis visuais dos 5 Barbeiros (foto, experiência, estilos de corte)
- Agenda conectada em tempo real (Cliente <-> Portal do Barbeiro)
- Cadastro de Cliente (Nome, CPF, E-mail, Celular) + Login rápido por CPF
- Motor de Pré-Agendamento Inteligente baseado na Frequência de Corte & Barbeiro Preferido
"""

import os
import re
import sqlite3
from datetime import datetime, timedelta
from flask import (
    Flask, render_template, request, jsonify, redirect,
    url_for, session, flash, send_from_directory
)

from init_db import init_db, DB_PATH

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.secret_key = "meubarbeiro_com_secret_key_2026"

init_db(reset=False)

DIAS_SEMANA_PT = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
DIAS_SEMANA_FULL = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]
MESES_PT = ["", "Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


# ==============================================================================
# HELPERS
# ==============================================================================

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def limpar_cpf(cpf_str):
    return re.sub(r"\D", "", str(cpf_str or ""))


def formatar_cpf(digitos):
    d = limpar_cpf(digitos)
    if len(d) == 11:
        return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
    return digitos


def formatar_data_br(data_str):
    try:
        dt = datetime.strptime(data_str, "%Y-%m-%d")
        return f"{DIAS_SEMANA_PT[dt.weekday()]}, {dt.day:02d}/{MESES_PT[dt.month]}"
    except Exception:
        return data_str


@app.template_filter("moeda")
def moeda_filter(val):
    try:
        return f"{float(val or 0.0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return "0,00"


@app.template_filter("data_br")
def data_br_filter(val):
    return formatar_data_br(val)


def gerar_grade_horarios(inicio="09:00", fim="20:00"):
    h_ini = int(inicio.split(":")[0])
    m_ini = int(inicio.split(":")[1])
    h_fim = int(fim.split(":")[0])
    slots = []
    cur = datetime(2026, 1, 1, h_ini, m_ini)
    end = datetime(2026, 1, 1, h_fim, 0)
    while cur < end:
        slots.append(cur.strftime("%H:%M"))
        cur += timedelta(minutes=60)
    return slots


def obter_slots_barbeiro(conn, barbeiro_id, data_str):
    """Retorna todos os horários do dia para um barbeiro conectados à agenda real."""
    barb = conn.execute("SELECT * FROM barbeiros WHERE id = ?", (barbeiro_id,)).fetchone()
    if not barb:
        return []
    try:
        dt = datetime.strptime(data_str, "%Y-%m-%d")
    except Exception:
        return []

    dias_ok = [int(x) for x in str(barb["dias_atendimento"]).split(",") if x.strip().isdigit()]
    if dt.weekday() not in dias_ok:
        return []

    grade = gerar_grade_horarios(barb["horario_inicio"], barb["horario_fim"])

    ocupados = {
        r["hora_agenda"]: r["status"]
        for r in conn.execute(
            "SELECT hora_agenda, status FROM agendamentos WHERE barbeiro_id = ? AND data_agenda = ? AND status IN ('CONFIRMADO', 'PRE_AGENDADO')",
            (barbeiro_id, data_str)
        ).fetchall()
    }
    bloqueios = {
        r["hora_bloqueio"]: r["motivo"]
        for r in conn.execute(
            "SELECT hora_bloqueio, motivo FROM bloqueios_agenda WHERE barbeiro_id = ? AND data_bloqueio = ?",
            (barbeiro_id, data_str)
        ).fetchall()
    }
    if "DIA_TODO" in bloqueios:
        return [{"hora": h, "disponivel": False, "motivo": bloqueios["DIA_TODO"]} for h in grade]

    res = []
    for h in grade:
        if h in bloqueios:
            res.append({"hora": h, "disponivel": False, "motivo": bloqueios[h]})
        elif h in ocupados:
            res.append({"hora": h, "disponivel": False, "motivo": "Reservado" if ocupados[h] == "CONFIRMADO" else "Pré-agendado"})
        else:
            res.append({"hora": h, "disponivel": True, "motivo": "Livre"})
    return res


def proximo_horario_livre(conn, barbeiro_id):
    hoje = datetime.now().date()
    for offset in range(0, 10):
        d = hoje + timedelta(days=offset)
        dstr = d.strftime("%Y-%m-%d")
        slots = obter_slots_barbeiro(conn, barbeiro_id, dstr)
        livres = [s["hora"] for s in slots if s["disponivel"]]
        if livres:
            label_dia = "Hoje" if offset == 0 else ("Amanhã" if offset == 1 else f"{DIAS_SEMANA_PT[d.weekday()]} {d.day:02d}/{d.month:02d}")
            return f"{label_dia} às {livres[0]}"
    return "Consulte agenda"


def gerar_pre_agendamento_inteligente(conn, cliente_id, data_referencia=None):
    """
    Motor Inteligente de Frequência:
    Calcula o próximo corte baseado na frequência (7/15/21/30 dias) do cliente,
    consulta a agenda REAL do barbeiro preferido e cria um PRÉ-AGENDAMENTO reservado.
    """
    cli = conn.execute("SELECT * FROM clientes WHERE id = ?", (cliente_id,)).fetchone()
    if not cli or not cli["auto_pre_agendar"] or not cli["frequencia_dias"] or not cli["barbeiro_preferido_id"]:
        return None

    freq = int(cli["frequencia_dias"])
    barb_id = int(cli["barbeiro_preferido_id"])
    serv_id = int(cli["servico_preferido_id"] or 3)
    hora_pref = cli["horario_preferido"] or "18:00"

    # Remove pré-agendamentos automáticos antigos não confirmados para evitar duplicidade
    conn.execute(
        "DELETE FROM agendamentos WHERE cliente_id = ? AND status = 'PRE_AGENDADO' AND origem = 'AUTO_FREQUENCIA'",
        (cliente_id,)
    )

    if data_referencia:
        base_dt = datetime.strptime(data_referencia, "%Y-%m-%d").date()
    else:
        ult = conn.execute(
            "SELECT data_agenda FROM agendamentos WHERE cliente_id = ? AND status IN ('CONFIRMADO', 'CONCLUIDO') ORDER BY data_agenda DESC LIMIT 1",
            (cliente_id,)
        ).fetchone()
        base_dt = datetime.strptime(ult["data_agenda"], "%Y-%m-%d").date() if ult else datetime.now().date()

    alvo = base_dt + timedelta(days=freq)
    if alvo <= datetime.now().date():
        alvo = datetime.now().date() + timedelta(days=freq)

    # Procura horário preferido (ou mais próximo livre) na agenda real do barbeiro
    data_escolhida, hora_escolhida = None, None
    for delta in range(0, 7):
        cand = alvo + timedelta(days=delta)
        cand_str = cand.strftime("%Y-%m-%d")
        slots = obter_slots_barbeiro(conn, barb_id, cand_str)
        livres = [s["hora"] for s in slots if s["disponivel"]]
        if not livres:
            continue
        if hora_pref in livres:
            data_escolhida, hora_escolhida = cand_str, hora_pref
            break
        data_escolhida, hora_escolhida = cand_str, livres[0]
        break

    if not data_escolhida:
        return None

    serv = conn.execute("SELECT preco FROM servicos WHERE id = ?", (serv_id,)).fetchone()
    valor = float(serv["preco"]) if serv else 90.00
    seq = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM agendamentos").fetchone()[0]
    codigo = f"MB-AUTO-{seq:04d}"

    conn.execute("""
        INSERT INTO agendamentos (
            codigo, cliente_id, barbeiro_id, servico_id, data_agenda, hora_agenda,
            valor, status, origem, observacoes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'PRE_AGENDADO', 'AUTO_FREQUENCIA', ?)
    """, (
        codigo, cliente_id, barb_id, serv_id, data_escolhida, hora_escolhida, valor,
        f"Pré-agendamento automático (sua frequência a cada {freq} dias)"
    ))
    return {"codigo": codigo, "data": data_escolhida, "hora": hora_escolhida}


@app.context_processor
def inject_cliente():
    cli_id = session.get("cliente_id")
    cliente_logado = None
    pre_count = 0
    if cli_id:
        conn = get_db()
        row = conn.execute("SELECT * FROM clientes WHERE id = ?", (cli_id,)).fetchone()
        if row:
            cliente_logado = dict(row)
            pre_count = conn.execute(
                "SELECT COUNT(*) FROM agendamentos WHERE cliente_id = ? AND status = 'PRE_AGENDADO'",
                (cli_id,)
            ).fetchone()[0]
        conn.close()
    return {"cliente_logado": cliente_logado, "pre_agendamentos_count": pre_count}


# ==============================================================================
# PWA ASSETS
# ==============================================================================

@app.route("/manifest.json")
def manifest_json():
    return send_from_directory(os.path.join(BASE_DIR, "static"), "manifest.json")


# ==============================================================================
# ROTAS DO CLIENTE (VITRINE, PERFIL DO BARBEIRO, LOGIN CPF, MINHA AGENDA)
# ==============================================================================

@app.route("/")
def home():
    conn = get_db()
    estilo_f = (request.args.get("estilo") or "").strip()
    barbeiros = [dict(r) for r in conn.execute("SELECT * FROM barbeiros WHERE ativo = 1 ORDER BY id ASC").fetchall()]
    for b in barbeiros:
        b["estilos_lista"] = [x.strip() for x in b["estilos_corte"].split("|") if x.strip()]
        b["proximo_livre"] = proximo_horario_livre(conn, b["id"])
    if estilo_f:
        barbeiros = [b for b in barbeiros if estilo_f.lower() in b["estilos_corte"].lower() or estilo_f.lower() in b["resumo_experiencia"].lower()]
    servicos = [dict(r) for r in conn.execute("SELECT * FROM servicos ORDER BY id ASC").fetchall()]
    conn.close()
    return render_template("home.html", barbeiros=barbeiros, servicos=servicos, estilo_atual=estilo_f)


@app.route("/barbeiro/<int:barbeiro_id>")
def barbeiro_detalhe(barbeiro_id):
    conn = get_db()
    barb_row = conn.execute("SELECT * FROM barbeiros WHERE id = ?", (barbeiro_id,)).fetchone()
    if not barb_row:
        conn.close()
        flash("Barbeiro não encontrado.", "danger")
        return redirect(url_for("home"))
    barb = dict(barb_row)
    barb["estilos_lista"] = [x.strip() for x in barb["estilos_corte"].split("|") if x.strip()]

    servicos = [dict(r) for r in conn.execute("SELECT * FROM servicos ORDER BY id ASC").fetchall()]

    # Próximos 14 dias com contagem real de horários livres
    hoje = datetime.now().date()
    dias_calendario = []
    primeiro_dia_livre = None
    for i in range(14):
        d = hoje + timedelta(days=i)
        dstr = d.strftime("%Y-%m-%d")
        slots = obter_slots_barbeiro(conn, barbeiro_id, dstr)
        livres_cnt = sum(1 for s in slots if s["disponivel"])
        if livres_cnt > 0 and not primeiro_dia_livre:
            primeiro_dia_livre = dstr
        dias_calendario.append({
            "data": dstr,
            "dia_num": f"{d.day:02d}",
            "dia_sem": "Hoje" if i == 0 else ("Amanhã" if i == 1 else DIAS_SEMANA_PT[d.weekday()]),
            "mes": MESES_PT[d.month],
            "livres": livres_cnt,
            "trabalha": len(slots) > 0,
        })

    data_sel = request.args.get("data") or primeiro_dia_livre or hoje.strftime("%Y-%m-%d")
    slots_iniciais = obter_slots_barbeiro(conn, barbeiro_id, data_sel)
    conn.close()
    return render_template(
        "barbeiro.html",
        barbeiro=barb,
        servicos=servicos,
        dias_calendario=dias_calendario,
        data_sel=data_sel,
        slots_iniciais=slots_iniciais,
    )


@app.route("/api/horarios")
def api_horarios():
    barbeiro_id = request.args.get("barbeiro_id", type=int)
    data_str = (request.args.get("data") or datetime.now().strftime("%Y-%m-%d")).strip()
    conn = get_db()
    slots = obter_slots_barbeiro(conn, barbeiro_id, data_str)
    conn.close()
    return jsonify({"ok": True, "data": data_str, "data_br": formatar_data_br(data_str), "slots": slots})


@app.route("/entrar", methods=["GET"])
def entrar_view():
    conn = get_db()
    barbeiros = [dict(r) for r in conn.execute("SELECT id, nome, apelido FROM barbeiros WHERE ativo = 1").fetchall()]
    servicos = [dict(r) for r in conn.execute("SELECT id, nome, preco FROM servicos").fetchall()]
    conn.close()
    return render_template("entrar.html", barbeiros=barbeiros, servicos=servicos)


@app.route("/entrar-cpf", methods=["POST"])
def entrar_cpf_post():
    cpf_dig = limpar_cpf(request.form.get("cpf"))
    if len(cpf_dig) != 11:
        flash("Digite um CPF válido com 11 números (ex: 123.456.789-00).", "danger")
        return redirect(url_for("entrar_view"))

    conn = get_db()
    cli = conn.execute("SELECT * FROM clientes WHERE cpf = ?", (cpf_dig,)).fetchone()
    conn.close()
    if not cli:
        flash(f"CPF {formatar_cpf(cpf_dig)} ainda não cadastrado! Preencha seu cadastro rápido abaixo.", "warning")
        return redirect(url_for("entrar_view", novo_cpf=formatar_cpf(cpf_dig)))

    session["cliente_id"] = cli["id"]
    flash(f"Bem-vindo de volta, {cli['nome'].split()[0]}! Aqui estão seus agendamentos e pré-agendamentos.", "success")
    return redirect(url_for("minha_agenda"))


@app.route("/cadastrar-cliente", methods=["POST"])
def cadastrar_cliente_post():
    f = request.form
    nome = (f.get("nome") or "").strip()
    cpf_dig = limpar_cpf(f.get("cpf"))
    email = (f.get("email") or "").strip().lower()
    celular = (f.get("celular") or "").strip()
    barb_id = int(f.get("barbeiro_preferido_id") or 1)
    serv_id = int(f.get("servico_preferido_id") or 3)
    freq = int(f.get("frequencia_dias") or 15)
    hora_pref = (f.get("horario_preferido") or "18:00").strip()

    if not nome or len(cpf_dig) != 11 or not email or not celular:
        flash("Preencha Nome, CPF (11 dígitos), E-mail e Celular.", "danger")
        return redirect(url_for("entrar_view"))

    conn = get_db()
    existente = conn.execute("SELECT id FROM clientes WHERE cpf = ?", (cpf_dig,)).fetchone()
    if existente:
        session["cliente_id"] = existente["id"]
        conn.close()
        flash("Esse CPF já possui cadastro! Você foi conectado automaticamente.", "success")
        return redirect(url_for("minha_agenda"))

    cur = conn.execute("""
        INSERT INTO clientes (
            nome, cpf, cpf_formatado, email, celular, barbeiro_preferido_id,
            servico_preferido_id, frequencia_dias, horario_preferido, auto_pre_agendar
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (nome, cpf_dig, formatar_cpf(cpf_dig), email, celular, barb_id, serv_id, freq, hora_pref, 1 if freq > 0 else 0))
    novo_id = cur.lastrowid

    pre = gerar_pre_agendamento_inteligente(conn, novo_id) if freq > 0 else None
    conn.commit()
    conn.close()

    session["cliente_id"] = novo_id
    if pre:
        flash(f"Cadastro criado! Já deixamos seu 1º pré-agendamento inteligente reservado para {formatar_data_br(pre['data'])} às {pre['hora']}!", "success")
    else:
        flash(f"Cadastro de {nome} criado com sucesso! Agora escolha seu barbeiro e horário.", "success")
    return redirect(url_for("minha_agenda"))


@app.route("/sair")
def sair_cliente():
    session.pop("cliente_id", None)
    flash("Você saiu da sua conta CPF.", "success")
    return redirect(url_for("home"))


@app.route("/api/agendar", methods=["POST"])
def api_agendar():
    f = request.form
    barbeiro_id = int(f.get("barbeiro_id") or 0)
    servico_id = int(f.get("servico_id") or 1)
    data_agenda = (f.get("data_agenda") or "").strip()
    hora_agenda = (f.get("hora_agenda") or "").strip()
    obs = (f.get("observacoes") or "").strip()

    conn = get_db()
    cli_id = session.get("cliente_id")

    # Se não estiver logado, cadastra ou localiza pelo CPF informado no formulário de agendamento
    if not cli_id:
        cpf_dig = limpar_cpf(f.get("cpf"))
        nome = (f.get("nome") or "").strip()
        email = (f.get("email") or "").strip().lower()
        celular = (f.get("celular") or "").strip()
        freq = int(f.get("frequencia_dias") or 15)

        if len(cpf_dig) != 11:
            conn.close()
            flash("Informe um CPF válido (11 dígitos) para concluir seu agendamento.", "danger")
            return redirect(url_for("barbeiro_detalhe", barbeiro_id=barbeiro_id, data=data_agenda))

        cli = conn.execute("SELECT id FROM clientes WHERE cpf = ?", (cpf_dig,)).fetchone()
        if cli:
            cli_id = cli["id"]
        else:
            if not nome or not email or not celular:
                conn.close()
                flash("Para seu primeiro agendamento, preencha Nome, E-mail e Celular.", "danger")
                return redirect(url_for("barbeiro_detalhe", barbeiro_id=barbeiro_id, data=data_agenda))
            cur = conn.execute("""
                INSERT INTO clientes (
                    nome, cpf, cpf_formatado, email, celular, barbeiro_preferido_id,
                    servico_preferido_id, frequencia_dias, horario_preferido, auto_pre_agendar
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (nome, cpf_dig, formatar_cpf(cpf_dig), email, celular, barbeiro_id, servico_id, freq, hora_agenda or "18:00", 1 if freq > 0 else 0))
            cli_id = cur.lastrowid
        session["cliente_id"] = cli_id

    # Verifica disponibilidade REAL na agenda conectada do barbeiro
    slots = obter_slots_barbeiro(conn, barbeiro_id, data_agenda)
    match = next((s for s in slots if s["hora"] == hora_agenda and s["disponivel"]), None)
    if not match:
        conn.close()
        flash(f"Ops! O horário {hora_agenda} em {formatar_data_br(data_agenda)} já foi reservado ou bloqueado na agenda do barbeiro.", "danger")
        return redirect(url_for("barbeiro_detalhe", barbeiro_id=barbeiro_id, data=data_agenda))

    serv = conn.execute("SELECT * FROM servicos WHERE id = ?", (servico_id,)).fetchone()
    barb = conn.execute("SELECT nome FROM barbeiros WHERE id = ?", (barbeiro_id,)).fetchone()
    seq = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM agendamentos").fetchone()[0]
    codigo = f"MB-{datetime.now().year}-{seq:04d}"

    conn.execute("""
        INSERT INTO agendamentos (
            codigo, cliente_id, barbeiro_id, servico_id, data_agenda, hora_agenda,
            valor, status, origem, observacoes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'CONFIRMADO', 'CLIENTE_APP', ?)
    """, (codigo, cli_id, barbeiro_id, servico_id, data_agenda, hora_agenda, float(serv["preco"]), obs))

    # Atualiza barbeiro preferido se marcado e gera próximo pré-agendamento inteligente!
    if f.get("atualizar_preferencia") == "on":
        freq_in = int(f.get("frequencia_dias") or 15)
        conn.execute("""
            UPDATE clientes SET barbeiro_preferido_id = ?, servico_preferido_id = ?,
            frequencia_dias = ?, horario_preferido = ?, auto_pre_agendar = ?
            WHERE id = ?
        """, (barbeiro_id, servico_id, freq_in, hora_agenda, 1 if freq_in > 0 else 0, cli_id))

    pre = gerar_pre_agendamento_inteligente(conn, cli_id, data_referencia=data_agenda)
    conn.commit()
    conn.close()

    msg = f"Agendamento {codigo} CONFIRMADO com {barb['nome']} em {formatar_data_br(data_agenda)} às {hora_agenda}!"
    if pre:
        msg += f" Também já pré-agendamos seu próximo retorno automático para {formatar_data_br(pre['data'])} às {pre['hora']}."
    flash(msg, "success")
    return redirect(url_for("minha_agenda"))


@app.route("/minha-agenda")
def minha_agenda():
    cli_id = session.get("cliente_id")
    if not cli_id:
        flash("Entre com seu CPF para ver seus agendamentos e configurar sua frequência de corte.", "warning")
        return redirect(url_for("entrar_view"))

    conn = get_db()
    cli = dict(conn.execute("SELECT * FROM clientes WHERE id = ?", (cli_id,)).fetchone())
    barbeiros = [dict(r) for r in conn.execute("SELECT id, nome, apelido, foto FROM barbeiros WHERE ativo = 1").fetchall()]
    servicos = [dict(r) for r in conn.execute("SELECT * FROM servicos").fetchall()]

    todos_ag = [dict(r) for r in conn.execute("""
        SELECT a.*, b.nome as barbeiro_nome, b.foto as barbeiro_foto, s.nome as servico_nome, s.duracao_min
        FROM agendamentos a
        JOIN barbeiros b ON a.barbeiro_id = b.id
        JOIN servicos s ON a.servico_id = s.id
        WHERE a.cliente_id = ?
        ORDER BY a.data_agenda ASC, a.hora_agenda ASC
    """, (cli_id,)).fetchall()]

    pre_agendados = [a for a in todos_ag if a["status"] == "PRE_AGENDADO"]
    confirmados = [a for a in todos_ag if a["status"] == "CONFIRMADO"]
    historico = [a for a in todos_ag if a["status"] in ("CONCLUIDO", "CANCELADO")]
    historico.reverse()

    conn.close()
    return render_template(
        "minha_agenda.html",
        cliente=cli,
        barbeiros=barbeiros,
        servicos=servicos,
        pre_agendados=pre_agendados,
        confirmados=confirmados,
        historico=historico,
    )


@app.route("/api/minha-rotina", methods=["POST"])
def api_minha_rotina():
    cli_id = session.get("cliente_id")
    if not cli_id:
        return redirect(url_for("entrar_view"))

    f = request.form
    barb_id = int(f.get("barbeiro_preferido_id") or 1)
    serv_id = int(f.get("servico_preferido_id") or 3)
    freq = int(f.get("frequencia_dias") or 0)
    hora_pref = (f.get("horario_preferido") or "18:00").strip()
    auto_on = 1 if freq > 0 else 0

    conn = get_db()
    conn.execute("""
        UPDATE clientes
        SET barbeiro_preferido_id = ?, servico_preferido_id = ?, frequencia_dias = ?,
            horario_preferido = ?, auto_pre_agendar = ?
        WHERE id = ?
    """, (barb_id, serv_id, freq, hora_pref, auto_on, cli_id))

    if auto_on:
        pre = gerar_pre_agendamento_inteligente(conn, cli_id)
        if pre:
            flash(f"Rotina atualizada (a cada {freq} dias)! Novo pré-agendamento reservado na agenda do seu barbeiro para {formatar_data_br(pre['data'])} às {pre['hora']}.", "success")
        else:
            flash("Rotina salva! Assim que abrir horário na agenda do barbeiro, reservaremos automaticamente.", "warning")
    else:
        conn.execute("DELETE FROM agendamentos WHERE cliente_id = ? AND status = 'PRE_AGENDADO' AND origem = 'AUTO_FREQUENCIA'", (cli_id,))
        flash("Pré-agendamento automático desativado. Você pode agendar manualmente quando preferir.", "success")

    conn.commit()
    conn.close()
    return redirect(url_for("minha_agenda"))


@app.route("/api/agendamento/<int:ag_id>/acao", methods=["POST"])
def api_agendamento_acao(ag_id):
    acao = (request.form.get("acao") or "").strip().upper()
    conn = get_db()
    ag = conn.execute("SELECT * FROM agendamentos WHERE id = ?", (ag_id,)).fetchone()
    if not ag:
        conn.close()
        return redirect(request.referrer or url_for("home"))

    if acao == "CONFIRMAR":
        conn.execute("UPDATE agendamentos SET status = 'CONFIRMADO' WHERE id = ?", (ag_id,))
        gerar_pre_agendamento_inteligente(conn, ag["cliente_id"], data_referencia=ag["data_agenda"])
        flash(f"Pré-agendamento {ag['codigo']} CONFIRMADO na agenda do barbeiro! Próximo ciclo já calculado.", "success")
    elif acao == "CONCLUIR":
        conn.execute("UPDATE agendamentos SET status = 'CONCLUIDO' WHERE id = ?", (ag_id,))
        flash(f"Atendimento {ag['codigo']} marcado como concluído!", "success")
    elif acao == "CANCELAR":
        conn.execute("UPDATE agendamentos SET status = 'CANCELADO' WHERE id = ?", (ag_id,))
        flash(f"Horário {ag['codigo']} cancelado e liberado instantaneamente na agenda do barbeiro.", "warning")

    conn.commit()
    conn.close()
    return redirect(request.referrer or url_for("minha_agenda"))


# ==============================================================================
# PORTAL CONECTADO DA AGENDA DOS BARBEIROS
# ==============================================================================

@app.route("/agenda-barbeiro")
def agenda_barbeiro():
    conn = get_db()
    barbeiros = [dict(r) for r in conn.execute("SELECT * FROM barbeiros WHERE ativo = 1 ORDER BY id ASC").fetchall()]
    barb_id = request.args.get("barbeiro_id", type=int) or barbeiros[0]["id"]
    data_sel = (request.args.get("data") or datetime.now().strftime("%Y-%m-%d")).strip()
    barb_atual = next((b for b in barbeiros if b["id"] == barb_id), barbeiros[0])

    # Grade completa conectada (agendamentos + bloqueios + livres)
    grade = gerar_grade_horarios(barb_atual["horario_inicio"], barb_atual["horario_fim"])
    ag_rows = conn.execute("""
        SELECT a.*, c.nome as cliente_nome, c.celular as cliente_celular, c.cpf_formatado, s.nome as servico_nome
        FROM agendamentos a
        JOIN clientes c ON a.cliente_id = c.id
        JOIN servicos s ON a.servico_id = s.id
        WHERE a.barbeiro_id = ? AND a.data_agenda = ? AND a.status != 'CANCELADO'
    """, (barb_id, data_sel)).fetchall()
    ag_map = {r["hora_agenda"]: dict(r) for r in ag_rows}

    bloq_rows = conn.execute(
        "SELECT * FROM bloqueios_agenda WHERE barbeiro_id = ? AND data_bloqueio = ?",
        (barb_id, data_sel)
    ).fetchall()
    bloq_map = {r["hora_bloqueio"]: dict(r) for r in bloq_rows}

    timeline = []
    for h in grade:
        if h in ag_map:
            timeline.append({"hora": h, "tipo": "AGENDAMENTO", "item": ag_map[h]})
        elif h in bloq_map:
            timeline.append({"hora": h, "tipo": "BLOQUEIO", "item": bloq_map[h]})
        else:
            timeline.append({"hora": h, "tipo": "LIVRE", "item": None})

    # Próximos 7 dias para navegação rápida do barbeiro
    hoje = datetime.now().date()
    dias_nav = []
    for i in range(7):
        d = hoje + timedelta(days=i)
        dstr = d.strftime("%Y-%m-%d")
        cnt = conn.execute("SELECT COUNT(*) FROM agendamentos WHERE barbeiro_id = ? AND data_agenda = ? AND status IN ('CONFIRMADO', 'PRE_AGENDADO')", (barb_id, dstr)).fetchone()[0]
        dias_nav.append({"data": dstr, "label": "Hoje" if i == 0 else f"{DIAS_SEMANA_PT[d.weekday()]} {d.day:02d}", "cnt": cnt})

    faturamento_dia = sum(float(r["valor"]) for r in ag_rows if r["status"] in ("CONFIRMADO", "CONCLUIDO"))
    conn.close()
    return render_template(
        "agenda_barbeiro.html",
        barbeiros=barbeiros,
        barbeiro=barb_atual,
        data_sel=data_sel,
        timeline=timeline,
        dias_nav=dias_nav,
        faturamento_dia=faturamento_dia,
        total_agendados=len(ag_rows),
    )


@app.route("/api/barbeiro/bloquear", methods=["POST"])
def api_barbeiro_bloquear():
    barb_id = int(request.form.get("barbeiro_id") or 1)
    data_b = (request.form.get("data_bloqueio") or "").strip()
    hora_b = (request.form.get("hora_bloqueio") or "").strip()
    motivo = (request.form.get("motivo") or "Intervalo do Barbeiro").strip()
    conn = get_db()
    conn.execute("INSERT INTO bloqueios_agenda (barbeiro_id, data_bloqueio, hora_bloqueio, motivo) VALUES (?, ?, ?, ?)", (barb_id, data_b, hora_b, motivo))
    conn.commit()
    conn.close()
    flash(f"Horário {hora_b} bloqueado ({motivo}). Clientes não verão mais este horário disponível!", "warning")
    return redirect(url_for("agenda_barbeiro", barbeiro_id=barb_id, data=data_b))


@app.route("/api/barbeiro/desbloquear/<int:bloq_id>", methods=["POST"])
def api_barbeiro_desbloquear(bloq_id):
    barb_id = int(request.form.get("barbeiro_id") or 1)
    data_b = (request.form.get("data_bloqueio") or "").strip()
    conn = get_db()
    conn.execute("DELETE FROM bloqueios_agenda WHERE id = ?", (bloq_id,))
    conn.commit()
    conn.close()
    flash("Horário liberado novamente na agenda para os clientes!", "success")
    return redirect(url_for("agenda_barbeiro", barbeiro_id=barb_id, data=data_b))


@app.route("/service-worker.js")
def service_worker_file():
    resp = send_from_directory(os.path.join(BASE_DIR, "static"), "service-worker.js")
    resp.headers["Content-Type"] = "application/javascript"
    resp.headers["Service-Worker-Allowed"] = "/"
    return resp


if __name__ == "__main__":
    print("💈 MeuBarbeiro.com rodando na porta 5850...")
    app.run(host="0.0.0.0", port=5850, debug=False, threaded=True)
