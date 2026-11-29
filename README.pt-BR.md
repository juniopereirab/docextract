[English](README.md) · **Português**

# DocExtract

**Transforma notas fiscais e recibos em PDF em dados estruturados e revisáveis, usando OCR e um LLM.**

![Status: em andamento](https://img.shields.io/badge/status-em%20andamento-f59e0b)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab)
![FastAPI](https://img.shields.io/badge/FastAPI-009688)
![React + TypeScript](https://img.shields.io/badge/React%20%2B%20TypeScript-3178c6)
![Postgres](https://img.shields.io/badge/Postgres-16-4169e1)

## Objetivo

Este é um projeto de estudo. Estou usando ele para aprender **FastAPI** e como um backend Python é organizado em estilo de produção, e para praticar o padrão por trás da maioria das funcionalidades com LLM em produtos reais: **tratar a saída do modelo como entrada não confiável, validá-la e manter uma pessoa no fluxo de revisão.**

O produto é pequeno de propósito, mas funciona de ponta a ponta. Você envia um PDF, o backend extrai o texto e pede a um LLM os campos estruturados (fornecedor, data, totais, itens), o Pydantic valida o resultado e o usuário revisa e corrige.

## Como funciona

1. `POST /documents` salva o PDF, cria um documento `pending` e responde na hora.
2. Uma tarefa em segundo plano extrai o texto. Usa a camada de texto do PDF quando existe e recorre ao OCR para arquivos digitalizados.
3. O LLM devolve um JSON no formato do schema de extração, e **o Pydantic o valida**.
4. O status termina como `completed`, `needs_review` (saída inválida ou incompleta, guardada para o usuário corrigir) ou `failed`.
5. O app React consulta o status até o processamento terminar e então mostra os campos para revisão e edição.

O reprocessamento é **idempotente**: processar um documento de novo substitui o resultado anterior em vez de duplicá-lo.

```
React (Vite, TanStack Query) ──HTTP──▶ FastAPI
                                        ├── routes        finas: validam e delegam
                                        ├── services      pipeline de processamento
                                        ├── repositories  todo acesso via SQLAlchemy
                                        └── extraction    camada de texto → OCR → LLM → Pydantic
                                        ▼
                                  Postgres 16 · armazenamento local de arquivos
```

## Progresso

- [x] **1. Estrutura do projeto:** monorepo, Postgres no Docker, `/health` no FastAPI, Vite + React + TS estrito, linters
- [x] **2. Camada de banco de dados:** modelos SQLAlchemy 2.0, migrations com Alembic, camada de repositórios, sessão por requisição, testes de banco
- [ ] **3. Upload e endpoints de documentos**
- [ ] **4. Pipeline de processamento:** texto/OCR, chamada ao LLM, validação, fluxo `needs_review`
- [ ] **5. Frontend:** lista de documentos e página de revisão, tipos gerados a partir do OpenAPI
- [ ] **6. Performance:** reproduzir uma consulta N+1, medir com `EXPLAIN ANALYZE` e corrigir
- [ ] **7. CI e acabamento:** GitHub Actions, capturas de tela, PDFs de exemplo

## O que aprendi até agora

- **Ciclo de vida da sessão por requisição:** a dependência `get_db` entrega uma sessão SQLAlchemy por requisição e sempre a fecha, então cada requisição é dona da sua unidade de trabalho.
- **Repositórios em vez de queries nas rotas:** todo acesso ao banco fica em `repositories/`, o que mantém as rotas finas e permite testar a camada de dados isoladamente.
- **Migrations com Alembic:** gerar, revisar e aplicar mudanças de schema, além de um teste que confere se as migrations geram o mesmo schema dos modelos.
- **Upserts idempotentes:** salvar um resultado de extração substitui o anterior com segurança, e é isso que torna o reprocessamento seguro.
- **Testes de banco realistas:** os testes rodam contra um banco Postgres de teste reconstruído a partir das migrations, e cada teste é revertido (rollback) ao final.

**Ainda vou aprender aqui:** tratar a saída do LLM como não confiável, os limites das `BackgroundTasks` do FastAPI e o que usar no lugar delas, cache com TanStack Query e diagnóstico de N+1 (`selectinload` vs `joinedload`).

## Construído com IA

Desenvolvo este projeto com o **Claude Code**, seguindo um fluxo de trabalho deliberado em vez de "gerar o app":

- O [PLAN.md](PLAN.md) é a especificação: arquitetura, modelo de dados, API e fases com critérios de aceite.
- O Claude implementa **uma fase por vez**, roda os testes e linters, e então para e explica o que construiu.
- As fases terminam com **checkpoints de aprendizado**, em que os conceitos me são explicados usando o código que acabamos de escrever.
- Os testes nunca chamam o LLM ou o OCR de verdade; usam fakes, então a suíte é rápida e determinística.

## Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, Postgres, Pydantic v2, uv, ruff, pytest
- **Frontend:** React 18, TypeScript (estrito), Vite, TanStack Query, React Router

## Rodando localmente

### Pré-requisitos

- Docker (para o Postgres)
- Python 3.12 e [uv](https://docs.astral.sh/uv/)
- Node.js 20+

### 1. Subir o Postgres

```bash
docker compose up -d
```

O Postgres fica exposto na porta **5433** do host (e não na padrão 5432) para não conflitar com um Postgres instalado localmente.

### 2. Backend

```bash
cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head   # cria/atualiza as tabelas do banco
uv run uvicorn app.main:app --reload
```

Para conferir: http://localhost:8000/health deve retornar `{"status": "ok"}`. A documentação interativa da API fica em http://localhost:8000/docs.

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Abra http://localhost:5173.

## Verificações

Backend (dentro de `backend/`, com o Postgres rodando):

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

Os testes usam um banco separado, `docextract_test`, no mesmo servidor Postgres. Ele é criado automaticamente, reconstruído a partir das migrations do Alembic a cada execução, e cada teste é revertido ao final. Defina `TEST_DATABASE_URL` para apontar os testes para outro lugar.

### Migrations do banco

Depois de alterar `app/models.py`:

```bash
uv run alembic revision --autogenerate -m "descreva a mudança"   # depois revise o arquivo gerado
uv run alembic upgrade head
```

Frontend (dentro de `frontend/`):

```bash
npm run lint
npm run format:check
npm run typecheck
npm run build
```

## Próximos passos

Depois das 7 fases, o DocExtract vira a base dos próximos projetos de estudo:
- uma **suíte de avaliação (evals)** que barra o CI quando a qualidade da extração cai
- um **servidor MCP e um agente** sobre os documentos
- um **deploy na AWS** com fila e um worker em Go
- **busca (retrieval)** sobre os documentos extraídos

Fora do escopo por enquanto: autenticação, multi-tenant e uma fila de jobs separada.
