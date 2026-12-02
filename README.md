# MeuBarbeiro.com — Plataforma Moderna de Agendamento de Barbearias

Aplicação web **PWA Mobile-First & Desktop** desenvolvida em **Python / Flask + SQLite** para agendamento inteligente de barbearias.

## Principais Funcionalidades
- **Perfis dos 5 Barbeiros** com fotos fotorrealistas, especialidades, notas e experiência.
- **Agendamento em Tempo Real** conectado diretamente à **Agenda do Barbeiro** (`/agenda-barbeiro`).
- **Acesso Rápido por CPF** (`/entrar` — Demo: `123.456.789-00`).
- **Motor de Pré-Agendamento Inteligente** (`/minha-agenda`) que sugere e pré-reserva automaticamente o próximo corte com base na frequência do cliente.

## Como Executar Localmente
```bash
pip install -r requirements.txt
python app.py
```
Acesse em: `http://localhost:5850`

## Deploy Gratuito (1 Clique no Render)
Este repositório já inclui `requirements.txt`, `Procfile` e `render.yaml` prontos para publicação em nuvem.
